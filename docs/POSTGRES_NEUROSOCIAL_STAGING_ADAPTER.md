# PostgreSQL NeuroSocial staging adapter

## Current status

`modules/postgres_neurosocial_page.py` is connected to the staging-branch
application navigation through `modules/postgres_neurosocial_runtime.py`.
The route is present but **disabled by default**. It displays a safe disabled
notice unless `NEUROLENS_ENABLE_POSTGRES_NEUROSOCIAL=1` is explicitly set.

When enabled, the runtime requires an authenticated server-side context and
an explicitly configured staging PostgreSQL connection. It does not fall back
to SQLite or production credentials. The route is not enabled in production,
and no hosted staging database or public staging deployment is currently
configured.

## Adapter contract

The caller supplies:

- A live, isolated PostgreSQL staging connection.
- A `PostgresNeuroSocialServices` instance built with that same connection.
- An `AuthenticatedLegacyContext` issued by the server-side
  `from_server_current_user(current_user)` bridge, after the existing login
  flow.
- A Streamlit-compatible UI object.

The service facade resolves the trusted legacy identity through the approved
PostgreSQL identity-link resolver before repository operations. The page does
not accept a user ID from a widget, URL, or browser value.

The page owns transaction completion for its mutations: successful actions
commit; exceptions roll back. The service facade itself does not commit or
close the caller's connection.

## UI coverage

- Account discovery and request preferences.
- Friend request send, receive, accept, decline, and cancel.
- Friend list, remove, block, unblock, mute, and unmute.
- Private member reporting.
- Friend mini-game challenges for `memory_sequence` and `attention_search`.
- Per-user game answer submission and score display.

The memory sequence uses a manual reveal/hide interaction. It is not a timed
reaction or validated cognitive assessment. Mini-games are social play only.

## Verified automated coverage

The staging branch includes PostgreSQL migrations 001–009, repository and
service tests, runtime gate tests, and disposable-PostgreSQL integration tests.
CI run #1434 completed successfully for commit
`2f47328123b049bc39165169b6fa3a4c49fdf07f`: 1,004 tests passed, dependency
vulnerability audit reported no known vulnerabilities, and compilation
checks passed.

These results verify the tested code and disposable test database only. They
do not prove a hosted deployment, hosted database, real-user identity links,
restart durability, or backup/restore.

## Remaining hosted acceptance gates

1. Owner selects and approves a hosted PostgreSQL provider and a separate
   staging hosting target.
2. Provision a staging-only database, credentials, and least-privilege
   runtime/migration roles. Keep all production data and secrets separate.
3. Apply reviewed migrations 001–009 to that isolated database.
4. Provision and verify synthetic account identity links using the approved
   administrative workflow; never treat Streamlit session IDs as PostgreSQL
   IDs.
5. Run two-account hosted acceptance tests for discovery, friend requests,
   privacy actions, reporting, and mini-games.
6. Verify account deletion/retention behavior, restart/redeploy persistence,
   backup/restore, and failure recovery.
7. Review the integration with the existing app login/session lifecycle.

Until these gates pass, keep the route disabled. Do not enable the feature flag,
copy production data, alter production configuration, or deploy this feature
to the live app. Provider choice and hosted setup require explicit owner
approval.
