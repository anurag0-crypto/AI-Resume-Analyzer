"""
dashboard.py
------------
Recruiter Dashboard (bonus feature): compare multiple resumes against one
job description in a single ranked view.

Deliberately a separate, lighter orchestrator from workflow.py rather than
calling run_workflow() N times: the dashboard doesn't need the Critique
agent, skill-coverage chart, or a per-candidate Synthesizer — it needs one
extraction pass per resume plus a single comparative ranking call. That's a
genuinely different shape of work, not just "run the single-resume pipeline
several times," so it gets its own orchestrator rather than overloading
workflow.py with a mode flag.
"""

import agents
import pdf_utils


def extract_candidate(label: str, pdf_bytes: bytes) -> dict:
    """Extracts one resume (text-first, vision fallback) into the dashboard's candidate shape."""
    try:
        text = pdf_utils.extract_text_from_pdf(pdf_bytes)
        structured = agents.run_extractor(text)
    except ValueError:
        images = pdf_utils.render_pdf_as_images(pdf_bytes)
        structured = agents.run_extractor_from_images(images)
    display_label = structured.get("name") or label
    return {"label": display_label, "structured_resume": structured}


def run_dashboard(files: list, job_description: str, progress_callback=None) -> dict:
    """
    `files` is a list of (label, pdf_bytes) tuples — label is used as a
    fallback display name if extraction can't find one on the resume itself.
    Returns {"candidates": [...], "rankings": {"rankings": [...]}}.
    """

    def notify(step: str):
        if progress_callback:
            progress_callback(step)

    candidates = []
    for label, pdf_bytes in files:
        notify(f"Reading {label}...")
        candidates.append(extract_candidate(label, pdf_bytes))

    notify(f"Ranking {len(candidates)} candidates against the job description...")
    rankings = agents.run_dashboard_ranking(candidates, job_description)

    return {"candidates": candidates, "rankings": rankings}
