# NeuroLens login rate-limiting design review — 25 December 2026

## Status

**Design review only. No login limiter or production configuration was changed.** The deployment's storage durability, instance count, and trusted proxy boundary have not been verified.

## Confirmed application path

- The active Streamlit entry point is `app.py`; its account login calls the local `authenticate_user()` helper.
- The primary account database path is `APP_DIR / "neurolens_data.db"`.
- The login helper rejects invalid input lengths, uses PBKDF2-HMAC-SHA256 with 310,000 iterations, and performs a dummy verification for unknown or ambiguous identifiers.
- No persistent failed-login counter, cooldown, or account-login rate-limit helper was found in the active `app.py` path. Other lockout code in the file is for the private-vault feature, not account login.
- Supabase credentials are read and a client is initialized, but the inspected `app.py` contains no `supabase.*` data/auth calls. This does not establish a Supabase-backed rate limiter.
- `modules/auth.py` and `modules/security.py` are separate legacy modules and are not imported by the inspected `app.py` entry point. Their authentication/PIN behavior must not be confused with the active account-login flow.
- `.streamlit/config.toml` currently sets the upload-size limit only; no Streamlit OIDC configuration is present in that file.

## Risk

Repeated login attempts can repeatedly trigger expensive PBKDF2 verification. The active login path has no durable throttling control. Per-session counters would be bypassable by creating new sessions; process-memory counters would not coordinate across app instances or survive restarts.

A simplistic permanent account lockout is also unsafe: an attacker could intentionally lock out a legitimate account.

## Recommended architecture — pending deployment verification

1. **Edge protection:** configure a rate limit or managed challenge at the hosting edge/WAF for login traffic. Use client-IP data only when the hosting proxy boundary and header provenance are documented. Never trust arbitrary client-supplied `X-Forwarded-For` values.
2. **Shared application limiter:** use a durable, shared store with an atomic increment/expiry operation. A candidate is a dedicated Supabase/Postgres RPC or a managed Redis service, but neither is currently implemented or verified for this purpose.
3. **Privacy-preserving identity key:** derive a keyed HMAC of the normalized username/email using a dedicated server secret. Do not store raw passwords or raw login identifiers in the throttle table.
4. **Progressive delay:** apply short bounded delays/cooldowns to repeated failures, with decay/expiry. Avoid indefinite account lockouts and keep failure responses generic.
5. **Layered signals:** combine identity-based throttling with edge/IP-level throttling and monitoring. Do not use an account-only threshold as the sole control.
6. **Fail-safe behavior:** define how login behaves if the shared limiter is unavailable. The production policy must not silently fall back to an uncoordinated in-memory counter.

## Decisions required before implementation

- Confirm the exact production host and whether the primary SQLite file persists across restart, redeploy, and scale events.
- Confirm whether the app can run more than one replica/process against the same database.
- Identify the trusted reverse proxy / edge provider and its documented client-IP mechanism.
- Decide whether a managed shared store is available and who owns its credentials, access policies, backups, and monitoring.
- Approve bounded thresholds, cooldowns, retention, and support/recovery behavior.

## Verification plan after design approval

- Unit-test atomic increments, expiry, decay, concurrent attempts, and store errors.
- Integration-test multiple sessions and multiple app workers against the same shared store.
- Verify that raw identifiers, passwords, and proxy headers are not written to logs.
- Test legitimate users behind shared NATs and ensure one user cannot permanently lock another out.
- Confirm operational alerts for sustained failures and limiter outages.

## External guidance

OWASP recommends rate limiting authentication flows and warns that in-memory limits do not coordinate across multiple application instances. Streamlit documents OpenID Connect support through `st.login()`, `st.user`, and `st.logout()`; adopting an identity provider is a separate architecture decision, not a drop-in change to the current local-account database.

## Release boundary

This review is based on source inspection, not the live host, deployed SQLite file, proxy configuration, or production traffic. No rate limiter was deployed, no production database was changed, and no deployment or merge was performed.
