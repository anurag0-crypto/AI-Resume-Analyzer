# GenAI / Agentic AI Engineer

## Core Responsibilities

This role builds systems on top of LLMs that don't just answer a single prompt,
but plan, call tools, and take multi-step actions toward a goal — think a resume
analyzer that researches a role, checks a candidate's skills against it, and
writes a report, rather than one prompt that guesses at all of that at once. The
hard part isn't calling an LLM API; it's orchestration, grounding answers in real
data (RAG), and keeping the system reliable when it runs thousands of times, not
just once in a demo.

## Must-Have Technical Skills

Strong Python (or TypeScript). A working mental model of how LLMs actually behave
— tokenization, context windows, and why models hallucinate — so failures can be
debugged instead of just re-prompted at random. Prompt engineering as a real
skill: role/system prompts, few-shot examples, and structured-output prompting,
not just "asking nicely." Practical RAG: chunking strategy, embeddings, vector
databases, and retrieval-quality tuning. And the core agentic-systems trio: tool
use / API orchestration, memory (short-term working state vs. longer-term
context), and explicit workflow design (what's a tool call vs. a sub-agent vs. a
hardcoded step).

## Tools & Technologies

An LLM provider SDK (Anthropic, OpenAI, or both), a vector database (ChromaDB,
Pinecone, Weaviate, or pgvector), Streamlit or a lightweight web framework for
fast prototyping, and — for larger systems — an agent-orchestration framework
such as LangChain, LangGraph, CrewAI, or AutoGen. The Model Context Protocol
(MCP) has emerged as a standard way to expose tools/data sources to agents
across providers, and is increasingly worth knowing even at a basic level.

## Trending / High-Demand Skills (2026)

Hiring has clearly shifted from "can you call an LLM API" to "can you make an
agentic system reliable at scale": eval design (repeatable ways to measure
whether an agent's outputs are actually correct) is now considered one of the
hardest skills to fake, and portfolios that show real eval rigor stand out.
RAG is described by hiring teams as "table stakes" for applied AI roles — assumed
baseline, not a differentiator on its own — which raises the bar on demonstrating
retrieval *quality*, not just retrieval existing. Multi-agent design (multiple
specialized agents coordinating on one task) and observability/cost monitoring in
production are both growing fast as more agentic systems move from demo to
production. Just as valuable: knowing when *not* to reach for an agent — hiring
managers explicitly value engineers who can justify a simpler, more predictable
pipeline over an autonomous one when reliability matters more than flexibility.

## Common Resume Red Flags

"Built a chatbot with the OpenAI/Claude API" with no detail about prompting
strategy, evaluation, or failure handling reads as a weekend tutorial, not
engineering. Calling something "agentic" when it's really one prompt with no
tool use, memory, or multi-step reasoning — reviewers in this field notice that
distinction quickly. No mention of how outputs were checked for correctness (no
eval story at all) is a common gap. RAG mentioned with no detail about chunking
strategy or how retrieval quality was verified suggests it was copy-pasted from a
tutorial rather than understood.

## Strong Project Types That Stand Out

A project with two or more distinct agents that each have a clear, narrow
responsibility and hand off a well-defined piece of state to the next step, with
the workflow made explicit (not hidden inside one giant prompt) — this is the
single clearest signal of "agentic," not just "LLM-powered." A RAG project where
the write-up explains *why* the chunking size and retrieval-k were chosen, and
shows at least one concrete example of retrieval actually improving an answer
versus not using it. A project where the LLM has a genuine tool it can choose to
call (not a step that always fires) — this demonstrates real tool-use design
rather than a fixed pipeline dressed up as an agent.

## High-Impact Resume Bullet Patterns

Name the architecture, not just the API: "Designed a multi-agent workflow with a
retrieval tool backed by a ChromaDB vector store" tells a reviewer far more than
"Used AI to analyze data." Where possible, mention how correctness was verified
(a small eval set, a manual spot-check process, or a specific metric) — this is
the detail that's currently rarest and most valued on junior resumes in this
field. If cost or latency was a design constraint (e.g., choosing a smaller model
for a sub-task), say so; it signals production thinking, not just prototype
thinking.
