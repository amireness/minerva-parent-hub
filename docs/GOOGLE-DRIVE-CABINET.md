# Google Drive cabinet

The cabinet is a local, independent prototype for fictional test records.
**Keep all real financial documents and notes out.** Earlier snapshots retain
removed notes and attachment references. Moving an upload to Drive trash
does not purge snapshots or permanently erase the file.
Public admissions, financial aid, deadlines, and the Resource Center
remain available without Google. Families record their own choices and
outcomes. Only Minerva provides official requirements and decisions.

## Architecture and consent

1. A CSRF-protected sign-in request starts Google OpenID Connect with
   authorization code, S256 PKCE, single-use state and nonce, and a
   ten-minute callback window. The token exchange runs on Flask. The Google
   Auth library verifies the token signature, issuer, audience, and expiry.
   The app checks the nonce and authorized party, rotates the session, and
   identifies the account by Google's stable `sub` claim.
2. A separate consent screen requests `openid profile` and
   `https://www.googleapis.com/auth/drive.file`. OpenID lets Flask verify
   that Drive belongs to the signed-in account. The Drive scope permits
   working with app-created and explicitly selected files. Sign-in uses
   only `openid profile` for identity, display name, and avatar.
3. The browser receives a signed HTTP-only SameSite=Lax session cookie
   containing an opaque identifier and Flask-WTF's CSRF nonce. The server
   keeps temporary identity, OAuth state, short-lived online access tokens,
   and pending Drive ID reservations in memory. No offline access or refresh
   token is requested. When access expires, reconnect to consent again.
4. The app looks for an owned cabinet under My Drive with the account's
   SHA-256 subject marker. Private records, attachments, and outcome
   correspondence use the connected account's scoped access. Before opening
   or downloading a file, Flask checks it appears on the requested bundle
   and asks Drive to verify account ownership and file availability.
5. Restarting Flask or Render clears temporary sessions. Reconnect with
   the same Google account and OAuth project to reopen records. Legacy
   SQLite tables, CLI commands, and data remain available for local
   maintenance. SQLite supplies public seed data and holds no new cabinet
   accounts, tokens, files, or metadata. Table removal or export is a
   separate decision.

References for Google configuration and authorization. [OpenID Connect](https://developers.google.com/identity/openid-connect/openid-connect) · [Drive scopes](https://developers.google.com/workspace/drive/api/guides/api-specific-auth) · [Google Picker](https://developers.google.com/workspace/drive/picker/guides/web-picker)

## Google Cloud and environment

1. Use a development Google Cloud project. Enable the Google Drive API.
   Configure Google Auth Platform branding and an External audience in
   Testing. Add only designated tester accounts. Use fictional files.
2. Create a **Web application** OAuth client. Register
   `http://127.0.0.1:5000/auth/google/callback` exactly. Use
   `http://127.0.0.1:5000` to open the app locally. If testing another
   host or port, register and configure its exact callback.
3. Add the identity and Drive scopes described above. Optional Picker setup
   requires the Google Picker API in the same project, a restricted browser
   API key, and the numeric Cloud project number. Add the app's origin under
   authorized JavaScript origins. Restrict the key to the Picker API and
   its documented website allowlist, including the app and
   `https://docs.google.com/*`.
4. Set the following environment variables. Put production credentials in
   the host's secret settings. Treat the Picker key as a restricted browser
   identifier. Keep local secrets out of version control.

| Variable | Purpose |
|---|---|
| `SECRET_KEY` | Random secret used to sign the Flask cookie and CSRF tokens |
| `GOOGLE_CLIENT_ID` | Google Web application OAuth client ID |
| `GOOGLE_CLIENT_SECRET` | Server-side OAuth client secret |
| `GOOGLE_REDIRECT_URI` | Exact registered OAuth callback |
| `SESSION_COOKIE_SECURE` | Set to `1` for HTTPS. Render also enables it automatically. |
| `GOOGLE_PICKER_API_KEY` | Optional browser-restricted Picker key |
| `GOOGLE_CLOUD_PROJECT_NUMBER` | Optional numeric project number for Picker |

Missing OAuth configuration leaves public pages available and shows a
configuration message at sign-in. If Picker is unconfigured, the attachment
selector lists supported Drive files already authorized for this OAuth
project, and local upload remains available.

## Drive format and recovery

```text
My Drive/
  Parent Hub/
    manifest.json
    records-<Drive file ID>.json
    AY 2025–2026/
      Income Statement/
        Original.pdf
        English translation.pdf
    AY 2026–2027/
      Medical Receipts/
        Original.png
```

Folder and upload names are for people. The app uses Drive IDs and does
not locate records by filename. The root's private app properties
`phOwner` and `phManifest` point to the account marker and initial
manifest. Each subsequent JSON snapshot has `phSnapshot=1` and
`phPrev=<previous Drive ID>`. The initial snapshot has `phSnapshot=1`
and no predecessor. The active snapshot is the tip of this chain.
The Family Hub rename leaves the legacy Drive folder name, schema version,
file IDs, owner marker, and manifest discovery intact. Reconnect with the
same Google account and OAuth project.

Version 1 stores a complete cabinet projection in each snapshot.

| JSON key | Version 1 content |
|---|---|
| `version`, `owner`, `next` | Integer schema version, SHA-256 account subject marker, Drive-reserved successor file ID |
| `years` | Map keyed by stable UUID hex with numeric `start`, editable `name`, and Drive `folder` ID |
| `documents` | Map keyed by stable UUID hex with title, kind, country, language, period, issuer, notes, associated `years`, optional `folder` and `storage_year` for app uploads, and a `files` map from `original` or `translation` to Drive file ID |
| `reports` | Map keyed by stable UUID hex with year, title, country, language, meaning, form, field, category, notes, clarification, source, date, related document IDs and ISO `updated` timestamp |
| `outcomes` | Map keyed by academic-year UUID with year, status, date, title, funding, notes, related document IDs and ISO `updated` timestamp |
| `pending_trash` | Optional map from Drive file ID to bundle ID while an explicitly confirmed move to trash is incomplete |

Flask validates the owner marker, version, types, IDs, dates and internal
references before displaying or updating data. An academic year's display
name can change independently of its start year, folder, ID, and links.
Cabinet updates submit the displayed head ID. Each head reserves one Drive
ID for its successor. Concurrent writers trying that ID cannot silently
overwrite one another because Drive rejects a second create. Pagination
and malformed metadata errors stop writes. Check Drive trash and restore
a missing manifest or revision before retrying. Preserve JSON snapshots
when moving or exporting the cabinet. Download the folder from Google Drive
to export uploaded files and JSON. Download linked existing files separately
from their original folders.

Snapshots retain earlier values, including entries removed from the current
cabinet. There is no individual historical purge or in-app revision repair.
Initial setup can retry in the same session. If that session ends during
setup, it can leave a folder with no manifest. An interrupted
upload or losing write can leave an unattached file in Drive. Verify the
contents in Drive before manually moving, restoring, or deleting any items.
A permanently deleted latest snapshot may leave the preceding snapshot
visible. Test revision recovery with fiction before expanding access.

[Drive pre-generated IDs and retries](https://developers.google.com/workspace/drive/api/guides/manage-uploads)

## Files and data ownership

- Uploads accept PDF, PNG, and JPEG, up to 4 MiB per file. The app checks
  signatures and uses generated names. File streams and upload buffers are
  temporary memory. The app sends files to an owned, unshared bundle folder under the academic year where it first
  uploads a file and then saves attachment references. Retrying the same
  form in the same session can reuse successfully uploaded files.
- Picker grants access to a selected file. When enabled, a CSRF-protected,
  no-store response supplies the short-lived Drive token to the Picker
  client only on request. The token is held in browser memory for Picker. The app stops Picker setup
  if the SDK puts the token in its generated URL.
  An existing file remains where it is. The app neither copies it nor
  changes its sharing. The server rechecks ownership, MIME type, and access
  even when the submitted ID came from Picker.
- The applicant's account is never involved. Families provide their own
  original, translation, interpretation, and outcome. The app opens
  attachments in Google Drive, where Google applies the file's permissions.
- Removing or replacing an attachment keeps its Drive file. A confirmed
  move to trash requires an owned, unshared app upload in its original
  cabinet bundle folder, Drive trash permission, and a single live
  attachment reference across the cabinet. The app first saves the
  removal and pending request in Drive, then moves the file to trash.
  If Drive or the final snapshot write fails, My Records offers a retry.
  A file externally moved, shared, or permanently erased while pending
  may need manual review. Picker source files elsewhere stay in place.
- Sign-out ends the local session. Disconnect drops the local Drive grant
  and asks Google to revoke it when the access token is available. Google
  can revoke grants for the same project. If a grant has expired or the
  revocation request fails, use [Google Account connections](https://myaccount.google.com/connections)
  to revoke consent. Both actions leave files and metadata in Drive.
- Family Hub handles sensitive file bytes during uploads and can access
  authorized files and metadata while connected. Keep the cabinet and year
  folders private. Google sharing settings remain under the owner's control.

## Local review

From the repository root in Windows Git Bash, with Python, Node 22+ and
Chrome installed:

```bash
python -m venv .venv
source .venv/Scripts/activate
python -m pip install -r requirements.txt
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_hex(32))')"
python -m flask --app parenthub prepare-db
python -m pytest
node tools/check_flask_browser.mjs
python -m flask --app parenthub run --host 127.0.0.1 --port 5000
```

The browser harness runs a loopback mock provider and synthetic Drive. For
manual testing without Google, start the mock server with
`.\.venv\Scripts\python.exe tests/browser_cabinet_server.py 5087`
from PowerShell after setting `SECRET_KEY` and a disposable `DATABASE_URL`
as described in the README. Open
`http://127.0.0.1:5087/_mock/configure` to enable fictional sign-in.
The mock server is for loopback only and is never used in Render.

For live OAuth testing, set the Google variables locally first. Sign in using
the designated test account, connect Drive, create an academic year, upload
fictional documents, select an existing fictional file with Picker, and
verify access after restarting Flask. Use a second test account to verify
isolation and the account mismatch consent error. Verify Drive ownership,
duplicate submission, revoked consent, upload failure, and revision recovery.

## Render and public-use gate

This prototype requires a single running process on one instance for its
in-memory sessions. Run Gunicorn with one worker, bounded threads, and no
access log containing OAuth callback query strings. Render must set and
overwrite the forwarded scheme at its trusted proxy. Use HTTPS, register the
exact HTTPS callback, and set `SESSION_COOKIE_SECURE=1`. Carry secrets in
Render's environment. Do not put OAuth codes, tokens, request bodies, file
metadata, or financial values into access logs, traces, or error telemetry.
Keep the Google app in Testing and limit access to designated accounts.

### Diagnosing sign-in

1. In Google Auth Platform, check the Web application client and its exact
   HTTPS redirect URI ending in `/auth/google/callback`. Match the full
   origin and callback shown in Render configuration. Register the exact
   origin for Picker if enabled. Verify Drive and Picker API settings.
2. Confirm the audience and publishing status. In External Testing, add the
   tester's exact Google account for Drive consent. Google's basic identity
   scopes may sign in without that allowlist. Check Workspace administrator
   restrictions and Internal-audience domain restrictions separately.
3. Verify Render runs one worker/instance and the proxy supplies HTTPS to
   Flask. Check that the browser starts and returns on the same application
   hostname and accepts the Secure, HttpOnly, SameSite=Lax session cookie.
4. Use a fresh browser profile and a previously authorized profile. Confirm
   the login POST navigates in the same tab to Google. In browser Network
   and Console, look for rejected requests, CSP navigation errors, redirect
   mismatches, or cookie rejection. Record only status and sanitized error
   categories. Keep URLs with query strings, cookie values, tokens and
   browser exports out of tickets and logs.
5. Cancel consent and try again. Test identity and Drive separately, with
   an eligible tester and an unlisted account. Google can display an error
   on its own page without returning to the app. Check that Drive access
   renews through Reconnect and that the same folder reappears. This app
   uses short-lived online tokens, so reconnection is expected even when
   Google's Testing-mode refresh-token limits are irrelevant.

### Retention and cleanup

Do not delete individual snapshots from the active chain. Inventory the
latest manifest and all referenced IDs before touching orphan candidates.
For disposable fictional data, the owner can export the folder if needed,
then remove the entire verified test cabinet in Drive. Review unreferenced
uploads and Google Drive trash separately and preserve Picker source files.
Before real use, design and validate compacted history, an explicit retention
period, a user-approved purge procedure, and recovery after partial failure.
No historical snapshot has been rewritten or cleaned up by this iteration.

Before confidential use, exercise live OAuth, Picker, least-privilege grants,
revocation, conditional Drive creates, conflict and corruption recovery,
document ownership, sharing behavior, and OAuth callback redaction through
the actual hosting proxy. Review privacy disclosures, Google verification
and production-readiness requirements, session and upload abuse limits,
browser compatibility, required retention and deletion behavior, and
operations for Drive API failures. A larger deployment would need a shared
secure temporary session implementation. Neither legacy SQLite nor an
ephemeral disk supplies that service.
