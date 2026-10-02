# Google sign-in setup

This implementation uses the authorization-code flow with OpenID Connect,
state, nonce, and PKCE. Google is used only for identity; Nightflex continues
issuing its own access/refresh tokens. No Google API access or refresh tokens
are saved.

## Configuration

Create a **Web application** OAuth client in Google Cloud / Google Auth Platform.
Configure Nightflex's branding/support contact and audience. Start with the
testing setup appropriate to the Google project and add testers if required.
Request only `openid email profile`.

Set these backend settings (do not put the client secret in frontend code):

```dotenv
FRONTEND_URL=https://YOUR-CODESPACE-3000.app.github.dev
GOOGLE_CLIENT_ID=YOUR_CLIENT_ID.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=YOUR_CLIENT_SECRET
GOOGLE_REDIRECT_URI=https://YOUR-CODESPACE-3000.app.github.dev/api/v1/auth/google/callback
```

The redirect URI must exactly match the URI registered in Google Cloud, including
the path and port. It must use the **same origin as the frontend**, whose existing
`/api/v1` proxy forwards the callback to auth-service. Use an HTTPS origin; HTTP
is accepted only for localhost/127.0.0.1 development. Register the production
origin separately. Update the settings when the Codespace address changes.
Store secrets in the private backend environment using your existing deployment
secret mechanism. Gmail SMTP credentials are unrelated to these credentials.

Install auth-service requirements and run `alembic upgrade head` before starting
the updated backend. The existing auth-service container startup already runs
migrations. The new migration only adds `google_login_attempts`.

`GET /api/v1/auth/google/config` returns `{"enabled":true}` only when the three
Google settings are present and the redirect URI agrees with `FRONTEND_URL`.
Otherwise the frontend leaves Google unavailable; password login still works.

## Flow

1. `/api/v1/auth/google/start?source=login` (or `register`) sets an HttpOnly,
   SameSite=Lax, host-only cookie and redirects to Google. Production uses Secure.
2. `/api/v1/auth/google/callback` consumes the state once, exchanges the code,
   validates Google's signature/issuer/audience/expiry and the nonce, and stores
   only the verified identity in the temporary database record.
3. The browser returns to `/auth/google/complete` without credentials in the URL.
4. The page reads `/api/v1/auth/google/session`. Linked users POST `/finish`;
   new users choose a username and confirm names before POSTing `/register`.
5. Both POSTs require the configured frontend Origin and the browser-bound CSRF
   header from `/session`. Completion consumes the attempt and issues normal
   Nightflex tokens in a no-store JSON response.

Attempts expire after ten minutes. Starting a new attempt replaces this browser's
previous attempt and prunes expired records. Successful and failed attempts are
removed. Unfinished expired records are inaccessible and pruned on the next start.
The cookie path is `/api/v1/auth/google`. No token or credential belongs in logs;
Uvicorn redacts callback query strings. Any separately configured proxy/access
logging must likewise avoid recording callback query parameters.

## Account rules

- Google `sub`, not email, identifies a linked account. A provider email change
  never changes or merges the existing Nightflex account.
- Unlinked identities whose email is already registered are rejected. Users must
  use their existing login method; connecting/disconnecting accounts is deferred.
- Registration creates user + Google link + Nightflex session in one transaction.
- Google-only accounts have no password. Password reset does not establish one,
  and the profile API rejects email changes with an explanatory error.
- An account with Nightflex's 2FA flag is not granted a session through this flow;
  a real 2FA challenge is outside this implementation.
- Name fields are prefilled when available. Avatars are not imported.
- Facebook, 42, One Tap, Gmail access, and automatic account linking are not enabled.

## Verification

Run `python -m pytest -q tests` from auth-service with test database/JWT settings.
Tests use an isolated SQLite database and simulated Google responses. Identity
tests use real RSA-signed test tokens and local verification keys; no Google
credentials or real emails are required.

For live validation, configure the actual client, then test new registration,
returning login, cancellation, an existing-password email collision, username
conflicts, refresh/logout, and expired/replayed attempts. A live Google login
cannot be verified until real credentials and the registered redirect are set.
