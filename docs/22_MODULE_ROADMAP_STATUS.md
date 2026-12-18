# NeuroLens 22-Module Roadmap Status

**Audit date:** 2026-12-18  
**Branch reviewed:** `recovery-platform-development`  
**Method:** static GitHub source/tree inspection. No Streamlit runtime, device, provider, security, or end-to-end tests were executed.

## How to read this audit

- **Connected / existing:** source implementation and a page/route were found. This does not mean runtime-tested or production-ready.
- **Partial:** some related functionality exists, but key roadmap requirements remain missing or are only prototypes.
- **Unavailable / placeholder:** route may exist, but the real feature/backend is not implemented.
- **Needs deeper audit:** related code exists, but the roadmap scope is broader than the source evidence reviewed.

## 22-module comparison

| # | Roadmap module | Current source evidence | Status | Main remaining work |
|---:|---|---|---|---|
| 1 | Dashboard & Navigation | `app.py` navigation and final route registry; 35 sidebar labels inspected and route candidates resolve to page functions | Connected, static only | Launch app; verify every page, permissions, mobile navigation and error handling |
| 2 | NeuroWorld / Ayna Reboot | Welcome/branding and onboarding code exist in `app.py` | Partial | Verify complete reboot media, language flow, accessibility and mobile playback |
| 3 | Brain Explorer / Brain Journey | `modules/modules/brain_explorer.py`, `modules/brain_journey.py`, app wrappers | Connected, static only | Runtime and scientific-content review; verify assets and interactions |
| 4 | Brain Picture Puzzle World | Root `puzzle.py`, `brain.png`, connected `page_brain_puzzle()` | Connected, static only | Test 3×3/4×4/5×5, touch drag, completion and image fallback |
| 5 | Cognitive Neuroscience Lab | `modules/lab.py`, `modules/experiments.py`, app lab page | Partial / needs deeper audit | Review experiment validity, result storage, consent and non-diagnostic language |
| 6 | Adaptive Cognitive Exercises | `modules/exercises.py`, connected `page_brain_exercises()`; adaptive levels and task history in session state | Connected, static only | Runtime/state tests; persist only with clear consent; validate accessibility and adaptive rules |
| 7 | Voice Studio & Universal Voice/Text | Voice input/output exists in behaviour-related code; no complete universal voice studio was confirmed | Partial / needs deeper audit | Map supported languages, speech-to-text/text-to-speech providers, consent, retention and accessibility |
| 8 | Voice Mood Analysis / Behaviour Decoding | `modules/behaviour.py`, connected AI Mood & Behaviour page; optional audio analysis and text reflection | Partial | Provider configuration/runtime tests; avoid diagnostic claims; improve multilingual/context handling and retention controls |
| 9 | Ask Ayna AI | Existing deeply nested `ayna_ai.py` and app route | Partial | Provider/runtime tests, rate limits, safety, retention and privacy review |
| 10 | Personal Learning — AI Biography & Story | Personal eBook/story-related functionality exists, but a complete AI biography workflow was not confirmed | Partial / needs deeper audit | Verify authoring flow, ownership, export/delete, AI disclosure and content controls |
| 11 | Facial Expression Studio | Photo Studio exists, but a validated facial-expression analysis module was not found | Unavailable for expression analysis | Do not infer emotion/personality from face images; define safe scope, consent and privacy before any feature |
| 12 | Personal Healing / Personal Journey | Personal Healing module and Recovery Space exist; Recovery Space includes opt-in self-report check-ins, goals and fictional story reflections | Partial | Clinical/safety review, persistence and deletion tests, escalation design; no treatment/effectiveness claims |
| 13 | Private Ask Ayna | Authenticated unavailable-state route only; general Ask Ayna session chat is not an encrypted private chat | Placeholder | Dedicated encrypted storage, key management, authorization, export/delete, retention and security tests |
| 14 | NeuroSocial | Explicit unavailable-state page; no community backend found | Placeholder | Profiles, posts, consent-based messaging, block/report, moderation, retention and privacy |
| 15 | Invites & Referrals | No dedicated referral workflow/backend confirmed in reviewed tree | Not confirmed / likely missing | Referral codes, abuse prevention, consent, attribution and privacy design |
| 16 | Streaks & Challenges | Cognitive challenges exist; persistent streak/reward system was not confirmed | Partial | User-scoped persistence, timezone rules, anti-abuse, opt-out and accessible reminders |
| 17 | NeuroGames | Brain Puzzle and cognitive challenge tasks exist | Partial | Game catalogue, progression, usability and clear distinction from validated cognitive testing |
| 18 | Research Library / Research Book | Research Library and `modules/research.py` Research Book are separate existing pages | Connected, static only | Test search/API availability, citation quality, persistence and content accuracy |
| 19 | My Progress | Progress page and exercise/session summaries exist; some history is session-only | Partial | Define durable user-owned records, export/delete, correct aggregation and privacy permissions |
| 20 | Hardware Hub | Hardware-related feature flag/description exists, but no EEG, eye-tracking or biosignal device integration was found | Placeholder | Device support, calibration, signal quality, consent, secure processing and hardware testing |
| 21 | Appointments, Payments & Personal Ayna Consultation | Secure appointment requests, professional portal, consent metadata, fee/invoice and payment-ledger prototypes exist | Partial prototype | Real gateway/webhook, payouts/refunds, calendar confirmation, credential verification, privacy and end-to-end tests |
| 22 | Owner Control Center, Staff Workspace, Security/Settings & Meet the Creator | Owner and staff pages exist; basic authenticated language Settings route added; security helpers and creator branding exist | Partial / needs security audit | Verify server-side role enforcement, staff permission coverage, audit trails, settings breadth and creator page; do not treat UI gating as sufficient security |

## Cross-cutting findings

1. The 22-module roadmap is a product taxonomy, not the same thing as the current sidebar. The sidebar has 35 page labels; multiple pages contribute to one roadmap module.
2. Static route resolution does not establish feature completeness. In the inspected route registry, the 35 sidebar labels now have candidate page functions, but several functions intentionally show unavailable/placeholder states.
3. Some modules are nested many levels deep under repeated `modules/` directories. This complicates ownership, imports, tests and maintenance; reorganize only after import/deployment tests.
4. Multiple features store results only in Streamlit session state. These results may disappear when the session ends and are not equivalent to durable progress records.
5. Recovery, health-related, private journal, AI and payment data require separate access-control and retention reviews before production.
6. No runtime or automated tests were executed as part of this audit. The payment ledger, appointment, consent and recovery test files exist, but their presence does not mean they pass.

## Recommended next work order

1. Run safe static checks and execute the existing test suite in a controlled environment; fix failures without deploying.
2. Audit authorization and privacy boundaries across recovery records, private journal, staff, owner, AI and payment flows.
3. Finish and test the core user experience: NeuroWorld, Lab, exercises, Research Book, progress and settings.
4. Treat social, facial expression analysis and hardware as separate advanced projects; do not enable placeholders.
5. Integrate a payment provider only after sandbox adapter, verified webhook, idempotency, refund and payout tests are in place.
6. Recalculate completion only after module-level acceptance criteria and tests are documented.

**Overall completion percentage is intentionally not assigned by this document.** A reliable percentage requires agreed acceptance criteria and executed tests, not just the number of route functions or commits.
