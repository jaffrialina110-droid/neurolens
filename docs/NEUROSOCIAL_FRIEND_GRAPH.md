# NeuroSocial Friend Graph — Staging Foundation

**Status:** Isolated backend foundation only. Not enabled in the app, not deployed, and not approved for production use.

## Compatibility decision

The active NeuroLens account table in `app.py` uses text user IDs and its existing authenticated account flow. The separate Phase 1 `modules/storage.py` schema uses integer user IDs and a different account model. The friend graph therefore targets the legacy `users(id)` text key and requires an `AuthenticatedLegacyContext` created through the server-side legacy `current_user()` adapter.

Do not pass a user ID or account dictionary supplied by a browser, form, URL, or other client-controlled input. Do not use the standalone Phase 1 integer account IDs for this module.

## Isolated implementation

`modules/legacy_friend_store.py` provides:

- Incoming and outgoing friend-request lists scoped to the authenticated account.
- Sending, accepting, declining, and cancelling requests with requester/recipient authorization.
- Mutual friendship records created only after recipient acceptance.
- User-controlled friend-request preference (allow/disable incoming requests).
- Opt-in profile discovery: accounts are hidden by default until the user enables discoverability. Search returns only active, opted-in accounts that accept requests, and excludes blocked accounts, current friends, and accounts with a pending request.
- Block and unblock operations, plus a list of accounts the user has blocked. Blocking removes an existing friendship and cancels pending requests in both directions.
- Friendship removal.
- Daily limits of 20 outgoing friend requests and 5 user reports per account.
- Private report submission with fixed categories and a 500-character detail limit; reports are not exposed to the reported account.
- SQLite foreign keys, unique pending-request constraints, self-request rejection, and write transactions using `BEGIN IMMEDIATE`.

The module receives a database connection from its caller and does not create a second account system. Its schema initializer must only be run against a verified database containing the existing legacy `users(id)` table.

## Current boundary

This module is deliberately not imported or called by `app.py`. NeuroSocial remains absent from the visible navigation and has no implemented page handler. The internal legacy page-name mapping is not an authorization grant; the sidebar resets page values that are not in the visible navigation.

The module currently does not provide:

- A deployed or active NeuroSocial page. The isolated UI adapter exists, but it is not connected to app navigation or a staging database.
- Notifications, friend-request expiry, report-review workflows, or moderation UI. Reports can be stored but cannot yet be reviewed through a staff workflow.
- User-facing integration, live notifications, or end-to-end two-account testing.
- A separate deployed staging database, migration, or production persistence guarantee.

## Friend mini-game foundation

`modules/friend_minigames.py` is a separate, isolated service that depends on the legacy text account IDs and the confirmed friendship table:

- `memory_sequence`: a server-generated six-digit sequence; the server calculates position-match score from the submitted answer.
- `attention_search`: a four-symbol selection challenge; the server validates the selected position and calculates the score.
- Only current friends can create, view, accept, or submit in a game session.
- Only the invited opponent can accept or decline; both participants can submit one answer each.
- Scores and completion state are stored server-side. Removing a friendship revokes access to its existing game sessions.

These are casual mini-games only. They are not validated cognitive tests, reaction-time measurements, clinical tools, or measures of brain activity. The service is not wired into the app entry point or navigation. A separate `modules/neurosocial_page.py` Streamlit adapter now sketches the friend-search, request, privacy, block/report, and mini-game controls. It accepts a server-provided connection and authenticated context, but remains unwired and has not had a deployed end-to-end UI test.

## Required before activation

1. Configure a genuinely separate staging app and database with synthetic accounts only.
2. Verify backup and restore, durable storage, and rollback.
3. Connect only through the trusted legacy authentication adapter and the verified legacy database connection.
4. Add user discovery with privacy-preserving search and abuse/rate limits.
5. Add request/friend/block controls to the UI and test two-account isolation end to end.
6. Complete the mini-game UI and review game-data visibility, challenge lifecycle, abuse limits, and server-side scoring. Keep all mini-game access separate from private journal and AI conversation data.
7. Review notifications, reporting, blocking, moderation, retention, and deletion behavior.
8. Keep the feature disabled until all checks pass and explicit release approval is given.

**Release decision: HOLD.** Passing isolated unit tests proves the tested storage operations only. It does not prove a live integration, deployed staging behavior, or production readiness.
