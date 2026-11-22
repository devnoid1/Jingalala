"""RAG assistant: answers from retrieved passages only, with citations, and says "I don't know" otherwise.

Two stores share one table (`rag_chunks`):
  catalog  public data every user can see (jobs, companies, founder names and roles; NEVER contact details)
  user     one user's own data (resume profile, applications; NEVER application notes or contact details)
A user-scope row is only ever read through its owner's id (store.search builds the filter itself, there is no way to
pass a different one), and the table's CHECK constraint refuses a row that mixes the two.

Modules: router (GET /rag/status, POST /rag/ask, /rag/reindex-me) · embeddings (Ollama/OpenAI-compatible client) · chunking · store (upsert + search) · sources (what gets
indexed) · indexer (batch jobs) · answer (retrieve -> prompt -> cited answer).
"""
