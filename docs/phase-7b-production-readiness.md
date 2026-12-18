# Phase 7B: production configuration and PostgreSQL preparation

This phase prepares configuration and release artifacts. It does **not** deploy, provision resources, rotate keys, prove PostgreSQL/Redis connectivity, or certify readiness for unrestricted users. Phase 7A changes are preserved. Private `.env` values were not inspected or changed; validation uses synthetic environment values and mocked Groq.

## Architecture and configuration profiles

```text
Chrome extension -> HTTPS / JWT -> Render / Gunicorn / Django
                                      |-> Render PostgreSQL: durable user/history/usage data
                                      |-> Render Key Value: shared throttle cache
                                      |-> Groq: backend-only provider credential
```

- `config.settings` remains the local profile: SQLite, no proxy trust, no forced HTTPS, existing development extension origin. Local `.env` loading can be disabled with `DJANGO_LOAD_DOTENV=false`.
- `config.production` never loads `.env`, even if dotenv loading is requested. It requires environment-supplied secrets, DEBUG=false, exact hosts, PostgreSQL, a shared Redis URL, and explicit trusted-ingress configuration. Invalid settings fail with fixed messages that do not echo secret values.
- `config/database.py` supports a Render `DATABASE_URL` without another URL-parser dependency. URL configuration takes precedence over separate DB variables. Production accepts TLS modes `require`, `verify-ca` or `verify-full`; `require` encrypts transport but does not establish the same hostname-verification guarantee as `verify-full`.
- Existing models/migrations and user data are preserved. No new schema migration is required for this phase.

## Environment variables

Configure production variables privately in Render, not in the tracked example file. Synthetic values in configuration tests are fixtures, not usable deployment secrets.

| Variable | Production configuration |
| --- | --- |
| `DJANGO_SETTINGS_MODULE` | `config.production` |
| `DJANGO_LOAD_DOTENV` | `false`; production ignores local dotenv files regardless |
| `DJANGO_DEBUG` | `false`; true is rejected |
| `DJANGO_SECRET_KEY` | Independent random secret of at least 50 characters, not a Django insecure default |
| `JWT_SIGNING_KEY` | Independent random secret of at least 32 characters; must differ from Django key |
| `GROQ_API_KEY` | New owner-managed credential supplied only through hosting secrets |
| `GROQ_MODEL` | Blueprint selects `openai/gpt-oss-20b`; account availability still needs a live check |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated exact hostnames; if absent, use Render's supplied `RENDER_EXTERNAL_HOSTNAME` |
| `DATABASE_URL` | Render PostgreSQL internal connection URL; never print it or pass it in a public issue |
| `DB_ENGINE`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | Alternative separate database configuration; set `DB_ENGINE=postgresql` if not using a URL |
| `DB_SSLMODE` | `require` by default; production rejects disabled TLS |
| `DB_SSLROOTCERT` | Optional certificate path for URL-based `verify-ca`/`verify-full` configuration |
| `REDIS_URL` | Internal Render Key Value URL (`redis://` on the private network); use `rediss://` for a TLS endpoint outside that network |
| `DJANGO_TRUST_RENDER_PROXY` | Explicitly `true` only when running behind trusted Render ingress |
| `DJANGO_TRUSTED_PROXY_COUNT` | Blueprint candidate `1`; verify the actual forwarded-IP chain before beta release |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Empty by default; if required for future cookie-based forms, exact HTTPS origins only |
| `DJANGO_HTTPS_VERIFIED` | Initially `false`; operator verification flag, not an automatic TLS test |
| `DJANGO_HSTS_SECONDS` | Initially `0`; after verifying HTTPS, start with `3600` and evaluate before increasing |
| `AI_REQUEST_RATE` | Existing per-account rate, default `10/minute` |
| `AI_GLOBAL_REQUEST_RATE` | Shared best-effort rate across authenticated AI endpoints; production default `60/minute`, disabled locally unless configured |
| `AI_DAILY_REQUEST_LIMIT` | Existing persisted per-account daily attempt quota, default `50` |
| `AUTH_REGISTER_RATE`, `AUTH_LOGIN_RATE`, `AUTH_REFRESH_RATE`, `AUTH_LOGOUT_RATE` | Existing IP-based auth scopes, now shared through Redis in production |
| `WEB_CONCURRENCY` | Gunicorn workers, default `2`; tune after resource/load measurements |
| `PORT` | Supplied by Render; Gunicorn binds `0.0.0.0` on that port |

JWT lifetimes, history budgets, mentor timeout, completion limits and request leases retain their existing environment settings. Do not reuse development signing keys in production.

## HTTPS, proxy trust, CORS and CSRF

Production forces HTTPS redirects and secure session/CSRF cookies. It trusts `X-Forwarded-Proto` only after explicit trusted-ingress configuration; `X-Forwarded-Host` is not trusted. Exact ALLOWED_HOSTS values still apply. If custom domains are introduced, include the actual API/health-check hostnames explicitly.

Render terminates public TLS before forwarding HTTP to the application. Do not expose this proxy-trusting server directly to arbitrary clients. The declared forwarded-proxy count is a deployment assumption: verify client-IP handling with controlled spoofed-header tests before relying on per-IP abuse limits. Never choose a leftmost forwarded value merely because it looks like the original client. Do not publish a headers/credentials echo endpoint for this purpose.

No wildcard CORS middleware is introduced. The trusted Chrome worker makes bearer-authenticated requests with host permissions and omits cookies. Its current architecture does not require a permissive CORS policy or a Chrome origin in CSRF_TRUSTED_ORIGINS.

Only `/api/health/` and `/api/ready/` are exempt from HTTP-to-HTTPS redirection to support internal probes. They expose fixed status data, not secrets or user records. Other API paths redirect.

Deployment checks have intentional stages:

- Local HTTP development retains the five existing production warnings.
- The production preparation profile with HSTS=0 has W004 until real HTTPS behavior is verified.
- With verified HTTPS and HSTS=3600, W005 and W021 remain: includeSubDomains and preload are deliberately false. They should **not** be enabled solely to silence a check, especially on a shared provider domain. No warning is suppressed in code.

## PostgreSQL preparation and data preservation

`psycopg[binary]==3.3.10` is installed and the Django PostgreSQL backend can load. PostgreSQL connection settings use bounded connection timeouts, persistent connections with health checks, and TLS. Separate-variable configuration retains SQLite as the local default.

**Verification boundary:** there was no local PostgreSQL server/Docker executable or supplied test instance available. Configuration parsing, driver loading and migration consistency are testable; actual PostgreSQL authentication, TLS, migrations, indexes and concurrent locking are **not yet verified**. Do not replace this statement with “PostgreSQL tested” until the following passes against a real disposable instance:

```text
python manage.py migrate --noinput
python manage.py check --database default
python manage.py test
```

Use a dedicated test database/role with test-database creation permission for the suite. Never run tests against production records or force tests to reuse the production database name. Test ordering, uniqueness, concurrent message writes, quotas, idempotent retries and deletion against PostgreSQL, not only SQLite.

No existing SQLite data was exported, replaced or migrated by this phase. For an optional future transfer:

1. Stop writers and make an SQLite backup using SQLite's backup API, or stop all database users before copying the file. Keep it outside Git in ignored `.local-backups/` or private encrypted storage. A simple copy while WAL writes are active is not a sufficient backup procedure.
2. Provision an empty PostgreSQL target and apply migrations first. SQLite does not become PostgreSQL merely by changing DB_ENGINE.
3. Rehearse export/import into a disposable target. Django `dumpdata --natural-foreign --natural-primary --exclude contenttypes --exclude auth.permission --output <private-file>` and `loaddata` are tools, not an automatic migration guarantee. Prefer scoped business-data exports and explicitly review users, counters, permissions and foreign keys. Do not migrate active JWT outstanding-token/blacklist state casually; a new production signing key and fresh login should invalidate development sessions.
4. Compare record counts, constraints, ownership, chronological sequences and usage totals. Test PostgreSQL sequences if preserving IDs. Keep the original SQLite backup until a restore rehearsal and acceptance checks pass.
5. Only then switch application traffic. Do not merge unreviewed fixtures into a live populated database or run destructive restore flags against it.

## Render preparation

`render.yaml` declares a web service, PostgreSQL and shared Key Value in Singapore. These are **billable plan declarations**, not created resources. Review current names/pricing, sizing and region before any authorized application. Auto-deploy is explicitly off. Do not apply the Blueprint during this preparation phase.

Prepared commands (Render runs them from `backend/`):

```text
Build:
python -m pip install -r requirements-tooling.txt && python -m pip install -r requirements-production.txt && python manage.py check --deploy --fail-level ERROR

Pre-deploy:
python manage.py migrate --noinput

Start:
gunicorn config.wsgi:application --config gunicorn.conf.py

Health path:
/api/ready/
```

Gunicorn is pinned to 27.0.1 for Linux; Windows uses Django runserver locally. The Blueprint pins supported Python 3.12.16. Local regression execution uses the existing Python 3.10 environment; that old local interpreter must not be treated as a secure production runtime. Linux startup and the exact Render Python build still require staging verification.

When deployment is separately authorized:

1. Connect the intended GitHub repository to Render and review the Blueprint plan preview before creating anything.
2. Supply independent production Django/JWT secrets and the owner-managed provider key through Render's private inputs. PostgreSQL/Redis URLs use service references rather than committed credentials. Never copy local `.env` into the repository or deployment artifact.
3. Review exact hostnames, proxy trust and abuse limits. Keep PostgreSQL and cache private (`ipAllowList: []`) and in the same region; enable internal cache authentication where supported. Do not expose an unauthenticated Redis endpoint to the internet.
4. Build/install dependencies, apply migrations in the pre-deploy step, and start Gunicorn. Do not run migrations independently in every worker or use runserver publicly.
5. Verify dependency readiness, registration, login/refresh/logout, ownership and mentor requests on the actual HTTPS service. Confirm spoofed forwarding headers cannot select arbitrary throttle identities.
6. Verify HTTPS/redirect behavior before setting `DJANGO_HTTPS_VERIFIED=true` and a short positive HSTS duration. Repeat production checks and document the intentional scope/preload warnings.
7. Only then build/test an extension release for that exact origin. Start with a controlled beta; broad public release remains blocked on the items below.

The current backend serves JSON APIs only: no admin/dashboard or browser-rendered DRF interface is enabled, so no production static-serving dependency is added. STATIC_ROOT is reserved. If a future dashboard/admin introduces assets, add collectstatic and a reviewed static-serving strategy before releasing it.

## Shared caching and usage protection

Django's built-in RedisCache and the `redis==8.1.0` client share existing auth and API throttles across workers. A global AI rate guard also spans accounts. Redis errors fail closed with a sanitized HTTP 503 `limiter_unavailable`, not an unlimited fallback. The extension recognizes this error and retains the exact logical request UUID for retry without displaying cache diagnostics.

Persisted daily per-user quota reservations, conversation leases, ownership checks and atomic user/assistant message pairs remain unchanged. Provider calls still run outside DB transactions.

Limitations are important:

- DRF cache-based throttles use read/modify/write operations and are best-effort under concurrent bursts. Shared Redis fixes independent worker counters; it does not make them an atomic billing control.
- Cache loss/restore can reset rate counters. Existing daily quotas remain in PostgreSQL. The Blueprint chooses noeviction and journal/snapshot persistence to reduce avoidable counter loss; actual managed-cache behavior must be verified.
- One logical AI request can produce two provider calls after a definitive JSON-generation rejection. API request rate is not provider token spending.
- Per-account quotas plus a shared global rate do not create a persisted global daily spending cap. Configure provider-account budgets/limits and alerts before beta; if the provider cannot enforce an adequate hard cap, implement a durable global reservation/budget guard before public access.
- Registration still needs further abuse controls appropriate to release scale. Per-IP limits do not solve account farming, shared-IP fairness or password recovery.

## Extension production artifact

The existing `chrome-extension/` remains configured for localhost. From the repository root in PowerShell, after the real API hostname is known:

```powershell
node .\scripts\build-extension.cjs https://your-api-host.onrender.com
```

This creates ignored `dist/chrome-extension/`, setting config.js, exact host permissions and CSP together. The script rejects unsafe origins, excludes hidden/private files, and refuses to overwrite source or an existing output directory. For another build, choose a new output path:

```powershell
node .\scripts\build-extension.cjs https://your-api-host.onrender.com .\dist\chrome-extension-beta2
```

Load the generated directory in a clean Chrome profile and test the HTTPS backend. No credentials belong in this artifact. It is not packaged/published to the Chrome Web Store automatically. Changing backend origin creates a separate auth/history context; users should register/login against the hosted service.

The existing 28-second extension deadline is preserved. Two 25-second provider attempts can exceed it, and the SDK timeout is not an overall wall-clock deadline. Gunicorn's 90-second worker timeout is a process guard, not a solution to MV3 fetch lifetime limits. Production-like timeout/retry/recovery tests and an aligned request lifecycle remain Phase 7C release blockers.

## Logging, monitoring and backups

Production JSON logs include UTC timestamp, level, status when available and exception type. The formatter deliberately omits arbitrary messages, request URLs/queries, bodies, headers, traceback text and provider content. Gunicorn access logging is disabled; HTTP/provider/SQL loggers use the same privacy-first formatter. This trades detail for confidentiality. Add only reviewed, sanitized diagnostic fields if needed; never turn on raw SDK HTTP debugging to diagnose a production incident.

`/api/health/` remains a public DB-free liveness probe. `/api/ready/` runs SELECT 1 and a cache read, returning only ok/unavailable. Configure Render alerts for readiness failures, restarts, repeated 5xx responses, latency and resource use. Monitor provider cost/quota exhaustion in the provider account as well; request counters alone are insufficient.

Verify PostgreSQL backup retention and point-in-time recovery availability for the selected Render plan. Backups must be private/encrypted, and restores must be rehearsed into an isolated target. With PostgreSQL client tools and private libpq connection settings (`PGHOST`, `PGPORT`, `PGUSER`, `PGDATABASE`, TLS and password/.pgpass configured privately), commands can avoid credential-bearing URLs in process arguments:

```text
pg_dump --format=custom --no-owner --no-acl --file=<private-backup-path>
pg_restore --exit-on-error --single-transaction --no-owner --no-acl --dbname=student_buddy_restore <private-backup-path>
```

These are templates: choose a private backup path and an empty disposable restore target first. Do not use --clean against the live service. Store exports outside Git, audit access, and test recovery after schema changes. No backup or migration of private user data was executed by this phase.

## Local compatibility and verification

From `backend/`, normal local startup remains:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate --check
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py test
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

From the repository root, run all extension/build tests:

```powershell
node --test tests/extension.test.cjs tests/extension-integration.test.cjs tests/production-build.test.cjs
```

Production regression tests create subprocesses with synthetic configuration, disable dotenv, check invalid-setting rejection, trusted proxy/HTTPS behavior, HSTS stages, safe logging, cache outages, shared rate limits, URL parsing and readiness responses. They do not connect to real PostgreSQL or Redis. Original auth/AI/conversation tests and the mocked-provider worker HTTP contract remain part of the suite.

## Executed verification results

| Check | Result |
| --- | --- |
| Full Django/DRF suite | 101 passed, including existing auth/history/AI tests and new production tests; provider calls mocked |
| Extension and production-build suites | 48 passed |
| JavaScript syntax | 13 files passed |
| Backend Python AST syntax | Passed |
| Django local system check | No issues |
| Migration drift and applied migration checks | No changes detected; applied migrations consistent |
| Dependency consistency | No broken requirements |
| OSV dependency lookup | No matches for 29 installed packages plus the separately queried Linux Gunicorn pin (30 results) |
| Production checks, synthetic pre-HTTPS profile | No errors; W004 intentionally remains |
| Production checks, synthetic verified-HTTPS profile | No errors; W005 and W021 intentionally remain |
| Local development deployment check | Existing W004/W008/W012/W016/W018, expected for local HTTP/debug settings |
| Render Blueprint | YAML parsed locally; two services and one database, auto-deploy off; not submitted to Render |
| SQLite preservation | File SHA-256 identical before and after implementation/tests; no schema/data writes to the existing local database |

These checks ran in the existing Windows Python 3.10.10 environment with dotenv disabled and synthetic secrets. The Linux Gunicorn package was not installed/executed on Windows. The selected Render Python version, Linux dependency resolution/runtime, actual proxy chain and real PostgreSQL/Redis services remain unverified. Dependency-advisory results are time-specific and do not guarantee absence of unknown vulnerabilities. The phase performed no live Groq requests.

## Phase 7B file inventory

| Area | Files created or modified in this phase |
| --- | --- |
| Settings | `backend/config/settings.py`, `backend/config/production.py`, `backend/config/database.py` |
| Deployment and dependencies | `render.yaml`, `backend/gunicorn.conf.py`, `backend/requirements.txt`, `backend/requirements-production.txt`, `backend/.env.example` |
| Operational controls and health | `backend/core/logging.py`, `backend/core/throttles.py`, `backend/core/views.py`, `backend/core/urls.py`, `backend/accounts/throttles.py`, `backend/ai_engine/views.py` |
| Extension configuration/build | `chrome-extension/api-client.js`, `scripts/build-extension.cjs` |
| Regression tests | `backend/core/test_production.py`, `backend/ai_engine/tests.py`, `tests/production-build.test.cjs`, `tests/extension-integration.test.cjs` |
| Documentation/artifacts | `README.md`, `.gitignore`, `docs/phase-7b-production-readiness.md` |

Existing Phase 7A modifications, including `backend/core/tests.py`, `backend/requirements-tooling.txt` and `docs/phase-7a-critical-security.md`, remain preserved and uncommitted. No existing model or migration file changed in Phase 7B.

## Remaining release gates / Phase 7C

1. Owner confirmation of exposed-key revocation/replacement; no key handling or provider request was performed here.
2. Real PostgreSQL migration/concurrency/backup/restore and real Redis multi-process/outage verification.
3. Linux/Gunicorn startup on the pinned runtime, Render Blueprint validation by Render, correct proxy-chain behavior, HTTPS and HSTS verification.
4. End-to-end request deadline/MV3 lifetime/retry recovery evaluation; durable global spending protection and registration-abuse policy.
5. Hosted-origin extension testing, privacy/support/deletion procedures, AI quality/signature evaluation and store packaging/review.

Sources: [Render Blueprint reference](https://render.com/docs/blueprint-spec), [Render health checks](https://render.com/docs/health-checks), [Render web services](https://render.com/docs/web-services), [Django proxy security settings](https://docs.djangoproject.com/en/5.2/ref/settings/#secure-proxy-ssl-header), [Django Redis cache](https://docs.djangoproject.com/en/5.2/topics/cache/#redis).
