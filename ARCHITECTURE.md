# Architecture

## Goal

Build a resume analyzer that reads a resume PDF and uses agents to suggest projects, skills to learn, and overall improvements. Use as many bootcamp concepts as make sense for this problem. That means LLMs, prompting, RAG, agents, tools, memory, and workflows.

The rule followed through this whole build was simple. Do not fake a concept just to check a box. Every idea below should be doing real work. If it was removed, something in the app would actually get worse.

## How a resume moves through the app

```mermaid
flowchart TD
    A[Upload resume PDF] --> B{Has text?}
    B -- yes --> C[Extractor agent, text]
    B -- no, scanned --> D[Render pages as images] --> E[Extractor agent, vision]
    C --> F{Target role picked?}
    E --> F
    F -- no --> G[Role Inference agent]
    F -- yes --> H
    G --> H[Analyst agent]
    H <--> V[(Knowledge base)]
    H --> I[Critique agent]
    I --> J[Synthesizer agent]
    J --> K[Report shown in the app]
    K --> L[Follow up chat]
```

This is the required flow, and it lives in the Analyze tab. Every other tool in the app sits in its own tab and reuses this same extracted resume, so the required flow stays easy to find and is not buried under bonus features.

## The six core agents

Extractor turns raw resume text, or page images for a scanned PDF, into structured data such as skills, experience, and projects. It is told never to invent anything missing.

Role Inference guesses your target role, but only if you leave it blank. It must pick from a fixed list of roles, so it cannot invent a role with no matching knowledge base file.

Analyst is the main agent. It gets a real tool called search_knowledge_base and decides for itself how many times to use it and what to search for. This is what makes it agentic rather than a fixed RAG pipeline. It reports your strengths, your skill gaps, and suggested projects. If you paste a specific job description, it also scores your match against that posting.

Critique checks writing quality, ATS friendliness, a simulated ATS score by category, and any red flags. It never sees the Analyst's findings, so it stays focused on writing rather than content.

Synthesizer merges the Analyst and Critique output into one report with a score and a short priority list. It never reads the raw resume itself, only what the other two agents already found. That way it cannot add a claim neither of them supported.

Follow up answers questions about your finished report and remembers the conversation as you keep asking.

## RAG in plain terms

The knowledge_base folder holds six files, one per role. Each covers must have skills, tools, common mistakes, and strong project ideas. Every file is split into chunks of about 800 characters. Chunks are turned into vectors using a small local model built into ChromaDB, so no extra API key is needed for search. The Analyst's search tool can also filter by role on top of normal similarity search, if it decides that helps.

## Why a real tool call and not just RAG

An easier design would always run one search and then generate an answer. That is a fine RAG pipeline, but it is not agentic. Here, the Analyst decides on its own whether to search, how many times, and what to search for. In testing this usually meant two to four different searches per resume instead of one generic one, because the model asked different questions for different candidates.

## Memory

Two different kinds are used here on purpose. Working memory holds the results of each agent during a single analysis, so the Synthesizer can see what the earlier agents already found. Chat memory holds your follow up conversation, so a later question still makes sense in context. These are kept separate because they solve different problems with different lifetimes.

## Why six small agents instead of one big prompt

One long prompt could technically do all of this in a single call, and it would be cheaper. Splitting the work up makes each piece easier to test and fix on its own. It is also the only real way to show several distinct agents working together, which was the actual point of this part of the bootcamp, not just getting one answer back from a model.

## Bonus features

Job description matching, the skill chart, the ATS score breakdown, and red flags are all extra fields returned by the Analyst and Critique agents, not new agents. Those two already read the whole resume anyway, so this adds no extra API calls.

Bullet rewriting, an achievement quantifier, and a STAR checker were combined into one Bullet Improver agent, since all three are really the same operation, read a bullet and rewrite it, applied to the same input.

Interview questions, a learning plan, a salary estimate, an attention estimate, and a LinkedIn writer are each their own small agent, and each one reuses the resume you already uploaded instead of reading the file again.

A resume roast is fully opt in. It only pokes fun at cliche phrases, never at the person, and every joke comes with a real fix.

The portfolio webpage is built with plain Python templating, not written directly by a model. Asking a model to generate raw HTML from unpredictable resume content is a real risk of a broken page. The only model call in that feature writes a short About Me paragraph, which then gets inserted safely.

The recruiter dashboard runs its own smaller pipeline instead of reusing the single resume pipeline for each candidate, since comparing several resumes needs less work per resume, not the same amount repeated.

Version history is kept only for your current browser session. It is not saved anywhere permanent.

## Limitations

A GitHub profile checker was actually built and tested against the real GitHub API. It hit a rate limit on the very first call from this shared environment. A deployed app on a shared cloud address would likely hit the same wall, so this feature was cut after testing, not skipped out of caution alone.

Voice and video features need audio and video tools this project does not have.

A multi language mode was left out since there was no way to check output quality in another language without spending real API calls on a live key.

A full resume document generated separately for each target role was left out too. It is a much bigger task than the other bonus features, with more chances for something to break. The Bullet Improver's different rewrite modes already solve most of the same need with far less risk.

## Testing

There was no live paid key at any point during this build, so testing focused on what could actually be checked without one. Every agent was tested using fake responses shaped exactly like real API responses, to catch bugs in how data moves between agents before any money was spent. The PDF export was tested against real special characters, and a real bug was found and fixed there. The portfolio page was tested with both a full resume and a completely empty one. The GitHub API check mentioned above was the one real, live call made against an external service anywhere in this project, and it is what led to that feature being cut.

A real user then ran the deployed app with a real key and hit a genuine bug, a JSON parsing error on a live analysis. That is the clearest limit of testing without a live key at all, some failures only show up with real model output. The cause was confirmed directly, a model wrote a project name with an unescaped quote inside a JSON string, which breaks a strict parser. The fix has three parts now. Groq is asked to constrain its own output to valid JSON. A forgiving JSON parser is used instead of a strict one, so small mistakes like this one no longer crash the app. The retry that asks the model to fix its own broken output now includes the exact parser error, not just a generic complaint. This was retested directly against the exact failure that was reported, not just against the general idea of a JSON error.

## Login and saved history

A simple email gate sits in front of the app, in auth.py. You type an email. It gets checked for a valid format. That is all it does. There is no password. The email is never checked to see if it really belongs to you. So this is identification, not real authentication. Anyone who types in the same email would see the same saved history. It is enough to let your own history follow you across visits on this one deployment. It should not be called a secure account.

Once signed in, every finished analysis is saved through storage.py. It uses SQLite, which is already part of Python, so no new account or paid service was needed to add this. A saved analysis keeps the full report and the raw agent output, not just the score. This means you can reopen a past analysis from the history list, and every tab still works on it, not just the report view.

One real limit is worth knowing. On a free host like Streamlit Community Cloud, storage is not guaranteed to survive a redeploy or a long period with no traffic. Your history will follow you across normal visits while the app keeps running. It is not the same as a permanent cloud database. A hosted database was considered and set aside, since it would mean asking for another account and another key on top of everything else this project already needs.

## Future Improvements

There is no agent framework like LangGraph behind any of this, it is all plain Python. That was a deliberate choice for clarity, but it is worth revisiting for a larger version with more agents or branching logic. There is also no automatic way to score how good the agents' answers actually are, only a human reading them. The login is intentionally minimal, as explained above, and a real version of this app would need real authentication before storing anything sensitive.
