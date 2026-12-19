# Phase 7C — Integration verification and reliability

Review date: 18 December 2026. **Local reliability work is implemented; production integration verification is incomplete. Controlled-beta sign-off is withheld.** No deployment, cloud resources, commits or pushes were performed. Private `.env` credentials were not read or changed.

## Final verification rerun — 19 December 2026

**Verdict: verification remains blocked for production services; do not begin a beta deployment under Phase 7D yet.** Deployment planning may continue. This rerun changed only this report; no application fixes were necessary for the tests executed. The repository was clean before this report update. No private credential files were inspected, and no commits, pushes, deployments or history changes were performed. The requested GitHub update remains pending because the same request expressly prohibited committing or pushing.

| Executed today | Actual result |
| --- | --- |
| `scripts/verify_integration.py` | BLOCKED at the Docker prerequisite. Docker is absent from PATH and its usual Program Files executable is absent. No images, containers, migrations, outage injections or backup/restore operations ran. |
| Linux availability | Sandboxed WSL enumeration returned access denied; repeating the read-only enumeration outside the sandbox exited successfully with no distributions listed. No usable Linux distribution was demonstrated. Native PostgreSQL/Redis commands were not found. |
| Full backend suite, verbosity 2 | **117 collected; 112 passed, 5 skipped, 0 failures**, 19.206 seconds. All migrations applied successfully to an isolated in-memory SQLite test database. This does not prove PostgreSQL compatibility. |
| Full extension/build suites | **48 passed, 0 skipped, 0 failed**; network and Chrome APIs mocked. |
| Django and migrations | `check`, `makemigrations --check --dry-run` and `migrate --check` passed. The existing local database was only checked, not migrated. |
| Dependency compatibility | `pip check` passed. Today's run did not repeat the external advisory query; the OSV result below belongs to the 18 December review. |
| Syntax | All 14 JavaScript files passed; the four integration-specific Python files parsed successfully. |
| Offline Chrome layout | **13 cases passed** on Chrome 158.0.8127.108. Measurements match the table below. New ignored artifacts: `.local-backups/layout-1797684318948/`. |
| Actual installed-extension probe | `installedExtensionVerified: false`: no Student Buddy worker loaded through command-line flags. This is an unverified integration gate, not a successful browser test. No live Groq request was attempted. |
| Personal SQLite preservation | Before/after SHA-256 remained `282fd2aa26b2d3d1340b44559fcefb508dad05dcf4cbc07f7b4dddfaa0b32b95`. No personal browser profile or database records were modified. |

### Why the five tests were skipped

The explicit `STUDENT_BUDDY_INTEGRATION_SERVICES=1` guard is deliberately absent from the default SQLite run. It must only be enabled by the isolated Docker profile, never against a personal or hosted database. The skipped tests are:

- PostgreSQL `test_concurrent_message_writers_preserve_unique_chronological_sequence`.
- PostgreSQL `test_database_connection_failure_and_healthy_connection_recovery`.
- PostgreSQL `test_postgres_global_capacity_serializes_concurrent_accounts`.
- Redis `test_redis_counter_operations_support_concurrent_workers`.
- Redis `test_two_application_processes_share_the_same_rate_counter`.

No skipped test was silently counted as passed. Real PostgreSQL migrations/constraints/concurrency/restore, Redis cross-worker throttling/outages/restart persistence, and Linux/Gunicorn startup/SIGTERM remain **unexecuted**, not known-good or known-broken.

### Timeout, UUID and lease evidence from this rerun

The passing suite includes `test_json_retry_uses_remaining_budget_not_a_fresh_deadline`, `test_real_sdk_slow_response_body_obeys_total_deadline`, `test_late_result_is_not_saved_and_conversation_lease_is_released`, `test_expired_lease_fences_out_late_response`, `test_success_replay_and_key_conflict`, and the transaction/overlapping-request checks. Extension tests cover preserving the action UUID through authentication refresh, limiter outage and retries, fresh UUIDs for new actions, and stale-response rejection. These establish local service behavior with mocked providers or a synthetic loopback SDK server; actual worker termination/database outage during a real provider request remains a deployment-stack test.

### Remaining controlled-beta gates

1. Make a Docker Linux engine available and run the exact harness commands below. Retain successful real-service results, investigate any failure, and test the intended PostgreSQL major version.
2. Verify managed database/cache TLS and networking, migrations, real backup restoration, proxy/HTTPS behavior and safe logs on the approved deployment stack. No environment-only or mocked test can establish these properties.
3. Complete the installed-extension checklist below, including a privately authorized real Groq call, all hint levels/full solution, refresh rotation, conversation recovery and failure/retry behavior. This remains required even if Docker verification passes.
4. Owner must confirm credential rotation and provider spending controls; this rerun neither inspected credentials nor verified rotation. Preserve usage-ledger retention; deleting accounts or restoring old request data can reduce the application-wide usage count. Application quotas are not monetary limits.
5. Complete beta privacy/retention/support and incident-monitoring requirements, then obtain explicit deployment approval. HSTS subdomains/preload remain policy decisions, not warnings to silence automatically.

No functional regression was observed in executed tests. **There is insufficient real-service evidence to approve a controlled beta or claim Phase 7C is fully verified.**

## Files in this change

Modified:

- `README.md`, `backend/.env.example`: current verification status and configuration guidance.
- `backend/ai_engine/provider.py`, `backend/ai_engine/services.py`, `backend/ai_engine/usage.py`: shared deadline, late-result rejection and safe capacity reservation.
- `backend/config/settings.py`, `backend/config/production.py`: validated deadline/capacity settings and disposable-profile isolation.
- `backend/gunicorn.conf.py`, `render.yaml`: worker timeout and Render reliability settings.
- `backend/core/test_production.py`: configuration regression checks.
- `tests/browser-layout.cjs`: reusable CDP helper without changing standalone layout checks.
- `tests/extension-integration.test.cjs`, `tests/production-build.test.cjs`: global quota classification and fixed client-timeout contract.

Created:

- `backend/ai_engine/test_reliability.py`, `backend/core/test_services_integration.py`.
- `backend/config/integration.py`.
- `.dockerignore`, `compose.integration.yaml`, `integration/Dockerfile`, `integration/compose.env`.
- `scripts/integration_seed.py`, `scripts/verify_integration.py`, `scripts/verify-live-extension.cjs`.
- `docs/phase-7c-integration-verification.md` (this report).

Earlier phase functionality and pre-existing work were preserved. No dependency versions or migrations changed during this phase. No UI styles or mentor rendering code changed.

## Actual verification results

Environment: Windows, Python 3.10.10, installed Chrome 158.0.8127.108. Django 5.2.20, DRF 3.18.3, Simple JWT 5.5.1, Groq SDK 1.7.0, psycopg 3.3.10 and Redis client 8.1.0 remain unchanged. Gunicorn 27.0.1 is a Linux-only dependency, not a running Windows server.

| Check actually executed | Result and limits |
| --- | --- |
| Full Django/DRF suite | 117 collected: **112 passed, 5 skipped**. Includes authentication, ownership, persistence, mocked provider errors, new deadline/usage tests and production settings tests. Isolated SQLite test database. |
| Extension and production-build tests | **48 passed**, mocked backend/Chrome APIs. UUID preservation, refresh rotation, logout, histories, stale responses and safe rendering retained. |
| Real SDK over local HTTP fixture | Passed cancellation during a slow response body, and one JSON-validation retry with identical request bodies. Uses synthetic credentials and a local server; no real Groq calls. |
| Django checks | No issues in development settings. |
| Migration checks | No model changes or unapplied local migrations. No new migrations added. |
| Production deployment check | No errors; intentional `security.W005` and `security.W021` warnings for HSTS subdomains/preload. Synthetic production environment only; no database/cache connectivity demonstrated. |
| Dependency checks | `pip check` passed; OSV queried 30 installed/pinned package versions (including Linux Gunicorn), no advisories returned. A point-in-time advisory lookup is not a guarantee against vulnerabilities. |
| Syntax | 14 JavaScript files passed `node --check`; 68 backend/script Python files parsed successfully. |
| Git checks | Whitespace check passed; no staged changes. Existing local SQLite SHA-256 remained unchanged. |
| Offline Chrome layout fixture | 13 viewport/mode cases passed with computed dimensions, scrolling and code-copy checks. This uses the real rendering engine with mocked extension/network integration. |
| Installed extension / live LeetCode | **Blocked.** This Chrome installation did not load Student Buddy via command-line extension flags. Manifest identity was checked; browser-provided workers do not count as Student Buddy. A separate navigation encountered a LeetCode challenge. No successful installed-extension/live-Groq test claimed. |
| Real PostgreSQL / Redis / Linux Gunicorn | **Not executed.** Docker, PostgreSQL and Redis executables are absent; WSL reports that it is not installed. The integration runner correctly reports BLOCKED. |

The existing SQLite database was not migrated, overwritten or used as an integration fixture. Its before/after SHA-256 is `282fd2aa26b2d3d1340b44559fcefb508dad05dcf4cbc07f7b4dddfaa0b32b95`.

### Measured conversation heights in offline Chrome

Values are conversation `clientHeight` in pixels, not panel height. Expanded/collapsed, resizing and viewport bounds assertions passed. These results do not verify live LeetCode CSS or installed-extension behavior.

| Viewport | Normal | Expanded | After manual resize |
| --- | ---: | ---: | ---: |
| 1366 × 768 | 360 | 424 | 273 |
| 1920 × 1080 | 513 | 736 | 273 |
| 1280 × 720 | 315 | 376 | 273 |
| 390 × 640 | 252 | 279 | Not measured |
| 900 × 480 | 153 | 153 | Not measured |

## Deadline and retry design

Previously, a 28-second extension timeout could expire before two 25-second provider attempts completed. Now:

- `AI_REQUEST_DEADLINE_SECONDS=24` bounds the cooperative mentor-service budget; accepted range is 5–24 seconds.
- The provider receives the remaining service budget minus a three-second persistence margin, capped at 21 seconds with default settings.
- The official asynchronous Groq SDK runs under `asyncio.wait_for`; SDK automatic retries are disabled. Socket timeout is the smaller of `GROQ_TIMEOUT_SECONDS` and the remaining budget.
- At most two calls are allowed. Only the existing JSON-validation failure permits the second attempt. Both attempts share one deadline; retries never reset it.
- Late completions are rejected before saving assistant messages. Normal provider failures mark the existing request failed and release the conversation lease when the database is available. No database transaction stays open during the provider call.
- Production PostgreSQL statement/lock timeouts are three/two seconds. Gunicorn's 35-second timeout is a worker-stall watchdog, not the normal AI deadline. Render's lease is 60 seconds; local default remains 120. A crashed worker's lease expires and is reclaimed on a subsequent request.
- The extension keeps its existing 28-second timeout, same-UUID retries and stale-response guards. A replay of an already completed logical action returns its stored result; a genuinely new action needs a new UUID.

This is **not an absolute ingress-to-response wall-clock guarantee**: authentication/throttling precede the service deadline; synchronous database work, OS DNS stalls and process scheduling cannot all be preempted by an asyncio timer. Database outage can also prevent failure/lease updates until recovery. The UUID ledger, lease expiry and process watchdog provide recovery; verify these on the actual Linux/managed-service stack before release. A client timeout alone does not prove the server failed.

The SDK's async API is documented in the [official Groq Python repository](https://github.com/groq/groq-python). Chrome documents service-worker lifetime limits in its [extension lifecycle guide](https://developer.chrome.com/docs/extensions/develop/concepts/service-workers/lifecycle).

## Usage and security controls

Existing per-user persisted daily quotas and shared-cache rate limits remain. New `AI_GLOBAL_DAILY_PROVIDER_CALL_LIMIT` reserves **two worst-case provider-call slots per logical request** using retained `MentorRequest` records. Default is disabled (`0`) locally and `200` in production, allowing up to 100 new logical actions per UTC day at that setting. Unused slots and failures are not refunded. Replays do not reserve again.

PostgreSQL transaction advisory locking serializes this reservation across accounts; SQLite's initial owner update serializes writers locally. The PostgreSQL path still requires real-service verification and assumes Django's normal READ COMMITTED isolation. No transaction spans network I/O. Local tests verify reservations survive cache resets and conversation deletion.

**Retention matters:** deleting accounts cascades request records; administrative purges or restoring an older backup can reduce this ledger. Retain current-day accounts/request records. This is a conservative application guard, not an immutable billing ledger or a monetary spending ceiling. Provider-enforced budgets/alerts, verified account controls and a retention-independent accounting design remain necessary for broad public access. Output-token limits do not bound total cost across accounts and models.

`AUTH_GLOBAL_REGISTER_RATE` adds a cross-IP registration guard (production default `20/hour`). Together with per-IP signup limits, this reduces simple account-farming. It does not verify email or prevent distributed abuse; a global limit can itself be exhausted to deny legitimate registrations. Use a small invited beta and monitor capacity/rejections.

Redis remains required for production throttling. Existing limiters fail closed with sanitized `limiter_unavailable` responses if Redis fails; the extension retains the same logical action UUID. Rate limits are abuse controls, **not strict concurrent financial reservations**. DRF history-based per-user/IP throttles may admit extra requests under races; the separate durable global quota bounds reserved provider calls while its records are retained.

No CORS widening, JWT storage changes, private-key operations, UI redesign or production endpoint changes were introduced. The extension recognizes `global_quota_exceeded` without exposing provider errors. Production rejects the disposable integration flag.

## Isolated PostgreSQL, Redis and Linux harness

These files prepare real verification; **they have not passed a Docker run here**:

- `compose.integration.yaml`: PostgreSQL 17, Redis 7.4 with AOF and `noeviction`, private Docker network, disposable named volumes, loopback-only Gunicorn port `18080`.
- `integration/Dockerfile`: Python 3.12.16 Linux image, pinned backend/server dependencies and Node test runner.
- `backend/config/integration.py`: requires explicit opt-in, disabled dotenv, exact fixture database/host and dedicated Redis database. Production settings refuse this flag.
- `.dockerignore` excludes private environment files, local backups, virtual environments, SQLite data and Git metadata. Compose explicitly receives the public `integration/compose.env`; no private `.env` is loaded.
- `backend/core/test_services_integration.py`: five tests for PostgreSQL concurrent ordered messages, cross-account quota reservations, failure/recovery, cross-process Redis throttling and concurrent Redis increments. Skipped outside this isolated profile.
- `scripts/verify_integration.py`: migrates PostgreSQL, runs all suites, seeds only synthetic records, starts two Gunicorn workers, tests login/profile/shared limits, injects Redis/database outages, checks restart recovery, dumps/restores fixtures and checks table counts, then checks SIGTERM shutdown. It does not call Groq or use private credentials.

The harness uses local plaintext connections on a private disposable network; it does **not** verify managed PostgreSQL/Redis TLS, Render ingress, production DNS or certificates. PostgreSQL 17 coverage also does not prove compatibility with a different managed-server major version. Pin/confirm the target version and repeat on the deployment stack.

### Exact PowerShell commands

First install/enable Docker Desktop with its Linux engine/WSL prerequisites yourself. No installer or paid resource was invoked by this phase. Then, from a fresh PowerShell terminal:

```powershell
Set-Location 'C:\Users\Shivangi Ahuja\Desktop\Student Buddy'
docker version
docker compose version
.\backend\.venv\Scripts\python.exe -B .\scripts\verify_integration.py
```

Require every stage to pass; BLOCKED is not a pass. The runner stops services on success but retains disposable volumes and backup/restore targets for inspection. On failure, services may remain running. To inspect or stop this exact test project:

```powershell
docker compose --env-file integration/compose.env --project-name student-buddy-7c -f compose.integration.yaml ps -a
docker compose --env-file integration/compose.env --project-name student-buddy-7c -f compose.integration.yaml logs --tail 80 server
docker compose --env-file integration/compose.env --project-name student-buddy-7c -f compose.integration.yaml run --rm app python -B manage.py test --noinput
docker compose --env-file integration/compose.env --project-name student-buddy-7c -f compose.integration.yaml stop
```

Use fresh disposable volumes for a clean rerun: prior login limits deliberately persist in Redis. Only after inspecting backups, you may explicitly remove **this test project's** containers/volumes with `docker compose --env-file integration/compose.env --project-name student-buddy-7c -f compose.integration.yaml down --volumes`. This is destructive to the disposable fixtures; it is never needed for existing SQLite or a real database. Do not substitute production service names or credentials. No such deletion was run here.

### Local regression commands without loading private credentials

From the repository root, this launches a child process with an allowlisted environment and synthetic values. It does not modify your private `.env` or parent shell configuration:

```powershell
@'
import os, subprocess, sys
env = {k: os.environ[k] for k in ('PATH','SYSTEMROOT','WINDIR','TEMP','TMP') if k in os.environ}
env.update({
    'DJANGO_LOAD_DOTENV': 'false', 'DJANGO_SETTINGS_MODULE': 'config.settings',
    'DJANGO_DEBUG': 'true',
    'DJANGO_SECRET_KEY': 'phase-7c-test-only-django-ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789',
    'JWT_SIGNING_KEY': 'phase-7c-test-only-jwt-ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789',
    'GROQ_API_KEY': 'test-only-mocked-provider-key',
})
for args in [('check',), ('makemigrations','--check','--dry-run'), ('migrate','--check'), ('test',)]:
    subprocess.run([sys.executable, '-B', 'manage.py', *args], cwd='backend', env=env, check=True)
'@ | .\backend\.venv\Scripts\python.exe -B -
node --test tests/extension.test.cjs tests/extension-integration.test.cjs tests/production-build.test.cjs
node tests/browser-layout.cjs
.\backend\.venv\Scripts\python.exe -m pip check
git diff --check
git diff --cached --stat
```

To repeat the installed-extension probe: `node scripts/verify-live-extension.cjs`. A BLOCKED result requires manual Load unpacked or a compatible Chrome for Testing/Chromium build; it must not be reported as success.

## Manual installed-extension gate

1. Start the existing local backend using your own privately configured environment: `Set-Location backend`, then `.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000`. Credential setup and key rotation remain the owner's responsibility.
2. Open `chrome://extensions`, enable Developer mode, Load unpacked the repository's `chrome-extension` folder (or Reload the existing entry), then refresh LeetCode.
3. Open Two Sum. Sign up/login using the extension-controlled page from the floating panel. Confirm the username updates without refreshing the page. Test all hint levels and an explicitly requested full solution, explanations and complexity. Confirm no direct `api.groq.com` traffic.
4. Test copy code, expand/collapse, resize and scrolling at 1366×768, 1920×1080 and 1280×720. Scroll up before a new response; it should not force you down. Use Jump to latest.
5. Refresh LeetCode and recover the same conversation. Switch problem/language, logout/login and switch users; confirm no history mixing or stale responses. Clear panel must not delete saved history; test new/delete conversation separately.
6. Stop/restart the backend during a request. Retry the same action and verify the UUID/result is reused, without duplicate messages. Test logout or problem switching while a response is pending. Exercise a slow mocked provider before testing real Groq privately.
7. Repeat using the built HTTPS extension against the eventual beta backend, including expired access tokens, refresh rotation, quota exhaustion, provider failures and browser/network interruptions. Record Chrome version, screenshots/dimensions, server version and outcomes without including tokens or private payloads.

## Backup, monitoring and controlled-beta gate

The disposable backup probe uses `pg_dump` custom format, restores into a separate empty database, then compares user/problem/conversation/message/request/daily-usage table counts. It has not executed here. Matching counts alone do not prove full production recovery: rehearse actual restoration, permissions, integrity checks, retention, encrypted off-site copies and recovery time. Restoring an older usage ledger can reopen daily capacity; coordinate provider controls before traffic resumes.

Before any authorized Render beta deployment:

- [ ] Run the Docker harness successfully and retain results; match the intended PostgreSQL major version. Resolve real concurrency/shutdown findings.
- [ ] Verify Redis outage/restart/cross-worker behavior and persistence on the chosen managed cache; configure capacity, eviction, alerts and private networking/TLS as applicable.
- [ ] Owner rotates the previously exposed Groq credential and confirms provider-enforced spending controls. Historical Git exposure is not removed by application configuration.
- [ ] Verify managed PostgreSQL TLS/connectivity, real migrations and a restore rehearsal on an isolated target. Do not overwrite the local SQLite database.
- [ ] Review the Render Blueprint in `render.yaml` and Phase 7B guide; choose approved plans, exact hostname, secrets, private connection URLs and cache sizing. No cloud resources have been created here.
- [ ] Confirm the real trusted proxy chain, HTTPS redirects, exact hosts and safe logs. Enable HSTS only after HTTPS verification; subdomains/preload remain a separate policy decision.
- [ ] Execute installed-extension and privately authorized live-Groq checks above, using an HTTPS production build with exact permissions. Record outcomes; automated mocks do not count.
- [ ] Publish privacy/data-retention/deletion/support information, define invite-only beta limits and incident procedures, and monitor readiness, 5xx, 429, deadlines, usage and provider spend without logging secrets or full conversations.
- [ ] Obtain explicit deployment approval. Then deploy via the Phase 7B procedure, run migration/readiness/auth checks, and repeat end-to-end tests before inviting users. Chrome Web Store publication requires its own review and approval.

**Next action:** make Docker/Linux available and run the isolated verification command. Student Buddy remains a locally tested MVP, not a production-tested public service.
