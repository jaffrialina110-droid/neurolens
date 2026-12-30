# NeuroLens — Master Product Blueprint

**Product:** NEUROLENS  
**Creator:** Ayna Jaffri  
**Tagline:** Explore cognition, behavior & the brain

This is the canonical planning document for the 22 original NeuroLens modules and the advanced international stages added later. It is a product specification, not a claim that every feature is already implemented or clinically operational.

## Product principles

- Preserve all 22 original modules as the core product.
- Build in phases, with working, tested functionality rather than placeholder buttons.
- Clearly label educational simulations; games and self-reports do not measure brain activity, diagnose conditions, or establish clinical intelligence.
- Protect private user information through least-privilege access, consent, audit trails, and secure infrastructure.
- Clinical services require appropriately licensed professionals, credential verification, jurisdictional review, and safe referral pathways.
- Research participation is voluntary and separate from access to care.

## Core product — 22 original modules

1. **Dashboard & Navigation** — personalized entry point, module navigation, account-aware overview.
2. **NeuroWorld / Ayna Reboot** — branded onboarding, character introduction, language selection and guided entry.
3. **Brain Explorer / Brain Journey** — interactive brain anatomy, selectable regions, pathways, functions and connected-region explanations.
4. **Brain Picture Puzzle World** — image-based jigsaw puzzles with touch-friendly drag, drop, snapping, timer, moves, scoring and completion feedback.
5. **Cognitive Neuroscience Lab** — interactive educational lab with simulated equipment and structured experiments; simulations must be identified as simulations.
6. **Adaptive Cognitive Exercises** — progressive attention, memory, reasoning and decision tasks with transparent task-level feedback.
7. **Voice Studio & Universal Voice/Text** — voice and text experiences with language accessibility.
8. **Voice Mood Analysis / Behaviour Decoding** — optional, consent-based exploratory analysis; never present inferred emotion as certain or diagnostic.
9. **Ask Ayna AI** — neuroscience learning assistant with uncertainty, safety boundaries and no diagnosis claims.
10. **Personal Learning — AI Biography & Story** — user-directed learning narratives and personal knowledge journeys.
11. **Facial Expression Studio** — consent-based expression education and visual experiments; no claims of reliably reading hidden feelings.
12. **Personal Healing / Personal Journey** — private, user-controlled reflection and wellbeing journey, with appropriate support signposting.
13. **Private Ask Ayna** — private conversation space with clear privacy and retention controls.
14. **NeuroSocial** — community and social learning features with reporting, moderation and safety controls.
15. **Invites & Referrals** — invite links/codes and transparent referral rules.
16. **Streaks & Challenges** — optional engagement goals that do not shame or penalize missed days.
17. **NeuroGames** — educational games with clear rules, repeatable tasks and progress history.
18. **Research Library / Research Book** — curated learning resources, references, notes and exportable research material.
19. **My Progress** — user-visible history and trends with context and limitations.
20. **Hardware Hub** — information and integration layer for compatible devices; no simulated reading may be described as real hardware data.
21. **Appointments, Payments & Personal Ayna Consultation** — booking and payment-provider integration only after secure server-side verification, cancellation and refund workflows.
22. **Owner Control Center, Staff Workspace, Security/Settings & Meet the Creator** — role-separated administration, staff operations, security settings and creator information.

## Advanced Stage A — Global Addiction Detection, Awareness & Recovery Network

### Education and awareness
- Cover alcohol, cannabis, opioids, nicotine, stimulants, prescription medication misuse, polysubstance use and carefully scoped behavioral addictions.
- Explain reward learning, dopamine, craving, tolerance, withdrawal, habit learning, cognition and relapse in evidence-informed, non-stigmatizing language.
- Distinguish screening/education from diagnosis. Any screening instrument must be validated for its intended population and language and used with appropriate oversight.

### Patient/recovery experience
- Private account, voluntary self-reported history, goals, craving/mood journal, progress review and appointment management.
- Users choose what information to share and with which named professional.
- Recovery plans, therapy, follow-up and monitoring must be clinician-supervised where clinical care is involved.
- Provide clear emergency and local referral guidance; the platform is not an emergency service.
- Research participation must never be required to receive support or care.

### Global professional network
- Registration for addiction-medicine clinicians, psychiatrists, clinical psychologists, neuroscientists, psychotherapists, substance-use counselors and other eligible recovery professionals.
- Credential and identity verification workflow before a professional is displayed as verified or allowed to provide regulated services.
- Capture jurisdiction, registration body, specialty, languages, experience and verification status.
- Professional profiles, availability, service descriptions, consultation booking and transparent charges.
- Verify scope of practice and local licensing before cross-border clinical services are offered.

## Advanced Stage B — International Research Network

- Separate care records from research datasets and permissions.
- Explicit, purpose-specific informed consent; withdrawal and data-retention rules.
- Ethics committee / IRB approval where required, protocol registration where appropriate, and documented data-governance review.
- Researchers receive only the minimum approved data, de-identified or otherwise governed to an approved standard; no public access to identifiable patient reports.
- Access approval, role-based permissions, audit logs, secure exports, retention limits and breach-response procedures.
- International and country-level analyses only when sample size, data quality, privacy and local law permit.
- Publish methods, limitations, missingness and uncertainty; do not imply causal effects from observational data.
- Care is never conditional on research consent.

## Advanced Stage C — AI vs Human Intelligence & Creativity Arena

### Open participation
- Human registration open internationally, subject to age-appropriate terms, privacy controls and anti-abuse measures.
- AI agent/model registry for developers and providers to submit model identity, provider, version, release date, modality, configuration, tool access, declared limits and evaluation consent.
- Distinguish provider-verified model identity from an unverified self-declared submission. Do not imply that every model provider has endorsed or registered its model.

### Live challenge formats
- Creative divergent-thinking tasks (multiple original uses or concepts).
- Constrained creative production (novel idea under common rules).
- Pattern discovery and reasoning.
- Memory and attention tasks.
- Explanation and problem-solving tasks.
- Collaborative human–AI tasks, scored separately from solo tasks.

### Fair evaluation
- Same prompt, task rules, time budget, available information and permitted tools within each comparison.
- Randomized task variants, repeat trials, disclosed model settings and documented human participant conditions.
- Blind human judging where feasible, plus explicit rubric-based scoring for originality, usefulness, coherence, diversity and constraint-following.
- Publish task-level scores, uncertainty, sample sizes and model/version details.
- Separate creativity, reasoning, memory and speed results; do not collapse them into a universal intelligence ranking.
- Prevent memorized benchmark answers and disclose AI assistance in human entries.
- Leaderboards are descriptive, not a scientific measure of a person's overall intelligence or worth.

## Delivery sequence and release gates

1. **Inventory and stabilize the 22 core modules:** map current code to each module, identify working features versus partial/demo/roadmap items, and add regression tests.
2. **Complete core interactive experiences:** prioritize real touch-based jigsaw behavior, interactive brain journey, and lab experiments with transparent simulation labels.
3. **Build platform foundations:** production authentication, role/permission model, durable database, secure file storage, audit events, privacy controls and operational monitoring.
4. **Professional and recovery pilot:** credential review, consent-based patient workflows, booking and supervised support; do not launch clinical functions before governance and security review.
5. **Research governance pilot:** ethics/consent/data-access workflows before any research dataset is exposed.
6. **AI vs Human Arena pilot:** versioned agent registry, human registration, benchmark tasks, anti-cheating controls and transparent scoring.
7. **International expansion:** localization, jurisdiction checks, accessibility, security testing and independent review.

## Current implementation status

The existing application is a Streamlit project. Streamlit can host learning pages and prototypes, but a production-grade international clinical network, secure patient record sharing, live multiplayer evaluation and advanced touch-first interactions may require a dedicated frontend, backend APIs, managed authentication, durable database/storage, queueing and monitoring. Local SQLite files on an ephemeral app host are not a production patient-record system.

Each module must be tracked separately as **Not started**, **Prototype**, **Implemented**, **Tested**, or **Production-ready**. Never label a feature verified, deployed, clinically approved, or production-ready without evidence.
