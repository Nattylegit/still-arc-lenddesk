# Validation

- Python module compilation and FastAPI app import passed.
- Four automated tests passed against an in-memory MongoDB substitute:
  1. Login/unauthenticated access, duplicate detection, partner → business → opportunity links, funding/paid confirmation guards, tasks, activity, next actions, dashboard, CSV/JSON exports, validation, private-IP research rejection, password change and logout.
  2. Company merge relinks opportunities and synchronizes their segment.
  3. Research rejects loopback, link-local/metadata, unspecified IPs, non-HTTP schemes, and URLs containing credentials.
  4. HTML extraction returns public emails/page title and leaves an unknown organization name blank.
- Client JavaScript syntax passed Node's parser.
- A simulated DOM smoke test rendered the dashboard, all ten navigation destinations, and the business creation dialog. This checks client wiring, not browser visuals or browser-to-server integration.
- Installed Python runtime dependencies in the build workspace; exact direct versions are in requirements.txt.
- Docker/Compose and Windows PowerShell startup were not executed here (Docker and PowerShell are unavailable in this workspace).
- Real MongoDB disk persistence, real browser visual behavior, and public website research networking still need checks on the user's PC. No claim of full browser E2E validation is made.
- This is a simpler local client, not a completed recovery of the original React interface. Recovered React fragments are retained but not built.
- Backend startup uses FastAPI's deprecated on_event API; it remains functional in the tested pinned version.

## Local recovery changes

Applied supplied CRM patches; corrected local cookie/CORS configuration; generate fresh secrets at first start; MongoDB has no published port; connect research requests to validated public IPs while verifying the original TLS hostname; reject nonstandard website ports and credentials in URLs; cap responses at 2 MB; use UTF-8 when HTTP charset is unspecified; reject passwords exceeding bcrypt's 72-byte limit; neutralize formula-like scalar CSV fields.


## Live Windows verification — November 4, 2026

Docker build and database health passed. Authentication, linked partner/business/opportunity creation, task completion, dashboard, CSV/JSON exports, and blocking research requests to loopback passed against the real running service. A temporary partner persisted across app restart and was removed afterward. Added outreach templates, reports, and research-to-record linking; JavaScript syntax check passed. Browser visual and interactive checks remain unverified. No existing production records were migrated.
