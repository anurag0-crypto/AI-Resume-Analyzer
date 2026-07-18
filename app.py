"""
app.py
------
Streamlit front-end (Bootcamp Week 3: Streamlit Basics, Handling API Keys,
Basic Deployment). This file is intentionally thin — all the actual
intelligence lives in workflow.py / agents.py / rag_engine.py / dashboard.py
— because the UI's only job is: collect input, show progress, render
results, and hold session memory.

A simple email gate (auth.py) sits in front of everything else, and
completed analyses are saved per email through storage.py so your history
follows you across visits on this deployment. Neither one is real
authentication. See auth.py and ARCHITECTURE.md for what that means.

With this many features, a single flat page would be unusable, so the UI is
split into tabs. Every tab except "Analyze" and "Recruiter Dashboard"
depends on having run at least one analysis first (needs a structured
resume in session state) — see `_require_analysis()`.
"""

import altair as alt
import pandas as pd
from dotenv import load_dotenv
import streamlit as st

import agents
import auth
import dashboard
import llm_client
import pdf_utils
import portfolio_export
import rag_engine
import report_export
import storage
import workflow

load_dotenv()

st.set_page_config(page_title="AI Resume Analyzer", page_icon="📄", layout="wide")

# ---------------------------------------------------------------------------
# Login gate, must run before anything else, including the sidebar
# ---------------------------------------------------------------------------
if "user_email" not in st.session_state:
    st.title("📄 AI-Powered Resume Analyzer")
    st.write(
        "Enter your email to continue. This saves your analysis history on this "
        "app so it is here again the next time you visit."
    )
    with st.form("login_form"):
        email_input = st.text_input("Your email")
        submitted = st.form_submit_button("Continue")
    if submitted:
        if auth.is_valid_email(email_input):
            st.session_state["user_email"] = auth.normalize_email(email_input)
            st.rerun()
        else:
            st.error("That does not look like a valid email address. Please check it and try again.")
    st.stop()

# ---------------------------------------------------------------------------
# Sidebar: account and settings, shared across every tab
# ---------------------------------------------------------------------------
with st.sidebar:
    st.caption(f"Signed in as **{st.session_state['user_email']}**")
    if st.button("Log out"):
        for key in list(st.session_state.keys()):
            del st.session_state[key]
        st.rerun()
    with st.expander("Privacy"):
        st.caption(
            "Signing in only checks that your email looks valid, it is not verified "
            "and there is no password. Saved analyses are stored on this app's "
            "server, tied to that email, and are not encrypted. Anyone who signs in "
            "with the same email would see the same saved history, so avoid using "
            "this for anything sensitive. You can delete your history any time below."
        )
        if st.button("Delete all my saved history", type="secondary"):
            deleted = storage.delete_history(st.session_state["user_email"])
            st.success(f"Deleted {deleted} saved analyses.")

    st.divider()
    st.header("⚙️ Settings")

    model_label = st.selectbox("Model", list(llm_client.MODEL_OPTIONS.keys()))
    st.session_state["model_label"] = model_label

    st.divider()
    role_options = ["Auto-detect"] + rag_engine.available_roles()
    target_role = st.selectbox(
        "Target role",
        role_options,
        help="Leave on Auto-detect and the Role Inference Agent will pick one from your resume.",
    )

    st.divider()
    st.caption(
        "Built for the TDA Summer Bootcamp '26 capstone — a multi-agent, "
        "RAG-grounded resume analyzer. See README.md / ARCHITECTURE.md for design details."
    )

st.title("📄 AI-Powered Resume Analyzer")
st.write(
    "Upload your resume as a PDF. A team of AI agents extracts your experience, "
    "researches your target role against a RAG knowledge base, and gives you a "
    "prioritized report — plus tools for bullets, interview prep, and more."
)


def _require_analysis() -> bool:
    if "structured_resume" not in st.session_state:
        st.info("👈 Run an analysis in the **Analyze** tab first — every tool here builds on it.")
        return False
    return True


tab_analyze, tab_improve, tab_prepare, tab_extras, tab_dashboard = st.tabs(
    ["📄 Analyze", "✍️ Improve Bullets", "🎯 Interview & Career Prep", "🔗 More Tools", "📊 Recruiter Dashboard"]
)

# ===========================================================================
# TAB 1 — Analyze (the core pipeline)
# ===========================================================================
with tab_analyze:
    uploaded = st.file_uploader("Upload your resume (PDF)", type=["pdf"])

    with st.expander("➕ Paste a specific job description (optional, for a tailored match score)"):
        job_description = st.text_area(
            "Job description",
            height=150,
            placeholder="Paste the full posting here to get a match score and matched/missing "
            "requirements scored against THIS specific job, on top of the general role analysis.",
            label_visibility="collapsed",
        )

    analyze_clicked = st.button("Analyze Resume", type="primary", disabled=uploaded is None)

    if analyze_clicked and uploaded is not None:
        pdf_bytes = uploaded.read()
        status = st.status("Running the agent workflow...", expanded=True)

        def progress(step: str):
            status.write(f"🔹 {step}")

        try:
            state = workflow.run_workflow(pdf_bytes, target_role, job_description, progress_callback=progress)
        except RuntimeError as e:
            status.update(label="Failed", state="error")
            st.error(str(e))
            st.stop()
        except Exception as e:  # noqa: BLE001
            status.update(label="Failed", state="error")
            st.error(f"Something went wrong during analysis: {e}")
            st.stop()

        status.update(label="Analysis complete!", state="complete")
        st.session_state["report"] = state.final_report
        st.session_state["analyst_output"] = state.analyst_output
        st.session_state["critique_output"] = state.critique_output
        st.session_state["structured_resume"] = state.structured_resume
        st.session_state["resume_text"] = state.resume_text
        st.session_state["resolved_role"] = state.target_role
        st.session_state["job_description"] = job_description
        st.session_state["is_scanned"] = state.is_scanned
        st.session_state["chat_history"] = []
        for k in ("cover_letter", "bullet_result", "roast_result", "interview_result",
                  "learning_plan_result", "salary_result", "attention_result",
                  "linkedin_result", "portfolio_html"):
            st.session_state.pop(k, None)

        # Save this analysis to this account's history so it is here again next visit.
        try:
            storage.save_analysis(
                st.session_state["user_email"],
                uploaded.name,
                state.target_role,
                state.is_scanned,
                state.structured_resume,
                state.analyst_output,
                state.critique_output,
                state.final_report,
            )
        except Exception as e:  # noqa: BLE001
            st.warning(f"Analysis complete, but saving it to your history failed: {e}")

    # --- Account history, saved across visits, not just this session ---
    history = storage.get_history(st.session_state["user_email"])
    if history:
        with st.expander(f"🔄 Your history — {len(history)} saved analyses", expanded=False):
            hdf = pd.DataFrame(history)
            chart = (
                alt.Chart(hdf)
                .mark_line(point=True)
                .encode(
                    x=alt.X("id:O", title="Analysis", sort="ascending"),
                    y=alt.Y("overall_score:Q", title="Overall Score", scale=alt.Scale(domain=[0, 10])),
                    tooltip=["created_at", "resume_filename", "target_role", "overall_score"],
                )
            )
            st.altair_chart(chart, use_container_width=True)
            st.dataframe(
                hdf.rename(columns={
                    "created_at": "When", "resume_filename": "File",
                    "target_role": "Role", "overall_score": "Score",
                })[["When", "File", "Role", "Score"]],
                use_container_width=True, hide_index=True,
            )
            st.caption("Saved to this app tied to your email. See the Privacy note in the sidebar for what that does and does not mean.")

            reload_options = {
                f'{h["resume_filename"]} · {h["target_role"]} · {h["overall_score"]}/10 · {h["created_at"][:16]}': h["id"]
                for h in history
            }
            picked_label = st.selectbox("Reload a past analysis", list(reload_options.keys()))
            if st.button("Load this analysis"):
                loaded = storage.load_analysis(reload_options[picked_label], st.session_state["user_email"])
                if loaded:
                    st.session_state["report"] = loaded["final_report"]
                    st.session_state["analyst_output"] = loaded["analyst_output"]
                    st.session_state["critique_output"] = loaded["critique_output"]
                    st.session_state["structured_resume"] = loaded["structured_resume"]
                    st.session_state["resolved_role"] = loaded["target_role"]
                    st.session_state["is_scanned"] = loaded["is_scanned"]
                    st.session_state["chat_history"] = []
                    st.rerun()
                else:
                    st.error("Could not load that analysis.")

    if "report" in st.session_state:
        report = st.session_state["report"]
        st.header("Your Report")

        if st.session_state.get("is_scanned"):
            st.warning(
                "This PDF had no selectable text layer, so it was read using image-based "
                "(multimodal) extraction. See the top writing-feedback note below — most "
                "ATS systems can't parse scanned PDFs at all."
            )

        col1, col2 = st.columns([1, 3])
        with col1:
            st.metric("Overall Score", f"{report.get('overall_score', '-')}/10")
            st.caption(f"Target role: {st.session_state.get('resolved_role', '—')}")
            st.write("**Top priorities:**")
            for p in report.get("top_3_priorities", []):
                st.write(f"- {p}")
        with col2:
            st.info(report.get("headline_summary", ""))

        jd_match = (st.session_state.get("analyst_output") or {}).get("jd_match")
        if jd_match:
            st.subheader("🎯 Job Description Match")
            mcol1, mcol2 = st.columns([1, 3])
            with mcol1:
                st.metric("Match Score", f"{jd_match.get('match_score', '-')}/100")
            with mcol2:
                matched = jd_match.get("matched_requirements", [])
                missing = jd_match.get("missing_requirements", [])
                if matched:
                    st.write("**✅ Matched:** " + ", ".join(matched))
                if missing:
                    st.write("**⚠️ Missing:** " + ", ".join(missing))

        st.markdown(report.get("full_report_markdown", "_No report was generated._"))

        # ATS category score breakdown (bonus: ATS Simulator)
        cat_scores = (st.session_state.get("critique_output") or {}).get("category_scores")
        if cat_scores:
            st.subheader("🧪 Simulated ATS Score Breakdown")
            cdf = pd.DataFrame([{"category": k.title(), "score": v} for k, v in cat_scores.items()])
            cchart = (
                alt.Chart(cdf)
                .mark_bar(color="#2F6F5E")
                .encode(
                    x=alt.X("score:Q", scale=alt.Scale(domain=[0, 100]), title=None),
                    y=alt.Y("category:N", sort="-x", title=None),
                    tooltip=["category", "score"],
                )
                .properties(height=max(140, 45 * len(cdf)))
            )
            st.altair_chart(cchart, use_container_width=True)
            st.caption("A simulated estimate from the Critique Agent reading your resume text — not a real ATS vendor's parser.")

        # Red flags (bonus: Resume Red Flags)
        red_flags = (st.session_state.get("critique_output") or {}).get("red_flags")
        if red_flags:
            st.subheader("⚠️ Red Flags")
            sev_icon = {"high": "🔴", "medium": "🟡", "low": "🟢"}
            for rf in red_flags:
                st.write(f"{sev_icon.get(rf.get('severity'), '⚪')} {rf.get('flag', '')}")

        # Skill coverage chart
        coverage = (st.session_state.get("analyst_output") or {}).get("skill_coverage")
        if coverage:
            st.subheader("📊 Skill Coverage")
            level_score = {"missing": 0, "partial": 1, "strong": 2}
            df = pd.DataFrame(
                [
                    {"skill": c.get("skill", ""), "level": c.get("level", "missing"), "evidence": c.get("evidence", "")}
                    for c in coverage
                    if c.get("level") in level_score
                ]
            )
            if not df.empty:
                df["score"] = df["level"].map(level_score)
                chart = (
                    alt.Chart(df)
                    .mark_bar()
                    .encode(
                        x=alt.X("score:Q", scale=alt.Scale(domain=[0, 2]), title=None, axis=None),
                        y=alt.Y("skill:N", sort="-x", title=None),
                        color=alt.Color(
                            "level:N",
                            scale=alt.Scale(domain=["missing", "partial", "strong"], range=["#e05c5c", "#e0b34d", "#4caf7d"]),
                            legend=alt.Legend(title="Coverage"),
                        ),
                        tooltip=["skill", "level", "evidence"],
                    )
                    .properties(height=max(140, 45 * len(df)))
                )
                st.altair_chart(chart, use_container_width=True)
                st.caption("Hover a bar for the evidence behind that rating.")

        # Resume Timeline (bonus) — display-only, uses the LLM's own extracted
        # order/labels rather than parsing arbitrary date strings ourselves.
        sres = st.session_state.get("structured_resume", {})
        timeline_items = []
        for e in sres.get("experience", []):
            label = " · ".join(x for x in [e.get("title", ""), e.get("organization", "")] if x)
            timeline_items.append((e.get("duration", ""), label, "Experience"))
        for p in sres.get("education", []):
            label = " · ".join(x for x in [p.get("degree", ""), p.get("institution", "")] if x)
            timeline_items.append((p.get("year", ""), label, "Education"))
        if timeline_items:
            with st.expander("🕒 Resume Timeline"):
                for when, label, kind in timeline_items:
                    st.write(f"**{when or '—'}** · {label}  \n_{kind}_")

        dl_col1, dl_col2 = st.columns(2)
        with dl_col1:
            st.download_button(
                "⬇️ Download report as Markdown",
                data=report.get("full_report_markdown", ""),
                file_name="resume_analysis_report.md",
                mime="text/markdown",
                use_container_width=True,
            )
        with dl_col2:
            try:
                pdf_bytes_out = report_export.markdown_to_pdf(
                    report.get("full_report_markdown", ""),
                    candidate_name=sres.get("name", ""),
                    target_role=st.session_state.get("resolved_role", ""),
                    score=report.get("overall_score"),
                )
                st.download_button(
                    "⬇️ Download report as PDF",
                    data=pdf_bytes_out,
                    file_name="resume_analysis_report.pdf",
                    mime="application/pdf",
                    use_container_width=True,
                )
            except Exception as e:  # noqa: BLE001
                st.caption(f"PDF export unavailable: {e}")

        with st.expander("Raw agent outputs (for debugging / demo purposes)"):
            st.json({"analyst_output": st.session_state.get("analyst_output"), "critique_output": st.session_state.get("critique_output")})

        st.divider()
        st.subheader("💬 Ask a follow-up question")
        st.caption("This agent remembers your report and this conversation as it answers.")
        for msg in st.session_state.get("chat_history", []):
            with st.chat_message(msg["role"]):
                st.write(msg["content"])
        question = st.chat_input("e.g. Which project should I build first?")
        if question:
            st.session_state["chat_history"].append({"role": "user", "content": question})
            with st.chat_message("user"):
                st.write(question)
            with st.chat_message("assistant"):
                with st.spinner("Thinking..."):
                    try:
                        answer = agents.run_followup(
                            report.get("full_report_markdown", ""), st.session_state["chat_history"][:-1], question
                        )
                    except Exception as e:  # noqa: BLE001
                        answer = f"Sorry, something went wrong answering that: {e}"
                st.write(answer)
            st.session_state["chat_history"].append({"role": "assistant", "content": answer})
    elif not analyze_clicked:
        st.caption("Upload a PDF and click **Analyze Resume** to get started.")

# ===========================================================================
# TAB 2 — Improve Bullets (Bullet Improver + Resume Roast)
# ===========================================================================
with tab_improve:
    if _require_analysis():
        st.subheader("✍️ Bullet Improver")
        st.caption("Rewrites your experience/project bullets, checks STAR structure, and flags un-quantified claims.")
        mode_label = st.selectbox(
            "Rewrite style",
            list(agents.BULLET_MODES.keys()),
            format_func=lambda k: agents.BULLET_MODES[k].split(" - ")[0],
        )
        if st.button("Improve my bullets"):
            with st.spinner("Rewriting..."):
                try:
                    st.session_state["bullet_result"] = agents.run_bullet_improver(
                        st.session_state["structured_resume"], mode=mode_label
                    )
                except Exception as e:  # noqa: BLE001
                    st.error(f"Couldn't improve bullets: {e}")

        if st.session_state.get("bullet_result"):
            for b in st.session_state["bullet_result"].get("bullets", []):
                with st.container(border=True):
                    st.caption("Original")
                    st.write(b.get("original", ""))
                    st.caption("Rewritten")
                    st.write(f"**{b.get('rewritten', '')}**")
                    badges = []
                    badges.append("✅ STAR" if b.get("follows_star") else "◻️ Not STAR-structured")
                    badges.append("✅ Quantified" if b.get("is_quantified") else "◻️ Not quantified")
                    st.caption(" · ".join(badges))
                    if b.get("note"):
                        st.caption(f"💡 {b['note']}")

        st.divider()
        st.subheader("😂 AI Resume Roast (optional, just for fun)")
        st.caption("A light, PG-13 roast of resume clichés — every joke comes with a real fix. Purely opt-in.")
        if st.button("Roast my resume"):
            with st.spinner("Warming up..."):
                try:
                    st.session_state["roast_result"] = agents.run_resume_roast(st.session_state.get("resume_text", "") or str(st.session_state["structured_resume"]))
                except Exception as e:  # noqa: BLE001
                    st.error(f"Couldn't roast this resume: {e}")

        if st.session_state.get("roast_result"):
            for r in st.session_state["roast_result"].get("roasts", []):
                with st.container(border=True):
                    st.caption(f'"{r.get("quote", "")}"')
                    st.write(f"🔥 {r.get('joke', '')}")
                    st.write(f"💡 **Real fix:** {r.get('real_fix', '')}")
            closing = st.session_state["roast_result"].get("closing_encouragement")
            if closing:
                st.success(closing)

# ===========================================================================
# TAB 3 — Interview & Career Prep (Interview Questions + Learning Plan + Salary)
# ===========================================================================
with tab_prepare:
    if _require_analysis():
        st.subheader("🎤 Interview Question Generator")
        if st.button("Generate interview questions"):
            with st.spinner("Preparing questions..."):
                try:
                    st.session_state["interview_result"] = agents.run_interview_questions(
                        st.session_state["structured_resume"], st.session_state.get("resolved_role", target_role)
                    )
                except Exception as e:  # noqa: BLE001
                    st.error(f"Couldn't generate questions: {e}")

        if st.session_state.get("interview_result"):
            iv = st.session_state["interview_result"]
            c1, c2, c3 = st.columns(3)
            for col, key, title in [(c1, "technical", "🔧 Technical"), (c2, "project_specific", "📁 Project-specific"), (c3, "behavioral", "🤝 Behavioral")]:
                with col:
                    st.markdown(f"**{title}**")
                    for q in iv.get(key, []):
                        st.write(f"- {q}")

        st.divider()
        st.subheader("🧠 Personalized Learning Plan")
        weeks = st.slider("Number of weeks", min_value=2, max_value=8, value=4)
        if st.button("Generate learning plan"):
            skill_gaps = (st.session_state.get("analyst_output") or {}).get("skill_gaps", [])
            with st.spinner("Building your roadmap..."):
                try:
                    st.session_state["learning_plan_result"] = agents.run_learning_plan(
                        skill_gaps, st.session_state.get("resolved_role", target_role), num_weeks=weeks
                    )
                except Exception as e:  # noqa: BLE001
                    st.error(f"Couldn't build a learning plan: {e}")

        if st.session_state.get("learning_plan_result"):
            for w in st.session_state["learning_plan_result"].get("weeks", []):
                with st.expander(f"Week {w.get('week', '?')} — {w.get('focus', '')}"):
                    for t in w.get("tasks", []):
                        st.write(f"- {t}")

        st.divider()
        st.subheader("💰 Salary Estimator")
        st.caption("Rough, directional estimate from general market patterns — not real-time data, not a guarantee.")
        if st.button("Estimate salary range"):
            with st.spinner("Estimating..."):
                try:
                    st.session_state["salary_result"] = agents.run_salary_estimate(
                        st.session_state["structured_resume"], st.session_state.get("resolved_role", target_role)
                    )
                except Exception as e:  # noqa: BLE001
                    st.error(f"Couldn't estimate salary: {e}")

        if st.session_state.get("salary_result"):
            sr = st.session_state["salary_result"]
            st.caption(f"Location used: {sr.get('location_used', '—')} · Seniority assessed: {sr.get('seniority_assessed', '—')}")
            c1, c2, c3 = st.columns(3)
            c1.metric("Entry", sr.get("entry_range", "—"))
            c2.metric("Average", sr.get("average_range", "—"))
            c3.metric("Top companies", sr.get("top_range", "—"))
            st.caption(f"⚠️ {sr.get('caveat', '')}")

# ===========================================================================
# TAB 4 — More Tools (Cover Letter, LinkedIn, Portfolio, Attention Estimator)
# ===========================================================================
with tab_extras:
    if _require_analysis():
        st.subheader("✉️ Cover Letter Generator")
        if st.button("Generate cover letter"):
            with st.spinner("Drafting..."):
                try:
                    st.session_state["cover_letter"] = agents.run_cover_letter(
                        st.session_state["structured_resume"],
                        st.session_state.get("resolved_role", target_role),
                        st.session_state.get("job_description", ""),
                    )
                except Exception as e:  # noqa: BLE001
                    st.error(f"Couldn't generate a cover letter: {e}")
        if st.session_state.get("cover_letter"):
            st.text_area("Draft cover letter", st.session_state["cover_letter"], height=240)
            st.download_button("⬇️ Download cover letter", data=st.session_state["cover_letter"], file_name="cover_letter.txt", mime="text/plain")

        st.divider()
        st.subheader("💼 LinkedIn Optimizer")
        if st.button("Generate LinkedIn copy"):
            with st.spinner("Writing..."):
                try:
                    st.session_state["linkedin_result"] = agents.run_linkedin_optimizer(
                        st.session_state["structured_resume"], st.session_state.get("resolved_role", target_role)
                    )
                except Exception as e:  # noqa: BLE001
                    st.error(f"Couldn't generate LinkedIn copy: {e}")
        if st.session_state.get("linkedin_result"):
            lk = st.session_state["linkedin_result"]
            st.text_input("Headline", lk.get("headline", ""))
            st.text_area("About", lk.get("about", ""), height=160)
            if lk.get("featured_suggestions"):
                st.write("**Pin these to Featured:**")
                for f in lk["featured_suggestions"]:
                    st.write(f"- {f}")
            if lk.get("top_skills"):
                st.write("**Top skills to list:** " + ", ".join(lk["top_skills"]))

        st.divider()
        st.subheader("🌐 Portfolio Page Generator")
        st.caption("A single downloadable HTML file, built from your resume data — deterministic templating, not raw LLM-generated markup.")
        if st.button("Generate portfolio page"):
            with st.spinner("Building your page..."):
                try:
                    blurb = agents.run_portfolio_blurb(
                        st.session_state["structured_resume"], st.session_state.get("resolved_role", target_role)
                    )
                    st.session_state["portfolio_html"] = portfolio_export.build_portfolio_html(
                        st.session_state["structured_resume"], blurb, st.session_state.get("resolved_role", target_role)
                    )
                except Exception as e:  # noqa: BLE001
                    st.error(f"Couldn't build the portfolio page: {e}")
        if st.session_state.get("portfolio_html"):
            st.download_button(
                "⬇️ Download portfolio.html",
                data=st.session_state["portfolio_html"],
                file_name="portfolio.html",
                mime="text/html",
            )
            with st.expander("Preview"):
                st.components.v1.html(st.session_state["portfolio_html"], height=600, scrolling=True)

        st.divider()
        st.subheader("👀 Recruiter Attention Estimate")
        st.caption("A simulated estimate of what a fast-skimming recruiter notices first — not real eye-tracking data.")
        if st.button("Estimate attention"):
            with st.spinner("Estimating..."):
                try:
                    st.session_state["attention_result"] = agents.run_attention_estimate(st.session_state["structured_resume"])
                except Exception as e:  # noqa: BLE001
                    st.error(f"Couldn't estimate attention: {e}")
        if st.session_state.get("attention_result"):
            icon = {"high": "🔥", "medium": "😐", "low": "❄️"}
            for s in st.session_state["attention_result"].get("sections", []):
                st.write(f"{icon.get(s.get('attention'), '·')} **{s.get('section', '')}** — {s.get('why', '')}")

# ===========================================================================
# TAB 5 — Recruiter Dashboard (multi-resume comparison; independent of the
# single-resume flow above — see dashboard.py for why it's a separate,
# lighter orchestrator rather than run_workflow() called N times)
# ===========================================================================
with tab_dashboard:
    st.subheader("📊 Recruiter Dashboard")
    st.caption("Upload several resumes and one job description to get a ranked comparison.")

    dash_jd = st.text_area("Job description", height=150, key="dash_jd")
    dash_files = st.file_uploader("Upload resumes (PDF, multiple allowed)", type=["pdf"], accept_multiple_files=True, key="dash_files")

    if st.button("Compare candidates", disabled=not dash_files or not dash_jd.strip()):
        dash_status = st.status("Comparing candidates...", expanded=True)

        def dash_progress(step: str):
            dash_status.write(f"🔹 {step}")

        try:
            files_payload = [(f.name, f.read()) for f in dash_files]
            result = dashboard.run_dashboard(files_payload, dash_jd, progress_callback=dash_progress)
            dash_status.update(label="Done!", state="complete")
            st.session_state["dashboard_result"] = result
        except RuntimeError as e:
            dash_status.update(label="Failed", state="error")
            st.error(str(e))
        except Exception as e:  # noqa: BLE001
            dash_status.update(label="Failed", state="error")
            st.error(f"Something went wrong comparing candidates: {e}")

    if st.session_state.get("dashboard_result"):
        rankings = st.session_state["dashboard_result"]["rankings"].get("rankings", [])
        if rankings:
            rdf = pd.DataFrame(rankings)
            st.dataframe(
                rdf.rename(columns={"candidate_name": "Candidate", "match_score": "Match", "rationale": "Why", "top_gap": "Top Gap"}),
                use_container_width=True,
                hide_index=True,
            )
            rchart = (
                alt.Chart(rdf)
                .mark_bar(color="#2F6F5E")
                .encode(
                    x=alt.X("match_score:Q", scale=alt.Scale(domain=[0, 100]), title="Match Score"),
                    y=alt.Y("candidate_name:N", sort="-x", title=None),
                    tooltip=["candidate_name", "match_score", "top_gap"],
                )
                .properties(height=max(140, 45 * len(rdf)))
            )
            st.altair_chart(rchart, use_container_width=True)
