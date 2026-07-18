# AI Powered Resume Analyzer

A multi agent resume analyzer built for the TDA Summer Bootcamp 26 capstone. Sign in with your email, then upload a resume PDF. A team of AI agents reads it, checks it against a knowledge base for your target role, and gives you a clear report with next steps. Your history is saved, so it is there again the next time you sign in with the same email.

Full design decisions are in ARCHITECTURE.md. A short build reflection is in WHAT_I_LEARNED.md.

## Signing in

The app asks for an email before anything else. This is not a real account. There is no password. The email is never verified. It is only used to save and reload your history on this app. See the Privacy note in the app's sidebar for more, and the Login and saved history section of ARCHITECTURE.md for the full reasoning.

## What it does

Upload a resume PDF and get:

* Strengths and skill gaps for your target role
* Suggested projects to build next
* A writing and ATS quality check
* A downloadable report, as Markdown or PDF
* A follow up chat about your report
* A saved history of past analyses you can reopen later

The app has five tabs. Analyze is the required capstone flow. The other four are bonus tools built on top of it.

* Analyze: the core pipeline, plus a job description match score, a skill chart, an ATS score breakdown, and your saved history
* Improve Bullets: rewrites your bullet points and checks them against the STAR method
* Interview and Career Prep: interview questions, a learning plan, and a salary estimate
* More Tools: cover letter, LinkedIn text, a portfolio webpage, and an attention estimate
* Recruiter Dashboard: compares several resumes against one job description

## How it works

The app runs six agents in order for every analysis.

1. Extractor reads the resume and turns it into structured data
2. Role Inference guesses your target role if you did not pick one
3. Analyst researches your role using a knowledge base and a real tool call, then finds strengths and gaps
4. Critique checks writing quality and formatting
5. Synthesizer combines everything into one report
6. Follow up answers questions about your report afterward

Every other tool in the app, like the bullet improver or the cover letter writer, is its own small agent that reuses the resume you already uploaded, instead of reading the PDF again.

## Bootcamp concepts used

* LLMs and APIs: llm_client.py
* Prompting: every agent's prompt in agents.py
* Streamlit, API keys, deployment: app.py and the steps below
* Agentic AI, tools: the Analyst agent's own search tool
* Agentic AI, memory: working memory during one run, and chat memory in follow up
* Agentic AI, workflows: workflow.py
* Multimodal AI: scanned PDFs are read with a vision model instead of failing
* RAG: rag_engine.py and six role files inside knowledge_base

## Project files

* app.py, the Streamlit app
* auth.py, the email gate
* storage.py, saves and loads your history using SQLite
* workflow.py, runs the six core agents in order
* agents.py, every agent and its prompt
* rag_engine.py, chunking, embeddings, and search
* llm_client.py, the Groq API wrapper
* pdf_utils.py, reads PDFs, including scanned ones
* report_export.py, turns the report into a PDF
* portfolio_export.py, builds the portfolio webpage
* dashboard.py, runs the recruiter dashboard
* knowledge_base, six files, one per role
* requirements.txt, .env.example, .gitignore

## Setup

You need Python 3.10 or newer and a free Groq API key from console.groq.com/keys. No card needed.

1. Make a virtual environment and activate it
2. Run pip install -r requirements.txt
3. Copy .env.example to .env and paste your key in
4. Run streamlit run app.py

The first search takes a bit longer while it downloads a small embedding model. After that it is cached on your machine.

Groq's free tier has real limits, around 30 requests a minute. One resume analysis uses five to seven calls, so this is usually fine. The app retries on its own if it hits a limit.

## Troubleshooting

If you see a warning about both PyFPDF and fpdf2 being installed, some other project on your machine installed the old PyFPDF package, which shares a name with fpdf2 and conflicts with it. This almost always means step 1 above was skipped and everything was installed into your main Python instead of a fresh virtual environment. Make a virtual environment, activate it, and run pip install -r requirements.txt again inside it. That keeps this project's packages separate from anything else on your machine.

If you see download progress bars for onnx.tar.gz the first time you run an analysis, that is normal. It is downloading the small embedding model ChromaDB uses for search, and it is only slow the first time. After that it is cached and future runs are fast.

## Deploying it

The capstone requires a live deployed app. Streamlit Community Cloud is free and simple.

1. Push this project to GitHub with these files at the root of the repo, not inside a subfolder
2. Go to share.streamlit.io and sign in with GitHub
3. Click Create app, then Yup, I have an app
4. Pick your repo, branch, and set the file path to app.py
5. Click Advanced settings and paste this into Secrets, with your real key
   ```
   GROQ_API_KEY = "your key here"
   ```
6. Click Deploy and wait a couple minutes
7. Test the live link before you submit it

## Limitations

A GitHub profile checker was actually built and tested against the real GitHub API. It hit a rate limit on the very first call from this shared environment. A deployed app on a shared cloud address would likely hit the same wall, so this feature was cut after testing, not skipped out of caution alone.

Voice and video features need audio and video tools this project does not have.

A multi language mode was left out since there was no way to check output quality in another language without spending real API calls on a live key.

A full resume document generated separately for each target role was left out too. It is a much bigger task than the other bonus features, with more chances for something to break. The Bullet Improver's different rewrite modes already solve most of the same need with far less risk.

## Future Improvements

There is no agent framework like LangGraph behind any of this, it is all plain Python. That was a deliberate choice for clarity, but it is worth revisiting for a larger version with more agents or branching logic. There is also no automatic way to score how good the agents' answers actually are, only a human reading them. The login is intentionally minimal, as explained above, and a real version of this app would need real authentication before storing anything sensitive.

## Credits

Built for the TDA Summer Bootcamp 26 capstone, Manipal Institute of Technology.
