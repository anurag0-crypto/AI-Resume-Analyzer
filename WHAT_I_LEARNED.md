# What I Learned

The exact shape you ask for in a prompt matters more than how nicely you word it. A strict schema plus one retry for bad output fixed most reliability problems.

An agent is only really agentic if it can choose to use a tool on its own. A fixed search then generate step is just RAG with an extra step, not an agent making a decision.

Good RAG depends on good source content and sensible chunking far more than on which embedding model or vector database you pick.

Memory inside one run of a pipeline and memory across a chat conversation are two different problems. They needed two different designs, not one shared idea of memory.

Splitting work across several small agents makes debugging much easier, but it costs more API calls and more code to manage. That tradeoff should be made on purpose, not by default.

Testing an app that calls a paid API, without a paid key, is still possible. Faking the API responses and running the whole pipeline against them caught a real bug before a single real call was made.
