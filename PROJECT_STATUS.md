# Orbit status

Current deployment supersedes previous phase notes. See INTEGRATIONS.md for operator steps.

| Area | Status | Evidence and limitations |
|---|---|---|
| Brand workspace and authentication | Implemented and tested | Live registration, login, brand creation, private media and sign-out. Local tenant and role tests |
| Discovery | Partially implemented | Live Google News search returned 80 stories, 12 ranked. No platform trend volumes or verified virality |
| Daily preparation | Implemented and tested | Protected cron tested locally for same-day repeat. Actual Vercel timer has not been observed |
| Manual media | Implemented and tested | Live 720 by 1280 H.264 silent text reel, 12 seconds. JPEG cards and editable scripts. Latin text only |
| AI writing, scripts, images and footage | Partially implemented | Groq and OpenAI adapters. Mock responses only, model access and live generation unverified |
| Approvals | Implemented and tested | Production test fixture verified review, approval and invalidation on edit. No social send |
| Account connections and delivery | Implemented but awaiting credentials | Seven OAuth paths, format restrictions in INTEGRATIONS.md. State rejection and mocked delivery tested. Provider approvals unverified. No live provider publishing tests |
| Billing | Implemented but awaiting credentials | Stripe Checkout, portal, signed webhook tests. Price IDs and merchant configuration missing |
| Analytics and agency tools | Partially implemented | Status counts, workspaces, roles, plans and audit history. No social insight ingestion, custom branding or engagement feedback |
| Operations | Partially implemented | Vercel deployed via CLI. Git auto-deploy link unresolved. 22 SQLite and PostgreSQL tests passed, type checks and selected lint passed |
| Remaining original scope | Not implemented | Full provider catalog, advanced editing and voiceover, calendar grid, notifications, autonomous campaign optimization, full reports, privacy self-service and comprehensive production audit |

No production social account, payment or paid generation was exercised. Live QA created isolated test workspaces, sample drafts and media. No production customer records were used.

Personal branding update — 25 local tests passed including onboarding, persistent profile selection, isolated business accounts and drafts, and first-person writing instructions. Existing business records keep their original IDs.

Social onboarding — platform cards, saved profile URLs, owner-bound links, account preview and optional context. OAuth confirmation tested with fixtures. Real authorizations still require developer app credentials.

Connect form CSRF fix — reproduced a null Origin in Chromium. Same-origin policy keeps external referrers private while supporting same-site form verification. All 29 tests passed, including rejection of missing tokens and invalid origins on seven platforms.

Facebook numeric profile links and manual handoff — 31 tests passed. Personal links are bookmarks only. Owners can copy approved captions, download attachments and open saved profiles from the calendar. No manual action counts as verified publication.

Guided setup — seven user and administrator guides, configuration recheck, manual trial draft, first-connection draft and optional daily format. 34 local tests passed including mocked OAuth to review. Live sign-in remains dependent on provider configuration.
