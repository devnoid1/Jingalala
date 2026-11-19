# PostHog AI Observability setup

## Status

The Google Gen AI Python wrapper is wired for the Gemini fallback in `src/sidekick/brain/llm_streamer.py`. The integration is **wired but not live-verified**: no model request was sent during setup.

## What changed

- Selected `ai-observability-google-python` because `requirements.txt` declares `google-genai==3.2.0`; no higher-level LLM framework is used for these generations.
- Reused the existing `posthog` dependency (`posthog>=7.69.0,<8`) and the application's shared PostHog client. No dependency or lockfile changes were needed.
- Completed the existing wrapped Gemini request with:
  - a shared `posthog_trace_id` for the current generation context;
  - `$ai_session_id`, using the existing request context when available and a stable per-process sidekick session otherwise;
  - `posthog_distinct_id` when a caller has already supplied one.
- Existing direct HTTP/manual AI capture and existing PostHog initialization, identification, event capture, and dashboards were left unchanged.

## Trace model

- **Conversation/session:** the app's chat service already uses `conversation-{conversation_id}` as its AI session. The Sidekick Gemini fallback does not expose a conversation field, so its fallback uses a stable process session ID.
- **Turn/trace:** `current_generation_context()` supplies one trace ID for the current turn. The wrapped Gemini request forwards it as `posthog_trace_id`.
- **User:** the Sidekick endpoint has no authenticated user in scope, so its Gemini events remain anonymous unless upstream code has already established a generation context with a distinct ID.
- **Tools:** no Gemini tool registration or dispatch loop was found, so no `$ai_span` events were added.

## Environment configuration

`POSTHOG_PROJECT_TOKEN` and `POSTHOG_HOST` are already present in the project's `.env` configuration and are read by the existing backend settings/client. They were not changed. The Gemini API key continues to come from the application's existing configuration.

## Privacy mode

Privacy mode is explicitly **off** for the wrapped Gemini call in `src/sidekick/brain/llm_streamer.py` through `posthog_privacy_mode=False`. This captures prompt and completion content for SDK-captured Gemini generations.

Enable privacy mode before sending prompts or responses whose sensitive content must not be stored in PostHog. Change the request override at that call site to `posthog_privacy_mode=True` (or configure `privacy_mode=True` on the PostHog Python client for SDK-wide behavior). Privacy mode excludes `$ai_input` and `$ai_output_choices` from SDK-captured events; it does not retroactively remove stored events or automatically redact unrelated custom properties.

See [AI Observability privacy mode](https://posthog.com/docs/ai-observability/privacy-mode).

## Verify with a real request

1. Start the backend with its configured PostHog and Gemini environment values.
2. Send a request to `POST /api/sidekick/ask-llm` with a `query` body. Ensure the local Ollama service is unavailable so the request reaches the Gemini fallback.
3. Open **AI Observability → Traces** and inspect the latest generation.
4. Confirm that it reports `gemini-1.5-flash`, has a session ID, and carries the request trace ID. A second Sidekick turn in the same process should share the fallback session but have a new trace.

## Verification performed

- Passed: `.venv/bin/python -m compileall src main.py` completed successfully, including `src/sidekick/brain/llm_streamer.py`.
- Not completed: the project `npm run lint:python` script uses an unavailable system `python`; the virtual environment also has no `pip`, and this environment blocks the standalone import command. Confirm the wrapper import in the deployment environment before release, then use a live request to verify delivery in PostHog.
