# LendDesk — local recovery edition

This is a launchable recovery of the Emergent backend with a simpler, dependency-light browser client. It is not the original React interface. Recovered original React files remain in `recovered_frontend/`; that directory is incomplete and not used at runtime.

## Start on Windows

1. Extract this whole ZIP into a permanent folder, for example `Documents\LendDesk`.
2. Start Docker Desktop (Linux containers).
3. Open PowerShell in the extracted `lenddesk` folder and run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Start-LendDesk.ps1
```

The script creates a fresh JWT secret and a random initial admin password on first run, prints the login, builds the container, waits for the app, and opens http://localhost:8765. The execution-policy override applies only to this script process. Initial image/package downloads require an internet connection and disk space. No paid APIs or hosting are used.

Email: `admin@stillarcfunding.com`. Use the generated password printed by the script, not the old Emergent password. If missed, read `ADMIN_PASSWORD` in your local `.env` yourself; do not share it. Changing the password in Settings updates the database; the original seed value in `.env` then stops being the login password. Keep your new password in your password manager.

Subsequent starts: rerun the script or `docker compose up -d`. Stop: `docker compose stop`. Logs: `docker compose logs --tail 100 app`.

## Data and privacy

The app is bound to this PC's loopback address only. MongoDB has no host port and uses an internal Docker network. Data persists in the `lenddesk-local_lenddesk-data` volume through normal restarts. **Do not run `docker compose down -v`: it deletes the database volume.** Keep `.env` out of GitHub. This package contains no production credentials or existing Emergent database records.

Export each collection as JSON under Settings for record backups. For a full database backup, from PowerShell in this folder:

```powershell
New-Item -ItemType Directory -Force backups | Out-Null
docker compose exec -T mongo mongodump --db lenddesk --archive=/tmp/lenddesk.archive --gzip
$mongoContainer = docker compose ps -q mongo
docker cp "${mongoContainer}:/tmp/lenddesk.archive" ".\backups\lenddesk.archive"
```

The backup contains private CRM data. Store it securely. Do not expose this HTTP configuration to the internet or change its bind address. Remote HTTPS deployment needs a separate reviewed configuration.

## Included behavior

Manual partner/business/contact/deal creation, editing, duplicate warnings and reviewed merges; linked records; activity logging; next actions; tasks; pipeline viewing and stage changes; funding and commission confirmations; dashboard; CSV/JSON exports; public single-page website research and history; password settings. No automatic outreach, submissions, underwriting, or paid services.

The simplified client uses stage dialogs instead of drag-and-drop. Task creation/completion is available; task editing/deletion and some advanced original UI controls are not implemented in this client. Research review pre-fills a record and links the saved record to its research log. Editable template-based outreach drafts and current pipeline/channel reports are included. AI-generated outreach, automatic company discovery, lender directory, and CSV import remain unfinished.

## Verification

See `VALIDATION.md` for actual checks and limitations. Docker startup was verified on the Windows PC on November 4, 2026. Live authentication, linked CRM records, tasks, exports, and record persistence across an app restart passed. Tests use an in-memory MongoDB substitute and do not prove disk persistence. Existing Emergent data is not migrated.
