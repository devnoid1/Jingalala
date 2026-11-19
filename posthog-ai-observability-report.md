# PostHog analytics

## What is sent

- Browser: `$pageview` with the route path and `user_session_started` after a signed-in account's analytics preference is loaded. Autocapture, session replay and IP capture are disabled.
- API: `api_request_completed` for API route templates, HTTP method/status, duration and environment. It never includes query strings, request/response bodies, or literal path IDs.
- Product: named events such as `job_saved`, `application_created`, `resume_tailoring_started`, `chat_message_sent` and `billing_checkout_started`, with limited categorical/count properties.
- AI: `$ai_generation` metadata only (provider, model, timing, tokens, trace/session IDs and error type). Prompt and completion content is not sent; the Gemini wrapper's privacy mode is enabled too.

The browser and server use the same pseudonymous auth ID. Email addresses and names are not sent as person properties. A user's opt-out is stored in the browser and account, is propagated to API requests, and is checked by queued resume tasks.

## Configuration and live verification

Set the public project key/region as `VITE_POSTHOG_KEY` and `VITE_POSTHOG_HOST` in the frontend build environment. Set `POSTHOG_PROJECT_TOKEN` and the matching `POSTHOG_HOST` on the API and workers. Use the project key, never a personal API key. Apply database migrations before deploying.

No live request was sent during code changes. After deploying, visit the site, sign in, and trigger a product action; verify `$pageview`, `user_session_started`, `api_request_completed`, and the corresponding product event in PostHog. Confirm the captured properties contain no user content. Test opt-out and confirm new browser/API/AI events stop.
