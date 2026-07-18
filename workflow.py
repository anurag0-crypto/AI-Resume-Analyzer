"""
workflow.py
-----------
The orchestrator: wires the agents together into one explicit, auditable
pipeline and holds the shared "working memory" (WorkflowState) that flows
from step to step. This is the bootcamp's "Workflows" concept made concrete
— the sequence below is exactly what runs, in exactly this order, every time.

    PDF bytes
       |
       v
    [text layer?] --no--> [render pages as images] --> Extractor (vision)
       |yes                                                   |
       v                                                       |
    Extractor (text)                                            |
       |______________________________________________________|
       v
    target role given? --no--> Role Inference Agent
       |yes                          |
       |_____________________________|
       v
    Analyst Agent  <---> ChromaDB knowledge base (via search_knowledge_base tool)
       v
    Critique Agent
       v
    Synthesizer Agent
       v
    Final report (shown in app.py, then Follow-up Agent takes over with memory)
"""

from dataclasses import dataclass, field

import agents
import pdf_utils
import rag_engine


@dataclass
class WorkflowState:
    resume_text: str = ""
    is_scanned: bool = False
    target_role: str = ""
    job_description: str = ""
    structured_resume: dict = field(default_factory=dict)
    analyst_output: dict = field(default_factory=dict)
    critique_output: dict = field(default_factory=dict)
    final_report: dict = field(default_factory=dict)


def run_workflow(
    pdf_bytes: bytes,
    target_role: str,
    job_description: str = "",
    progress_callback=None,
) -> WorkflowState:
    """
    Runs the full multi-agent pipeline end to end.
    `progress_callback(step_name)` is called before each step so the UI can
    show live progress — this is what makes the "workflow" visible, not just
    theoretical, when someone watches it run.

    `job_description`, if provided, enables the bonus JD-match feature: the
    Analyst Agent scores the resume against that specific posting in addition
    to its normal role-level research.
    """
    state = WorkflowState(job_description=job_description)

    def notify(step: str):
        if progress_callback:
            progress_callback(step)

    # --- Step 1: get resume content, text-first with a multimodal fallback ---
    notify("Reading your PDF...")
    try:
        resume_text = pdf_utils.extract_text_from_pdf(pdf_bytes)
        notify("Extracting structured data from your resume...")
        state.structured_resume = agents.run_extractor(resume_text)
        state.resume_text = resume_text
    except ValueError:
        # No text layer -> scanned/flattened PDF. Fall back to vision (Week 5: Multimodal AI).
        state.is_scanned = True
        notify("No selectable text found — switching to multimodal (vision) extraction...")
        images = pdf_utils.render_pdf_as_images(pdf_bytes)
        state.structured_resume = agents.run_extractor_from_images(images)
        state.resume_text = _resume_json_to_text(state.structured_resume)

    # --- Step 2: resolve the target role ---
    if not target_role or target_role == "Auto-detect":
        notify("Inferring your target role from your resume...")
        roles = rag_engine.available_roles()
        target_role = agents.run_role_inference(state.structured_resume, roles)
    state.target_role = target_role

    # --- Step 3: the agentic core — Analyst researches via the knowledge base ---
    notify(f"Researching what strong {target_role} resumes look like...")
    state.analyst_output = agents.run_analyst(state.structured_resume, target_role, job_description)

    # --- Step 4: writing / ATS critique ---
    notify("Reviewing writing quality and ATS-friendliness...")
    state.critique_output = agents.run_critique(state.resume_text, is_scanned=state.is_scanned)

    # --- Step 5: synthesize the final report ---
    notify("Compiling your final report...")
    state.final_report = agents.run_synthesizer(target_role, state.analyst_output, state.critique_output)

    return state


def _resume_json_to_text(structured_resume: dict) -> str:
    """Readable fallback 'text' for the critique agent when extraction came from images."""
    import json

    return json.dumps(structured_resume, indent=2)
