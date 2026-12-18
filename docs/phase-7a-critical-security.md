# Phase 7A: critical security fixes

Review date: December 18, 2026. Scope: dependency security, secret-file hygiene, published-reference exposure checks, and regression validation. The extension UI, mentor policies, APIs, database schema, and JWT behavior were not changed. No deployment, commit, push, history rewrite, or reflog deletion was performed.

## Dependency changes

| Dependency | Before | After | Reason |
| --- | --- | --- | --- |
| Django | 5.2.19 | 5.2.20 | Latest non-yanked stable 5.2 LTS patch compatible with the installed Python 3.10.10, verified against PyPI and Django's official release information |
| pip | 22.3.1 | 26.3.1 | Remove packaging-tool advisory matches identified by the audit |
| setuptools | 65.5.0 | 84.2.1 | Remove packaging-tool advisory matches identified by the audit |
| Django REST Framework | 3.18.3 | 3.18.3 | Existing version remains compatible; unchanged |
| Simple JWT | 5.5.1 | 5.5.1 | Existing version remains compatible; unchanged |
| python-dotenv | 1.2.4 | 1.2.4 | No advisory match in the checked environment; unchanged |
| Groq SDK | 1.7.0 | 1.7.0 | No advisory match in the checked environment; unchanged |

Application dependencies remain in `backend/requirements.txt`. Packaging tools are pinned separately in `backend/requirements-tooling.txt`, so they do not become application runtime requirements. These files pin direct dependencies, not every transitive dependency; the vulnerability result below applies to the installed environment at the review date.

Django 5.2.20 addresses the seven advisory matches previously identified for 5.2.19: CVE-2026-115868, CVE-2026-119642, CVE-2026-124827, CVE-2026-125673, CVE-2026-127929, CVE-2026-132092, and CVE-2026-132809. The official release describes two high-, one moderate-, and four low-severity issues. Advisory databases can assign different severity labels. Several affected features, including GIS and the admin site, are not enabled in this application. The conditional SQL-injection query pattern was not demonstrated in Student Buddy; upgrading removes the known affected framework version rather than claiming an exploit was reproduced.

Sources: [Django 5.2.20 release notes](https://docs.djangoproject.com/en/5.2/releases/5.2.20/), [official security announcement](https://www.djangoproject.com/weblog/2026/dec/02/security-releases/), [supported releases](https://www.djangoproject.com/download/).

## Credential handling and scan evidence

- The private `backend/.env` was not inspected, copied, edited, printed, or used for a live provider request by this phase. Django initialization necessarily loads its existing environment settings; provider interactions in the test suite are mocked.
- `.env`, `.env.*`, virtual environments, local SQLite files and backups are ignored. `.env.example` is the explicit tracked exception. Additional ignore rules cover `.secrets/` and common private-key containers (`*.pem`, `*.key`, `*.p12`, `*.pfx`). Ignore rules do not remove already tracked content or make accidental secret storage safe.
- The current `.env.example` contains example placeholders for Django, JWT and Groq credentials. A regression test checks the exact public placeholders and any optional database-password example without including a pasted secret in failure output.
- The scan inspected current tracked files and 166 available historical Git blobs, including historical ZIP members smaller than 5 MB. It searched provider-key patterns, private-key headers, JWT-shaped strings, and suspicious environment-secret assignments without printing matched values. It did not read the private `.env` to compare a replacement key.
- A live `git ls-remote --refs origin` query advertised only `refs/heads/main`, pointing to `ee191350bfcd8714c55f28b847021998093ab362`. The scan examined the history reachable from that published reference: no credential-pattern matches were found. Current tracked files also had no matches.
- Two credential-containing snapshots of `backend/.env.example` remain in local reflog history (object prefixes `4f98abd4adda` and `94503be5b697`). Neither was reachable from the advertised published reference at scan time. These objects were not deleted or rewritten.
- The scan is not proof that a credential was never published. Unadvertised/deleted remote refs, GitHub caches, forks, other clones, screenshots, logs, provider-account records, and unsupported secret encodings are outside this check. Secrets remain sensitive even when a pattern scanner finds nothing.

## Rotation remains an owner action

The previous audit established that the then-active Groq credential appeared in a historical example-file snapshot. This phase does not verify that it has been revoked and does not request or transmit a replacement secret. Therefore the credential incident must remain **pending**, even though the tracked example is clean.

1. Revoke the exposed key in the Groq dashboard and review its usage. Do not merely create another key while leaving the old one active.
2. Generate a replacement privately and save it only in ignored `backend/.env` or the future hosting provider's secret settings. Never paste it into `.env.example`, Git, chat, or a command that prints it.
3. Stop any running Django process and restart it from `backend/`. If that terminal has an obsolete process-level override, remove it without printing it:

   ```powershell
   Remove-Item Env:GROQ_API_KEY -ErrorAction SilentlyContinue
   .\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
   ```

4. Confirm revocation using the provider's account controls. After a privately configured restart, perform a normal extension action. Do not send either key to an assistant for verification.

After rotation, the historical snapshots still contain the revoked value. Revocation prevents future authentication with that value; it does not undo past usage, erase copies, or prove there was no prior misuse. No automatic history cleanup is necessary to claim rotation, and none was performed here. Any later cleanup should be a separately reviewed decision.

## Revalidation

Executed in the existing virtual environment after upgrading:

| Check | Result |
| --- | --- |
| Full Django/DRF suite, including isolated HTTP worker integration | 88 passed; Groq mocked |
| Extension suite | 45 passed |
| Django system check | Passed |
| Migration drift (`makemigrations --check --dry-run`) | No changes detected |
| Applied migrations (`migrate --check`) | Passed |
| Dependency consistency (`pip check`) | No broken requirements |
| OSV lookup of installed packages | 25 queries and 25 results; no advisory matches |
| Production check (`check --deploy`) | Five existing security warnings remain |
| JavaScript syntax | 11 files passed |
| Ignore behavior | 10 secret/local-file paths ignored; `.env.example` remains trackable |
| Git whitespace and staging | Working/index whitespace checks passed; no staged changes |
| Candidate file scan and documentation links | No matching credentials or broken local links |

The additional test verifies secret placeholders. Existing JWT, ownership, idempotency, conversation, quota, provider-format, and extension tests were preserved. All phase changes remain unstaged for review.

The OSV query sent only public package names/versions to `https://api.osv.dev/v1/querybatch`. No source, private environment values, prompts, tokens, or user data were sent. A clean advisory query means no known matches returned at that time, not a guarantee of vulnerability-free software. Check again after dependency changes and before deployment.

## Remaining release limits

Dependency remediation is complete for the identified advisory matches. Credential remediation is pending owner-confirmed revocation/replacement. Phase 7A cannot be declared fully closed until that action is completed.

The five production warnings are unchanged: HSTS, HTTPS redirection, secure session cookies, secure CSRF cookies, and DEBUG. Local HTTP development settings are not production settings. PostgreSQL deployment, shared throttling, global spending controls, request-deadline alignment, and store/privacy preparation remain later work. This patch does not attempt to resolve them.
