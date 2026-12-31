See [current Vercel and integration setup](INTEGRATIONS.md).

# Orbit
The Orbit a configurable AI social media management application, in the Cloud workspace.

Local development build of a multi-workspace social publishing application. Read PROJECT_STATUS.md before connecting services. No provider is needed for manual drafting or review.

## Run locally

Use Python 3.12 from the studio directory. Skip environment creation and installation if using the prepared workspace.

    python -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    export LOCAL=1
    python manage.py migrate
    python manage.py runserver 127.0.0.1:8000

Open http://127.0.0.1:8000/register/ and sign in after registration. Add a brand, save a post in Content studio, submit it, then approve in Approval center. Approved items appear in Content calendar. Connect an authorized member account to schedule in UTC. The owner can grant Editor, Reviewer or Viewer access by existing username. Owners can also review their own work.

Run bash verify.sh in the virtual environment with no live credentials. It checks selected Ruff rules, mypy including untyped function bodies with missing imports ignored, compilation, migration consistency, static collection and Django tests on a separate database. Tests use fixtures for external calls.

## Architecture and operations

Django templates and forms share a session-authenticated server. Membership scopes queries to a workspace. A session selects a brand within each workspace. Relational migrations live in core/migrations. SQLite is for single-process development. Use PostgreSQL via DATABASE_URL for row locks. Use PRODUCT to change the display name.

Run python manage.py worker once per minute under supervision only after authorizing the associated external activity. Each invocation processes due deliveries then up to 20 generation jobs. Use separate monitoring for old Queued, Polling, Running and Sending records. Reconcile uncertain deliveries with the provider before manual intervention. Never requeue an ambiguous send blindly. Pausing prevents new claims, leaving in-flight requests and overdue schedules intact.

## Optional services

Keep secrets in the process environment via a secret manager. No dotenv loader is installed.

* OpenAI uses OPENAI_API_KEY and optional TEXT_MODEL. Web search sends brand context and prior results to the provider. Image and video use gpt-image-1 and sora-2. Confirm current model availability and account permissions first. Generation can cost money. Each queued request counts toward the UTC monthly quota, including failures.
* LinkedIn requires LI_ID, LI_SECRET, LI_CALLBACK (full HTTPS URL ending in /oauth/linkedin/) and TOKEN_KEY (a Fernet key). Enable OpenID Connect and Share on LinkedIn, then confirm w_member_social and API access. Set LI_VERSION to a supported YYYYMM. LIVE_PUBLISH=yes permits public text delivery on resumed workspaces. Leave unset during evaluation. Disconnect removes the local token. Revoke separately on LinkedIn.
* Stripe requires STRIPE_KEY, PUBLIC_URL without a trailing slash, STRIPE_WEBHOOK_SECRET and PRICE_STARTER, PRICE_PRO, PRICE_AGENCY or PRICE_ENTERPRISE. Use test mode first. Link one existing customer per workspace through Django admin if migrating an existing Stripe account. Configure the portal and send customer.subscription.created, updated and deleted events to /stripe/. Assumes one subscription with one price. See INTEGRATIONS.md for checkout setup. Plan limits in core/billing.py are provisional. Agency children start on Free.
* Create an operator via python manage.py createsuperuser and use /admin/ for workspace administration.

## Before deployment

Leave LOCAL unset. Supply a long random SECRET_KEY, explicit comma-separated HOSTS and a restricted database account. Public signup defaults off. PUBLIC_SIGNUP=yes opens registration and can expose paid usage to abuse. Keep disabled until abuse controls are in place. Serve config.wsgi:application with a production server that correctly reports HTTPS. Terminate TLS securely, run migrations and collectstatic, serve only staticfiles publicly, and mount private on shared protected storage for the worker and web processes. Monitor /api/v1/health/. Run python manage.py check --deploy. Set HSTS_SUBDOMAINS and HSTS_PRELOAD to yes only after confirming full HTTPS coverage and preload eligibility.

Back up PostgreSQL and private media together, encrypt backups, and protect TOKEN_KEY separately. Restore into an isolated database and storage volume with workers disabled. Verify ownership, asset access and outstanding deliveries before enabling workers. Test restoration and establish retention and erasure procedures before accepting customer data.

## Vercel deployment

Use the Django preset, repository root and main branch. The build requires a strong stable SECRET_KEY (or DJANGO_SECRET_KEY) and a dedicated PostgreSQL DATABASE_URL (or POSTGRES_URL). Use TLS and a pooled runtime connection. Production builds run migrations before traffic moves. Back up first and keep schema changes backwards compatible. Previews need a separately migrated test database. Never attach production data to untrusted branch builds.

Set PUBLIC_SIGNUP=yes for open registration only after reviewing abuse controls. Leave paid generation credentials unset during public testing. Test /api/v1/health/, /register/, /login/ and / after deploy. Vercel serves collected static files. Configure HOSTS for extra custom domains. The protected daily cron and PostgreSQL media storage are described in INTEGRATIONS.md. Use a separate worker for frequent dispatch.
