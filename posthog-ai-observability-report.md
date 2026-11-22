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

### Deployment checklist

- **Vercel frontend:** set `VITE_POSTHOG_KEY` to the US project's public `phc_` project key and `VITE_POSTHOG_HOST=https://us.i.posthog.com` in the Vercel project's Production environment, then redeploy. The Vite key is compiled into the browser bundle; never put a personal `phx_` API key in a `VITE_*` variable.
- **Render API and worker:** `render.yaml` declares `POSTHOG_PROJECT_TOKEN` as a dashboard-managed value and the US host. Set the same `phc_` project key on both services in Render.
- **Docker Compose:** `docker-compose.prod.yml` forwards `POSTHOG_PROJECT_TOKEN` and `POSTHOG_HOST` from the deployment environment or `.env.production` to the API and workers.
- **Fly.io:** set `POSTHOG_PROJECT_TOKEN` as a Fly secret and `POSTHOG_HOST` to the project's region. Do not commit either value.
- **Warehouse:** “Found in your code” means the wizard detected a dependency/configuration, not that a source is connected. Do not sync the application database wholesale: it contains emails, resumes, chat contents, onboarding answers, and payment identifiers. If warehouse reporting is needed, expose only approved, read-only, PII-free views and enter the connection credentials directly in PostHog.
- **Wizard authentication:** the wizard's `--api-key` option is for a personal PostHog API key (`phx_`), not the `phc_` project key used by the SDK. Run the wizard in an interactive terminal; `-y` only confirms npm package execution.
