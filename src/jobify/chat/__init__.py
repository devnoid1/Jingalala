"""Chat: conversations with an LLM over SSE. The backend stays; the Chat screen was replaced by resume/.

  router.py     conversations CRUD and POST /conversations/{id}/messages (streamed, abortable)
  service.py    charge on accept, refund only if the provider fails before any text, per-user rate limits
  context.py    the per-request grounding (matching profile, portfolio draft, board summary; never notes or emails)
  providers.py  the ChatProvider protocol and the OpenAI-compatible adapter (Ollama, OpenRouter, HF, custom), a
                fallback chain, and filters that never show reasoning tokens; also used by resume/tailoring/llm.py
"""
