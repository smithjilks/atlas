# web

The Atlas web app: Next.js (App Router) with shadcn/ui, themed from the Figma design system.

## Running it

```bash
pnpm install
pnpm dev        # http://localhost:3000
```

The app talks to the API through the gateway, so start the backend first (`make up`, then core
and gateway). Settings, in `web/.env.local` or the environment:

| Variable            | Default                 | Purpose                         |
| ------------------- | ----------------------- | ------------------------------- |
| `ATLAS_GATEWAY_URL` | `http://localhost:8080` | Where server code calls the API |

## How sign-in works

- Server actions call the API and keep its token in an `httpOnly`, `SameSite=Lax` cookie that
  expires with the token. Page scripts never see the token, and the browser never calls the API
  directly.
- `proxy.ts` sends signed-out visitors to `/sign-in` (and back afterwards), using the cookie alone.
- Pages call `getSession()` / `requireSession()` (`lib/auth/session.ts`), which check the token
  with the API once per request, so a removed member or a changed role shows up at once.
- The UI hides what the session's permissions don't allow, but the API checks every request.

## Adding components

```bash
pnpm exec shadcn add <component>
```

Answer "no" when asked to overwrite existing files: `components/ui` carries the design system's
changes to the generated components.
