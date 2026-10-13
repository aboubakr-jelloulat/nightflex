# React + TypeScript + Vite

## Email login verification

From **Account menu → Profile**, turn on **Two-step verification** with one
click. This trusts the current signed-in session; no password dialog, QR code,
setup key, or enrollment code is required. It does not mark the email verified.
This is email-based two-step verification, not NIST-compliant MFA.

Manual testing with an expendable account and a working inbox:

1. Turn the switch on, reload, and confirm it stays on and you remain signed in.
2. Sign out and sign in. Check the inbox for a six-digit code, then enter it in
   **Check your email**. No session is issued before successful verification.
3. Submit a wrong code and confirm you remain signed out. Use **Resend code**
   after its cooldown. The previous code must fail; the new code must work.
4. Codes expire after five minutes. The overall sign-in challenge expires after
   ten minutes. Resending does not reset failed-attempt counters or that deadline.
5. Confirm the profile has no **Account recovery** section, generation/download
   controls, or recovery-code option in login and security verification forms.
6. Turn the switch off. It disables protection directly, with no password/code
   form or success message. You remain signed in with a replacement session;
   previous sessions and outstanding challenges are invalidated. Reload and
   confirm it stays off. A failed request keeps it on and shows an error.
7. With protection enabled, deletion and Google connection updates require an
   action-specific code. Changing email requires a code to the old address and
   confirmation of the new address; the old address stays active until completion.
8. After an email change, sign in again. After disabling protection, check that
   ordinary sign-in no longer prompts for a code.

Existing authenticator accounts keep their protection. Turning on the email
switch for these accounts requires their password and current authenticator
code before switching methods.

The switch is unavailable when email delivery/enrollment is not configured.
Closing or refreshing an unfinished verification clears the browser form. If
email access is lost, there is no automatic recovery route or password/OAuth-only
bypass. Keep access to your inbox; legacy authenticator accounts must retain their
authenticator. Recovery codes are no longer generated or accepted.
Never share verification codes.

## OAuth completion

Google, 42 Intra, and Facebook callbacks show the shared authentication background
while completion is pending. The next visible step is password setup, verification,
or the dashboard. There is no intermediate provider sign-in card. Password and
verification forms stay visible while their submissions are pending.

Each OAuth session/finish request has a 30-second timeout. Failed completion shows
an error and **Back to sign in**; single-use completion requests are not retried
automatically.

Manual checks for each provider:

1. Sign in with an existing account, with and without two-step verification.
   Confirm the next required form or dashboard appears without a completion card.
2. Sign in with a new account or one requiring a password. Confirm password setup
   stays visible while saving, then transitions directly to the next step.
3. Use browser network throttling to inspect pending transitions. Confirm no
   provider heading, completion message, or intermediate back link flashes.
4. Try an expired callback and a failed/offline request. Confirm an actionable
   error appears. A stalled request should time out rather than wait indefinitely.
5. Navigate away while completion is pending. Confirm a late response does not
   redirect you or establish a session.

## API configuration

Access tokens stay in memory. Session responses expose `access_token` and
`token_type`; refresh credentials are delivered only in the host-only,
httpOnly `nightflex_refresh_token` cookie scoped to `/api/v1/auth`.
The cookie uses `SameSite=Lax` and `Secure` on HTTPS. It persists until the
session's absolute deadline (seven days by default); rotation does not extend it.

`POST /api/v1/auth/refresh` and `POST /api/v1/auth/logout` use the cookie,
no request body, same-origin credentials, and `X-Nightflex-Auth: 1`.
The backend validates the request origin. Logout is idempotent and returns 204.
Startup restoration and access-token renewal share one refresh operation;
Web Locks serialize refresh/logout across tabs, and BroadcastChannel propagates
logout. Supported browsers must provide these APIs.

Deploy the frontend and auth-service changes together. Legacy refresh tokens in
sessionStorage/localStorage are deleted without exchange, so existing users
must sign in again once after the migration. No database migration is required.

Run client concurrency regression tests with `npm test`, then `npm run build`
and `npm run lint`. Browser checks through the gateway should cover reload and
browser restart restoration, simultaneous expiry in two tabs, logout during
refresh, and playback after sign-in. Inspect storage and network responses to
confirm refresh credentials appear only in the httpOnly cookie.

All frontend API requests use the browser's current origin and go through the
public gateway. Open the app through its gateway URL; cross-origin API overrides
are not supported.

Service modules only use versioned paths such as `/api/v1/movies`,
`/api/v1/comments`, `/api/v1/watch-history`, and `/api/v1/stream`.

This template provides a minimal setup to get React working in Vite with HMR and some Oxlint rules.

Currently, two official plugins are available:

- [@vitejs/plugin-react](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react) uses [Oxc](https://oxc.rs)
- [@vitejs/plugin-react-swc](https://github.com/vitejs/vite-plugin-react/blob/main/packages/plugin-react-swc) uses [SWC](https://swc.rs/)

## React Compiler

The React Compiler is not enabled on this template because of its impact on dev & build performances. To add it, see [this documentation](https://react.dev/learn/react-compiler/installation).

## Expanding the Oxlint configuration

If you are developing a production application, we recommend enabling type-aware lint rules by installing `oxlint-tsgolint` and editing `.oxlintrc.json`:

```json
{
  "$schema": "./node_modules/oxlint/configuration_schema.json",
  "plugins": ["react", "typescript", "oxc"],
  "options": {
    "typeAware": true
  },
  "rules": {
    "react/rules-of-hooks": "error",
    "react/only-export-components": ["warn", { "allowConstantExport": true }]
  }
}
```

See the [Oxlint rules documentation](https://oxc.rs/docs/guide/usage/linter/rules) for the full list of rules and categories.
