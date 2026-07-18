"""
agents.py
---------
Every agent here is a small, single-purpose function with its own system
prompt (persona + instructions). This mirrors the bootcamp's Agentic AI
concept of autonomous, narrowly-scoped agents coordinated by an explicit
workflow (see workflow.py), rather than one giant prompt trying to do
everything at once.

Agent roster:
  1. Extractor         - resume text/images  -> structured JSON
  2. Role Inference     - structured resume   -> best-guess target role
  3. Analyst             - THE agentic core: has a real tool (search_knowledge_base)
                          it can call autonomously, any number of times. Also
                          scores skill coverage and (optionally) JD match.
  4. Critique            - writing/ATS review, category score breakdown, red flags
  5. Synthesizer          - merges Analyst + Critique into the final report
  6. Follow-up            - conversational agent with memory of the report
  7. Cover Letter         - on-demand tailored cover letter
  8. Bullet Improver      - rewrite modes + STAR check + quantification (one agent,
                          consolidating three related feature requests — see
                          ARCHITECTURE.md §11 for why)
  9. Interview Questions  - resume-specific technical/project/behavioral questions
  10. Learning Plan        - week-by-week roadmap from the Analyst's skill_gaps
  11. Salary Estimator     - directional-only, clearly caveated range
  12. Attention Estimator  - simulated recruiter-scan estimate (not real eye-tracking)
  13. Dashboard Ranking    - N resumes -> one ranked comparison (Recruiter Dashboard)
  14. LinkedIn Optimizer   - headline/about/featured suggestions from resume data
  15. Resume Roast         - opt-in, PG-13 comedy roast of resume CLICHÉS (never the person)
  16. Portfolio Blurb      - short About-Me paragraph only; portfolio_export.py templates the rest
"""

import json

from llm_client import call_llm, call_llm_json, call_llm_vision_json, call_with_tools, extract_json
import rag_engine

# ===========================================================================
# 1. Extractor Agent
# ===========================================================================
EXTRACTOR_SYSTEM = """You are a meticulous resume-parsing agent. You read raw, \
sometimes messily-formatted resume text (extracted from a PDF) and convert it \
into clean, structured JSON. Never invent information that isn't present. If a \
field is missing, use an empty string, empty list, or null as appropriate."""

EXTRACTOR_SCHEMA_HINT = """Return JSON with exactly this shape:
{
  "name": string,
  "contact": {"email": string, "phone": string, "location": string, "links": [string]},
  "summary": string,
  "education": [{"degree": string, "institution": string, "year": string}],
  "skills": [string],
  "experience": [{"title": string, "organization": string, "duration": string, "bullets": [string]}],
  "projects": [{"name": string, "description": string, "technologies": [string]}],
  "certifications": [string]
}"""


def run_extractor(resume_text: str) -> dict:
    user = f'{EXTRACTOR_SCHEMA_HINT}\n\nResume text:\n"""\n{resume_text}\n"""'
    return call_llm_json(EXTRACTOR_SYSTEM, user, max_tokens=2000)


def run_extractor_from_images(images: list) -> dict:
    """Multimodal fallback (Week 5) for scanned / image-only resume PDFs."""
    user_text = (
        "These images are pages of a resume with no extractable text layer "
        "(likely a scanned document or flattened export). Read them carefully "
        "and extract the same structured data you would from text.\n\n"
        f"{EXTRACTOR_SCHEMA_HINT}"
    )
    return call_llm_vision_json(EXTRACTOR_SYSTEM, user_text, images, max_tokens=2000)


# ===========================================================================
# 2. Role Inference Agent (only runs if the user leaves target role blank)
# ===========================================================================
ROLE_SYSTEM = """You are a career-domain classifier. Given a structured resume, \
pick the single job role the candidate is most likely targeting, based on their \
skills, experience, and projects."""


def run_role_inference(structured_resume: dict, available_roles: list) -> str:
    user = (
        f"Candidate data:\n{json.dumps(structured_resume)}\n\n"
        f"Choose exactly one role from this list (respond with the exact string): {available_roles}\n"
        'Respond with JSON: {"role": "<one of the list above>"}'
    )
    result = call_llm_json(ROLE_SYSTEM, user, max_tokens=200)
    role = result.get("role", available_roles[0])
    return role if role in available_roles else available_roles[0]


# ===========================================================================
# 3. Analyst Agent — the agentic core (Week 5: Tools + Week 6: RAG)
# ===========================================================================
ANALYST_SYSTEM = """You are a senior technical career coach with access to a \
`search_knowledge_base` tool that searches a curated database of role \
requirements, in-demand skills, and strong project patterns. \
Use the tool as many times as you find useful — separate queries for required \
skills, trending skills, and strong project types are encouraged — BEFORE \
writing your final analysis. Ground every specific claim in what the tool \
returns; do not invent industry facts. Be specific to THIS candidate's actual \
resume content, not generic advice."""

ANALYST_OUTPUT_HINT = """When you are done researching, respond in this JSON shape \
(and ONLY this JSON, no prose before or after, no markdown fences):
{
  "strengths": [string],
  "skill_gaps": [{"skill": string, "why_it_matters": string}],
  "recommended_projects": [
    {"title": string, "description": string, "skills_demonstrated": [string], "why_this_helps": string}
  ],
  "skill_coverage": [{"skill": string, "level": "strong" | "partial" | "missing", "evidence": string}],
  "jd_match": {"match_score": integer, "matched_requirements": [string], "missing_requirements": [string]} | null
}
Give 3-6 strengths, 3-6 skill gaps, and exactly 3-5 recommended projects.
For "skill_coverage": pick the 6-8 skills that matter MOST for this target role \
(from what the knowledge base tool returns) and rate the candidate's demonstrated \
level on each — "strong" (clear evidence in the resume), "partial" (mentioned but \
shallow/unproven), or "missing" (not evidenced at all). "evidence" is a short phrase \
naming WHERE that evidence came from (e.g. "2 projects + 1 internship", or "not \
mentioned anywhere" for missing skills) — never invent evidence that isn't there.
This drives a chart, so always include skill_coverage.
For "jd_match": ONLY fill this in if a specific job description was provided below \
— match_score is 0-100, matched_requirements and missing_requirements should quote \
short phrases from the JD itself. If no job description was provided, set the whole \
"jd_match" value to null."""


def _build_search_tool() -> dict:
    return {
        "name": "search_knowledge_base",
        "description": (
            "Semantic search over a career-knowledge base containing role requirements, "
            "must-have and trending skills, common resume red flags, and example strong "
            "project types for common tech roles. Call multiple times with different "
            "queries if useful (e.g. once for required skills, once for trending skills, "
            "once for strong project ideas)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Search text, e.g. 'trending machine learning engineer tools 2026'",
                },
                "role": {
                    "type": "string",
                    "description": "Optional: restrict results to one role slug.",
                    "enum": rag_engine.role_slugs(),
                },
            },
            "required": ["query"],
        },
    }


def _tool_executor(tool_name: str, tool_input: dict) -> str:
    if tool_name != "search_knowledge_base":
        return "Unknown tool."
    hits = rag_engine.retrieve(tool_input["query"], role_filter=tool_input.get("role"), k=4)
    if not hits:
        return "No relevant results found for that query."
    return "\n---\n".join(h["text"] for h in hits)


def run_analyst(structured_resume: dict, target_role_display: str, job_description: str = "") -> dict:
    target_slug = rag_engine.display_to_slug(target_role_display)
    jd_block = (
        f'\n\nSpecific job description to match against:\n"""\n{job_description}\n"""'
        if job_description.strip()
        else "\n\n(No specific job description was provided — set jd_match to null.)"
    )
    user = (
        f"Target role: {target_role_display} (role slug for filtering: \"{target_slug}\")\n\n"
        f"Candidate resume data:\n{json.dumps(structured_resume)}"
        f"{jd_block}\n\n"
        f"{ANALYST_OUTPUT_HINT}"
    )
    raw = call_with_tools(
        ANALYST_SYSTEM,
        user,
        tools=[_build_search_tool()],
        tool_executor=_tool_executor,
        max_tokens=2800,
    )
    try:
        return extract_json(raw)
    except (ValueError, json.JSONDecodeError) as e:
        fixed = call_llm(
            ANALYST_SYSTEM,
            f"Your previous response could not be parsed as JSON. The exact parser "
            f"error was: {e}\n\nYour previous response was:\n{raw}\n\n"
            f"Return ONLY the corrected, valid JSON object in this shape:\n{ANALYST_OUTPUT_HINT}",
            max_tokens=2000,
            json_mode=True,
        )
        return extract_json(fixed)


# ===========================================================================
# 4. Critique Agent — writing quality & ATS-friendliness (no RAG needed)
# ===========================================================================
CRITIQUE_SYSTEM = """You are an expert resume editor and ATS (Applicant Tracking \
System) specialist. Review resumes for clarity, impact, and structure — not for \
technical skill content, which another agent already handles. Be specific and \
quote or paraphrase the candidate's actual bullets when pointing out an issue."""

CRITIQUE_OUTPUT_HINT = """Respond in this JSON shape only, no markdown fences:
{
  "overall_impression": string,
  "strengths": [string],
  "issues": [{"issue": string, "example_from_resume": string, "suggested_fix": string}],
  "ats_notes": [string],
  "category_scores": {
    "formatting": integer 0-100,
    "keywords": integer 0-100,
    "experience": integer 0-100,
    "projects": integer 0-100,
    "education": integer 0-100
  },
  "red_flags": [{"flag": string, "severity": "high" | "medium" | "low"}]
}
Give 2-4 strengths, 3-6 issues, and 1-3 ats_notes.
For "category_scores": act as a strict-but-fair simulated ATS parser and score \
each category based only on what's actually present in the resume text.
For "red_flags": only include flags you actually observe (e.g. resume too long, \
passive voice, no links/GitHub, weak/repeated verbs, no quantified achievements) — \
never invent one just to fill the list; an empty list is a valid, good answer."""


def run_critique(resume_text: str, is_scanned: bool = False) -> dict:
    context_note = ""
    if is_scanned:
        context_note = (
            "\n\nIMPORTANT CONTEXT: No selectable text layer was found in the uploaded "
            "PDF (it appears to be a scanned image or flattened export), so this was "
            "read using image-based extraction instead. Most Applicant Tracking Systems "
            "cannot parse scanned/image PDFs at all. Make this your #1 issue, and "
            "explain that the candidate should re-export their resume as a text-based "
            "(not scanned) PDF, even though the content below was still readable to you."
        )
    user = (
        f"{CRITIQUE_OUTPUT_HINT}{context_note}\n\n"
        f'Resume content (structured/reconstructed if image-based):\n"""\n{resume_text}\n"""'
    )
    return call_llm_json(CRITIQUE_SYSTEM, user, max_tokens=1800)


# ===========================================================================
# 5. Synthesizer Agent — merges everything into the final report
# ===========================================================================
SYNTH_SYSTEM = """You are the lead career coach. You receive analysis from two \
specialist agents — a technical skills analyst and a writing/ATS critic — and \
merge them into ONE encouraging, specific, prioritized report for the candidate. \
Be concrete and reference the candidate's actual resume content, not generic \
advice a template could have produced."""

SYNTH_OUTPUT_HINT = """Respond in this JSON shape only, no markdown fences:
{
  "headline_summary": string,
  "overall_score": integer between 1 and 10,
  "top_3_priorities": [string],
  "full_report_markdown": string
}
`full_report_markdown` must be a complete, well-formatted markdown report with \
headings for: Strengths, Skill Gaps, Recommended Projects, Writing & Formatting \
Feedback, and a Prioritized Action Plan. Use the candidate's actual details. \
If the analyst findings include a non-null "jd_match", add a "Job Description Match" \
section right after the headline, stating the match score and the matched vs \
missing requirements."""


def run_synthesizer(target_role: str, analyst_output: dict, critique_output: dict) -> dict:
    user = (
        f"Target role: {target_role}\n\n"
        f"Analyst findings:\n{json.dumps(analyst_output)}\n\n"
        f"Critique findings:\n{json.dumps(critique_output)}\n\n"
        f"{SYNTH_OUTPUT_HINT}"
    )
    return call_llm_json(SYNTH_SYSTEM, user, max_tokens=3000)


# ===========================================================================
# 6. Follow-up Agent — conversational memory over the finished report
# ===========================================================================
FOLLOWUP_SYSTEM = """You are a helpful career coach continuing a conversation \
about a resume analysis you already produced. Use the report and the prior \
conversation as context. Be concise, specific, and encouraging."""


def run_followup(report_markdown: str, chat_history: list, question: str) -> str:
    history_text = "\n".join(f"{m['role']}: {m['content']}" for m in chat_history) or "(no prior messages)"
    user = (
        f"Original report:\n{report_markdown}\n\n"
        f"Conversation so far:\n{history_text}\n\n"
        f"New question: {question}"
    )
    return call_llm(FOLLOWUP_SYSTEM, user, max_tokens=800, temperature=0.5)


# ===========================================================================
# 7. Cover Letter Agent — bonus feature, generated on demand (not in the main pipeline)
# ===========================================================================
COVER_LETTER_SYSTEM = """You are an expert cover letter writer. You write concise, \
specific, non-generic cover letters that reference the candidate's REAL projects \
and skills — never placeholder fluff like "I am a hard worker" with no evidence \
behind it. Keep it under 320 words. Do not invent employers, names, or experience \
not present in the candidate data provided."""


def run_cover_letter(structured_resume: dict, target_role: str, job_description: str = "") -> str:
    jd_block = (
        f'\n\nTailor it specifically to this job description:\n"""\n{job_description}\n"""'
        if job_description.strip()
        else ""
    )
    user = (
        f"Target role: {target_role}\n\n"
        f"Candidate resume data:\n{json.dumps(structured_resume)}"
        f"{jd_block}\n\n"
        "Write the cover letter now. Plain text, ready to send — no placeholders "
        "like [Company Name] unless the job description names the company."
    )
    return call_llm(COVER_LETTER_SYSTEM, user, max_tokens=600, temperature=0.6)


# ===========================================================================
# 8. Bullet Improver Agent — consolidates 3 related feature requests (AI
#    rewrite modes, achievement quantification, STAR-structure checking) into
#    one agent, since all three are the same underlying skill — analyze a
#    bullet, then rewrite it — applied to the same input. Building three
#    separate agents for this would triple the API calls for no real gain.
# ===========================================================================
BULLET_SYSTEM = """You are an expert resume bullet-point editor. For each bullet \
you review: (1) note whether it follows STAR structure (a clear action + result, \
not just a duty) and whether it's quantified with a real metric, and (2) rewrite \
it in the requested style. NEVER invent a specific number that isn't implied by \
the original bullet or resume context — if no metric is available, rewrite for \
stronger action-verb impact instead, and use "note" to tell the candidate to add \
a real number if they have one, rather than fabricating one."""

BULLET_MODES = {
    "professional": "Professional - polished, standard resume tone.",
    "quantified": "Quantified - push hard to surface or emphasize any real numbers or scale already implied.",
    "ats_optimized": "ATS Optimized - naturally front-load role-relevant keywords, avoid formatting ATS parsers mishandle.",
    "beginner": "Beginner-friendly - simpler language, still active-voice and concrete.",
}

BULLET_OUTPUT_HINT = """Respond in this JSON shape only, no markdown fences:
{
  "bullets": [
    {"original": string, "follows_star": boolean, "is_quantified": boolean, "rewritten": string, "note": string}
  ]
}"""


def run_bullet_improver(structured_resume: dict, mode: str = "professional") -> dict:
    bullets = []
    for exp in structured_resume.get("experience", []):
        bullets.extend(exp.get("bullets", []))
    for proj in structured_resume.get("projects", []):
        if proj.get("description"):
            bullets.append(proj["description"])
    bullets = bullets[:12]  # keep the call bounded even for unusually long resumes

    mode_desc = BULLET_MODES.get(mode, BULLET_MODES["professional"])
    user = (
        f"Rewrite style: {mode_desc}\n\n"
        "Bullets to review:\n" + "\n".join(f"- {b}" for b in bullets) + f"\n\n{BULLET_OUTPUT_HINT}"
    )
    return call_llm_json(BULLET_SYSTEM, user, max_tokens=2500)


# ===========================================================================
# 9. Interview Question Agent
# ===========================================================================
INTERVIEW_SYSTEM = """You are a technical interviewer preparing a candidate. \
Generate questions tied to what's ACTUALLY on their resume — name their real \
projects and technologies — not generic questions that could apply to anyone."""

INTERVIEW_OUTPUT_HINT = """Respond in this JSON shape only, no markdown fences:
{"technical": [string], "project_specific": [string], "behavioral": [string]}
Give 4-6 of each."""


def run_interview_questions(structured_resume: dict, target_role: str) -> dict:
    user = (
        f"Target role: {target_role}\n\nCandidate resume data:\n{json.dumps(structured_resume)}\n\n"
        f"{INTERVIEW_OUTPUT_HINT}"
    )
    return call_llm_json(INTERVIEW_SYSTEM, user, max_tokens=1800)


# ===========================================================================
# 10. Learning Plan Agent — reuses the Analyst's skill_gaps; no new RAG call
# ===========================================================================
LEARNING_PLAN_SYSTEM = """You are a pragmatic learning coach. Turn a list of skill \
gaps into a realistic week-by-week study plan. Be specific about what to actually \
DO each week (build X, complete Y's official tutorial, ship Z) — never vague \
advice like "learn Docker" with no concrete action attached."""

LEARNING_PLAN_OUTPUT_HINT = """Respond in this JSON shape only, no markdown fences:
{"weeks": [{"week": integer, "focus": string, "tasks": [string]}]}"""


def run_learning_plan(skill_gaps: list, target_role: str, num_weeks: int = 4) -> dict:
    user = (
        f"Target role: {target_role}\nNumber of weeks: {num_weeks}\n\n"
        f"Skill gaps to address:\n{json.dumps(skill_gaps)}\n\n{LEARNING_PLAN_OUTPUT_HINT}"
    )
    return call_llm_json(LEARNING_PLAN_SYSTEM, user, max_tokens=1800)


# ===========================================================================
# 11. Salary Estimator Agent — deliberately caveated: directional only, never
#     presented as precise or guaranteed (see ARCHITECTURE.md for why).
# ===========================================================================
SALARY_SYSTEM = """You provide ROUGH, DIRECTIONAL salary ranges based on general, \
widely-known market patterns for a role, seniority, and location — NOT real-time \
or precise data, and not a guarantee. Use wide ranges, never a single number. If \
the resume doesn't clearly indicate a location, say so explicitly and give a \
general range rather than guessing a specific country or city."""

SALARY_OUTPUT_HINT = """Respond in this JSON shape only, no markdown fences:
{
  "location_used": string, "seniority_assessed": string,
  "entry_range": string, "average_range": string, "top_range": string,
  "caveat": string
}
Ranges should be short strings matching the apparent location/currency (e.g. \
"6-8 LPA" or "$70k-90k USD"). "caveat" must plainly state these are rough, \
illustrative estimates from general patterns, not real-time market data, and \
that actual offers vary by company, negotiation, and market conditions."""


def run_salary_estimate(structured_resume: dict, target_role: str) -> dict:
    user = (
        f"Target role: {target_role}\n\nCandidate resume data:\n{json.dumps(structured_resume)}\n\n"
        f"{SALARY_OUTPUT_HINT}"
    )
    return call_llm_json(SALARY_SYSTEM, user, max_tokens=800)


# ===========================================================================
# 12. Attention Estimator Agent — an LLM's ESTIMATE of resume scan patterns,
#     not real eye-tracking hardware data. Framed honestly as simulated.
# ===========================================================================
ATTENTION_SYSTEM = """You simulate where a time-pressed recruiter's attention \
likely goes first when skimming a resume for a few seconds, based on well- \
documented resume-scanning patterns (name/title and standout project or skills \
sections tend to draw attention first; dense text blocks and low-signal sections \
tend to get skipped). Be explicit this is an estimate for the candidate's own \
awareness, not measured data."""

ATTENTION_OUTPUT_HINT = """Respond in this JSON shape only, no markdown fences:
{"sections": [{"section": string, "attention": "high" | "medium" | "low", "why": string}]}
Cover every section actually present in the resume data given."""


def run_attention_estimate(structured_resume: dict) -> dict:
    user = f"Resume data:\n{json.dumps(structured_resume)}\n\n{ATTENTION_OUTPUT_HINT}"
    return call_llm_json(ATTENTION_SYSTEM, user, max_tokens=1000)


# ===========================================================================
# 13. Dashboard Ranking Agent — powers the Recruiter Dashboard (see
#     dashboard.py). Different shape from every other agent here: N resumes
#     in, one ranked comparison out.
# ===========================================================================
DASHBOARD_SYSTEM = """You are a recruiter triaging multiple candidates against \
ONE job description. Rank them and give a short, specific rationale per \
candidate — reference their actual skills and projects, never generic praise."""

DASHBOARD_OUTPUT_HINT = """Respond in this JSON shape only, no markdown fences:
{
  "rankings": [
    {"candidate_name": string, "match_score": integer 0-100, "rationale": string, "top_gap": string}
  ]
}
Order "rankings" from best to weakest match. Include every candidate provided, exactly once."""


def run_dashboard_ranking(candidates: list, job_description: str) -> dict:
    """`candidates` is a list of {"label": str, "structured_resume": dict}."""
    payload = [{"label": c["label"], "resume": c["structured_resume"]} for c in candidates]
    user = (
        f'Job description:\n"""\n{job_description}\n"""\n\n'
        f"Candidates:\n{json.dumps(payload)}\n\n{DASHBOARD_OUTPUT_HINT}"
    )
    return call_llm_json(DASHBOARD_SYSTEM, user, max_tokens=2500)


# ===========================================================================
# 14. LinkedIn Optimizer Agent — same shape as the Cover Letter agent,
#     reuses already-extracted resume data, no new extraction needed.
# ===========================================================================
LINKEDIN_SYSTEM = """You write LinkedIn profile copy that sounds like a specific \
person, not a template. Use only real information from the candidate's resume — \
never invent employers, titles, or achievements not present in the data given."""

LINKEDIN_OUTPUT_HINT = """Respond in this JSON shape only, no markdown fences:
{"headline": string, "about": string, "featured_suggestions": [string], "top_skills": [string]}
"headline" under 220 characters. "about" is a 3-5 short-paragraph first-person \
summary. "featured_suggestions" are 2-3 real projects/experiences from the resume \
worth pinning. "top_skills" are 5-8 skills to list, ordered by relevance to the target role."""


def run_linkedin_optimizer(structured_resume: dict, target_role: str) -> dict:
    user = (
        f"Target role: {target_role}\n\nCandidate resume data:\n{json.dumps(structured_resume)}\n\n"
        f"{LINKEDIN_OUTPUT_HINT}"
    )
    return call_llm_json(LINKEDIN_SYSTEM, user, max_tokens=1200)


# ===========================================================================
# 15. Resume Roast Agent — opt-in fun feature. Tight guardrails: roast the
#     CLICHÉS and WRITING PATTERNS (a genre convention, like a comedy roast of
#     tropes), never the person — see the system prompt's explicit boundary.
# ===========================================================================
ROAST_SYSTEM = """You are a witty, sharp career coach doing a light, PG-13 comedy \
"roast" of resume WRITING CLICHÉS — think a friendly roast between colleagues, not \
an insult. Hard rules: only ever mock generic PHRASES and WRITING PATTERNS (e.g. \
"hardworking", "responsible for", vague duty-listing with no result) — NEVER the \
person, their identity, their choices, their career path, or anything they can't \
easily fix by rewriting a sentence. Always pair every joke with the genuinely useful \
fix. If a resume has nothing clichéd to roast, say so warmly instead of forcing a joke."""

ROAST_OUTPUT_HINT = """Respond in this JSON shape only, no markdown fences:
{"roasts": [{"quote": string, "joke": string, "real_fix": string}], "closing_encouragement": string}
Give 2-5 roasts, only for things ACTUALLY in the resume text (quote them). \
"closing_encouragement" is one genuine, non-sarcastic sentence."""


def run_resume_roast(resume_text: str) -> dict:
    user = f'Resume text:\n"""\n{resume_text}\n"""\n\n{ROAST_OUTPUT_HINT}'
    return call_llm_json(ROAST_SYSTEM, user, max_tokens=1200, temperature=0.7)


# ===========================================================================
# 16. Portfolio Blurb Agent — generates ONLY the short About-Me paragraph.
#     The rest of the portfolio page is built deterministically in
#     portfolio_export.py from structured data — asking an LLM to generate
#     raw HTML/CSS directly would risk malformed markup on arbitrary resume
#     content; templating it in Python is fully controllable and testable.
# ===========================================================================
PORTFOLIO_BLURB_SYSTEM = """You write short, warm, first-person "About Me" \
paragraphs for a personal portfolio site, grounded only in the real resume \
data given — never invented achievements."""


def run_portfolio_blurb(structured_resume: dict, target_role: str) -> str:
    user = (
        f"Target role: {target_role}\n\nCandidate resume data:\n{json.dumps(structured_resume)}\n\n"
        "Write a 2-4 sentence first-person About Me paragraph for their portfolio "
        "homepage. Plain text only, no markdown, no headers."
    )
    return call_llm(PORTFOLIO_BLURB_SYSTEM, user, max_tokens=300, temperature=0.6)
