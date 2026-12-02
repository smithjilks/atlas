# web

The Atlas web app: Next.js (App Router) with shadcn/ui, themed from the Figma design system.

## Running it

```bash
pnpm install
pnpm dev        # http://localhost:3000
```

`make up` (from the repo root) runs the whole system, this app included, at http://localhost:3000.
To work on the app with hot reload, stop its container (`docker compose stop web`) and run
`pnpm dev`; it talks to the API through the gateway. Settings, in `web/.env.local` or the
environment:

| Variable            | Default                 | Purpose                         |
| ------------------- | ----------------------- | ------------------------------- |
| `ATLAS_GATEWAY_URL` | `http://localhost:8080` | Where server code calls the API |

## How sign-in works

- Server actions call the API and keep its tokens in `httpOnly`, `SameSite=Lax` cookies:
  `atlas_session` holds the 15-minute access token and `atlas_refresh` the refresh token. Page
  scripts never see either, and the browser never calls the API directly.
- `proxy.ts` refreshes before a request when the access token is missing or about to expire, so
  pages always render with a valid token; Next.js hands the new cookies to the page rendering
  that same request. Each refresh token works once (the API ends the sign-in if one is reused),
  lapses after 7 days unused, and a sign-in lasts at most 30 days.
- `proxy.ts` also sends signed-out visitors to `/sign-in` (and back afterwards), from the cookies
  alone.
- Signing out (or leaving a workspace) ends the sign-in on the API too, so a copied refresh token
  stops working.
- Pages call `getSession()` / `requireSession()` (`lib/auth/session.ts`), which check the token
  with the API once per request, so a removed member or a changed role shows up at once.
- The UI hides what the session's permissions don't allow, but the API checks every request.

## End-to-end tests

Playwright drives the app in Chromium against the real backend, and reads invitation emails from
Mailpit's API. With the backend running (`make up`, or `make infra` with core, the gateway and the
ingestion worker on the host), plus the AI service's stand-in model for the Ask tests:

```bash
cd ai-service
uv run python -m tests.fake_model --port 11435 --token-delay 0.1 &   # streams like a model, citing [1]
uv run atlas-ai &
```

```bash
pnpm exec playwright install chromium   # once
pnpm test:e2e                           # starts pnpm dev, or reuses one on port 3000
```

Tests sign up fresh accounts with unique emails, so they run in parallel and against a database
that already has data. CI runs the same suite (the `e2e` job) and uploads the report and service
logs when it fails.

The Ask test sets its workspace's model to Ollama at `E2E_FAKE_MODEL_URL` (default
`http://localhost:11435`), so no real provider or API key is needed.

## Asking questions

`/ask` is a conversation with the workspace's documents:

- **Streaming.** The browser posts each question to the `/ask/stream` route handler, which adds
  the API token from the session cookie (the browser never sees it) and passes the gateway's
  server-sent events straight through. Text appears as the model writes it; once the final
  `citations` event arrives, each `[n]` becomes a chip that opens the cited passage.
- **Stop.** The Stop button aborts the request. The abort travels through the route handler, the
  gateway and the AI service to the model provider, so the model stops too; a stopped answer
  isn't saved.
- **Follow-ups and history.** The first answer starts a conversation (saved in core, visible only
  to you) and puts its id in the address (`/ask?c=…`), so a refresh reopens it; later questions
  are asked in the same conversation, and the AI service reads its recent messages to understand
  them. Past conversations are listed beside the chat (in a sheet on small screens), and can be
  deleted.

Each workspace brings its own model: admins choose the provider (Anthropic, OpenAI, DeepSeek or
Ollama), model and API key in `/settings`. Until they do, the Ask page says so, and links admins
to Settings. Provider logos come from LobeHub's MIT-licensed icon set, copied into
`components/ai/provider-icons.tsx`.

## Adding components

```bash
pnpm exec shadcn add <component>
```

Answer "no" when asked to overwrite existing files: `components/ui` carries the design system's
changes to the generated components.
