"""Help assistant: answers only questions about using Jingalala, from the product's own text, with guardrails in code.

Why it is built on retrieval and not on a trained model: what the assistant may say changes whenever a price, a policy or a
screen changes, and a fine-tuned model can't be corrected line by line. Here the facts are data (`facts.json`, generated
from the website's own files, and `guides.py`), the model only rephrases retrieved passages, and `guard.py` decides in code
what may be shown. Staying on topic is retrieval's job: if nothing in the knowledge base is close to the question, the
chat model is never called.

Modules: router (GET /help/status, POST /help/ask) · service (the pipeline and its fallbacks) · guard (input and output
rules) · knowledge (passages) · guides (hand-written how-tos) · indexer (embed the passages) · facts.json (generated:
`node jobify/scripts/export-help-facts.mjs`, checked by tests/test_help_assistant.py).

It shares the RAG assistant's embedding client, store and concurrency gate (`src/jobify/rag/`); help passages are catalog rows
with source_type "help" and a search scope of their own, so job questions never surface them and help questions never see
jobs, companies or any user's data.
"""
