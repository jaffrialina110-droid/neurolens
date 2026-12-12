# PostgreSQL NeuroSocial staging adapter

## Current status

`modules/postgres_neurosocial_page.py` is an isolated Streamlit adapter for
`PostgresNeuroSocialServices`. It is not imported by `app.py`, is not exposed
to users, and does not alter the existing SQLite-backed page.

## Adapter contract

The caller supplies:

- A live, approved PostgreSQL staging connection.
- A `PostgresNeuroSocialServices` instance built with that same connection.
- An `AuthenticatedLegacyContext` issued by the server-side
  `from_server_current_user(current_user)` bridge, after the existing login
  flow.
- A Streamlit-compatible UI object.

The service facade resolves the trusted legacy identity through the approved
PostgreSQL identity-link resolver before repository operations. The page does
not accept a user ID from a widget, URL, or browser value.

The adapter owns transaction completion for its mutations: successful actions
commit; exceptions roll back. The service facade itself does not commit or
close the caller's connection.

## UI coverage

- Account discovery and request preferences.
- Friend request send, receive, accept, decline, and cancel.
- Friend list, remove, block, unblock, mute, and unmute.
- Private member reporting.
- Friend mini-game challenges for the supported PostgreSQL game types:
  `memory_sequence` and `attention_search`.
- Per-user game answer submission and score display.

The memory sequence uses a manual reveal/hide interaction. It is not a timed
reaction or validated cognitive assessment. Mini-games are social play only.

## Required gates before application wiring

1. Choose and configure the hosted PostgreSQL staging provider.
2. Apply reviewed migrations to a disposable staging database.
3. Provision and verify identity links using the approved administrative
   workflow; do not trust Streamlit session IDs as PostgreSQL IDs.
4. Add an application-owned connection factory with explicit pooling,
   transaction, timeout, and secret-management policy.
5. Run two-account end-to-end tests for discovery, friend requests, privacy
   actions, reporting, and mini-games.
6. Verify isolation, account deletion/retention behavior, backup/restore, and
   failure recovery.
7. Review the integration with the existing app login/session lifecycle.

Until these gates pass, keep this module isolated. Do not import it into
`app.py`, change production configuration, or deploy it to the live app.
