"""
portfolio_export.py
--------------------
Bonus feature: turns the extracted resume into a single, self-contained
portfolio HTML page.

Deliberately NOT "ask the LLM to write HTML" — arbitrary resume content
(missing fields, unpredictable list lengths, special characters) makes that
a real malformed-markup risk. Instead, everything here is plain Python
string templating against a fixed structure: fully deterministic, and the
only genuinely variable part (list lengths, missing sections) is handled
with explicit guards below. The single LLM call in this feature
(agents.run_portfolio_blurb) only produces the short About-Me paragraph,
which is escaped before insertion like every other field.

Design direction (see frontend-design skill): a technical portfolio for a
GenAI/software audience, so the display face is a monospace (evokes code
without going full dark-mode-terminal cliché) paired with a humanist sans
for body text; warm paper background rather than the generic
near-black-plus-neon or cream-plus-terracotta looks.
"""

import html


def _esc(value) -> str:
    return html.escape(str(value)) if value else ""


def _skills_html(skills: list) -> str:
    if not skills:
        return ""
    return "\n".join(f'<span class="pill">{_esc(s)}</span>' for s in skills)


def _projects_html(projects: list) -> str:
    if not projects:
        return '<p class="muted">No projects listed.</p>'
    cards = []
    for p in projects:
        techs = p.get("technologies") or []
        tech_html = "".join(f'<span class="tag">{_esc(t)}</span>' for t in techs)
        cards.append(
            f"""<article class="card">
  <h3>{_esc(p.get('name', 'Untitled project'))}</h3>
  <p>{_esc(p.get('description', ''))}</p>
  <div class="tags">{tech_html}</div>
</article>"""
        )
    return "\n".join(cards)


def _experience_html(experience: list) -> str:
    if not experience:
        return ""
    items = []
    for e in experience:
        bullets = e.get("bullets") or []
        bullets_html = "".join(f"<li>{_esc(b)}</li>" for b in bullets)
        title = _esc(e.get("title", ""))
        org = _esc(e.get("organization", ""))
        duration = _esc(e.get("duration", ""))
        header = " · ".join(x for x in [title, org] if x)
        items.append(
            f"""<div class="exp-item">
  <div class="exp-head"><strong>{header}</strong><span class="muted">{duration}</span></div>
  <ul>{bullets_html}</ul>
</div>"""
        )
    return "\n".join(items)


def _education_html(education: list) -> str:
    if not education:
        return ""
    items = []
    for ed in education:
        line = " · ".join(
            x for x in [_esc(ed.get("degree", "")), _esc(ed.get("institution", "")), _esc(ed.get("year", ""))] if x
        )
        items.append(f"<li>{line}</li>")
    return "\n".join(items)


def _links_html(links: list) -> str:
    if not links:
        return ""
    out = []
    for link in links:
        href = str(link)
        if not href.startswith(("http://", "https://")):
            href = "https://" + href
        out.append(f'<a href="{_esc(href)}" target="_blank" rel="noopener">{_esc(link)}</a>')
    return " &nbsp;·&nbsp; ".join(out)


def build_portfolio_html(structured_resume: dict, about_blurb: str, target_role: str = "") -> str:
    name = _esc(structured_resume.get("name") or "Your Name")
    contact = structured_resume.get("contact") or {}
    location = _esc(contact.get("location", ""))
    email = _esc(contact.get("email", ""))
    links_html = _links_html(contact.get("links") or [])

    meta_bits = [b for b in [location, email] if b]
    meta_line = " &nbsp;·&nbsp; ".join(meta_bits)

    skills_html = _skills_html(structured_resume.get("skills") or [])
    projects_html = _projects_html(structured_resume.get("projects") or [])
    experience_html = _experience_html(structured_resume.get("experience") or [])
    education_html = _education_html(structured_resume.get("education") or [])
    role_line = _esc(target_role)

    experience_section = (
        f"""<section>
  <h2><span class="eyebrow">02</span> Experience</h2>
  {experience_html}
</section>"""
        if experience_html
        else ""
    )
    education_section = (
        f"""<section>
  <h2><span class="eyebrow">04</span> Education</h2>
  <ul class="edu-list">{education_html}</ul>
</section>"""
        if education_html
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{name} — Portfolio</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@500;600&family=IBM+Plex+Sans:wght@400;500;600&display=swap" rel="stylesheet">
<style>
  :root {{
    --bg: #FAF8F3;
    --ink: #20261F;
    --muted: #6b6f66;
    --accent: #2F6F5E;
    --accent-2: #B8860B;
    --card: #FFFFFF;
    --border: #E4E0D6;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    background: var(--bg);
    color: var(--ink);
    font-family: 'IBM Plex Sans', -apple-system, sans-serif;
    line-height: 1.55;
  }}
  .wrap {{ max-width: 760px; margin: 0 auto; padding: 64px 24px 96px; }}
  h1 {{
    font-family: 'IBM Plex Mono', monospace;
    font-size: clamp(28px, 5vw, 40px);
    font-weight: 600;
    margin: 0 0 6px;
    letter-spacing: -0.01em;
  }}
  .role {{ color: var(--accent); font-family: 'IBM Plex Mono', monospace; font-weight: 500; margin-bottom: 14px; }}
  .muted {{ color: var(--muted); font-size: 0.92em; }}
  .meta {{ color: var(--muted); margin-bottom: 28px; font-size: 0.95em; }}
  .meta a {{ color: var(--accent); text-decoration: none; }}
  .meta a:hover {{ text-decoration: underline; }}
  .about {{ font-size: 1.08em; max-width: 62ch; margin-bottom: 48px; }}
  section {{ margin-bottom: 44px; }}
  h2 {{
    font-family: 'IBM Plex Mono', monospace;
    font-size: 0.95em;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: var(--ink);
    border-bottom: 1px solid var(--border);
    padding-bottom: 10px;
    margin-bottom: 20px;
  }}
  .eyebrow {{ color: var(--accent-2); margin-right: 8px; }}
  .pill {{
    display: inline-block;
    font-family: 'IBM Plex Mono', monospace;
    font-size: 0.82em;
    background: var(--card);
    border: 1px solid var(--border);
    color: var(--ink);
    padding: 5px 11px;
    border-radius: 3px;
    margin: 0 8px 8px 0;
  }}
  .card {{
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 20px 22px;
    margin-bottom: 16px;
  }}
  .card h3 {{ margin: 0 0 8px; font-size: 1.08em; }}
  .card p {{ margin: 0 0 10px; color: #383d34; }}
  .tags {{ display: flex; flex-wrap: wrap; gap: 6px; }}
  .tag {{
    font-family: 'IBM Plex Mono', monospace;
    font-size: 0.76em;
    color: var(--accent);
    background: #EEF4F1;
    padding: 3px 8px;
    border-radius: 3px;
  }}
  .exp-item {{ margin-bottom: 18px; }}
  .exp-head {{ display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap; margin-bottom: 6px; }}
  .exp-item ul {{ margin: 0; padding-left: 20px; color: #383d34; }}
  .edu-list {{ list-style: none; padding: 0; margin: 0; color: #383d34; }}
  .edu-list li {{ padding: 6px 0; border-bottom: 1px solid var(--border); }}
  footer {{ margin-top: 60px; color: var(--muted); font-size: 0.85em; font-family: 'IBM Plex Mono', monospace; }}
  @media (max-width: 600px) {{
    .wrap {{ padding: 40px 18px 64px; }}
    .exp-head {{ flex-direction: column; gap: 2px; }}
  }}
</style>
</head>
<body>
<div class="wrap">
  <h1>{name}</h1>
  {f'<div class="role">{role_line}</div>' if role_line else ''}
  <div class="meta">{meta_line}{' &nbsp;·&nbsp; ' if meta_line and links_html else ''}{links_html}</div>

  <p class="about">{_esc(about_blurb)}</p>

  <section>
    <h2><span class="eyebrow">01</span> Skills</h2>
    <div>{skills_html}</div>
  </section>

  {experience_section}

  <section>
    <h2><span class="eyebrow">03</span> Projects</h2>
    {projects_html}
  </section>

  {education_section}

  <footer>Generated from a resume with the AI-Powered Resume Analyzer — TDA Summer Bootcamp '26.</footer>
</div>
</body>
</html>"""
