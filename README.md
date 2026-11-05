# Authorities Portal

A read/comment dashboard for national authorities (regulators/CSIRTs) over TheHive,
aggregated across multiple operator organisations. Case register, CVE roll-up, and
reports/evidence library are read live from TheHive; the one write action is posting a
comment on a case.

This is a standalone extract of a tool that normally ships as part of a larger project
and depends on a sibling "operator portal" package for a few shared primitives
(session-token signing, settings-at-rest encryption, a tiny settings store). Those
pieces have been vendored directly into this repo (`src/authorities_portal/crypto.py`,
`db.py`, `settings_store.py`, `thehive.py`) so this repo has no dependency on anything
outside itself. See **"Known issue: posting comments"** below — that's the actual
reason this got pulled out into its own repo to share.

## Comments on TheHive 4 vs TheHive 5

TheHive 4.x has no case-comment resource — that arrived in TheHive 5. So a "comment"
here is implemented as:

- **TheHive 4**: a log entry on a dedicated task titled **"Authority communication"**
  on the case (created once per case, reused after that). Operators see it in
  TheHive's case &rarr; Tasks tab.
- **TheHive 5**: the native `POST /api/v1/case/{id}/comment` resource.

`TheHiveClient.add_comment()` / `list_comments()` (in `src/authorities_portal/thehive.py`)
pick the right behavior automatically by reading TheHive's reported major version
(`GET /api/status`).

## Known issue: posting comments (help wanted)

Posting a comment on a case that belongs to an operator org other than this account's
own org intermittently/consistently 404s with "Case not found," even once the case is
visibly readable in the dashboard. What's been established so far, against a real
TheHive 4.1.24:

- Cases are *discovered* per-operator via a per-call `X-Organisation: <operator>`
  header override on `search_cases()` — this works: the dashboard correctly lists
  cases from every linked operator org.
- *Acting* on a case (creating the "Authority communication" task, posting a log to
  it, listing observables) is a different story. Sending those calls under
  `X-Organisation: <operator>` — i.e. pretending to be the operator org that owns the
  case — gets a 404 or 403, because this account has no real membership in that org:
  `GET /api/case/<id>` with that header still returns 200 with the case body, but
  `"permissions": []`, which TheHive then uses to reject any mutating call.
- Sending those same calls under this account's own default org context (no
  override) only works if the case has actually been **shared** into this account's
  org — via a TheHive "linked organisations" relationship (Organizations view &rarr;
  select the org &rarr; "Linked organizations" &rarr; "Manage linked organizations,"
  with a `supervised` sharing rule so new cases auto-share), or a one-off manual share
  on an individual case via that case's own "Sharing" button.
- There is no direct cross-org user membership available in this TheHive deployment
  that would let one account act with another org's permissions — linking orgs is the
  only mechanism that's been found to grant write access to another org's case.

Current code path for a comment post: `dashboard.py`'s `post_comment` &rarr;
`TheHiveClient.add_comment()` &rarr; `_authority_task_id()` (finds/creates the
"Authority communication" task via `list_tasks`/`create_task`) &rarr; `add_task_log()`.
All of these now always use the client's own default org context (no per-call
override) — see the `organization` parameter history in `thehive.py` if you're
tracing through why. If you have TheHive 4/5 federation experience and can see a way
to either (a) grant real cross-org write permissions short of the linking dance above,
or (b) make the linking-based sharing reliable enough that every case an authority
needs to comment on is guaranteed to be shared into its org automatically, that's the
help this repo is being shared to get.

## Setup

1. Create a **dedicated TheHive user for this authority** (TheHive &rarr; profile &rarr;
   Create API Key) — a separate account from whatever created the cases, so comments
   show up as a distinct TheHive user rather than looking like automation.
2. **Link this account's own organisation to every operator organisation** you want
   cases from (see "Known issue" above for exactly what this does and doesn't grant).
3. Copy `.env.example` to `.env` and fill in `THEHIVE_API_KEY` (or leave it blank and
   set it later from the Settings page once the tool is running).
4. `make up` (builds the image, starts the container on port 8085).
5. Open `http://localhost:8085/`. If `AUTHORITY_SECRET_KEY` / `AUTHORITY_USERNAME` /
   `AUTHORITY_PASSWORD` are all unset, the dashboard is open with no login.
   Set all three to require login.
6. Visit **Settings** to point at TheHive (URL, API token, organisation) and to
   configure which operators show up and the TheHive **organisation login** each one
   maps to (`AUTHORITY_OPERATORS`, e.g. `UPAT=UPAT,WINGS=WINGS,OQ Tech=OQTEC`). Use
   "Test connection" to confirm the token works before relying on it.

### Why organisation membership, not tags

Cases are filtered by TheHive's own org membership (`X-Organisation: <operator>`),
not by a tag convention — some cases are created directly in TheHive's UI with no
tag guaranteed, and a tag convention has no way to express "which org can write here"
anyway, which is exactly the problem above. TheHive's own multi-tenancy already
distinguishes operators natively (each one is a real TheHive organisation), so once
this authority's own org is **linked** to all of them, searching/filtering by
`X-Organisation: <operator>` works automatically for every case regardless of how it
was created. Linking only governs search/read visibility and new-case auto-sharing,
though — see "Known issue" above for why comment *writes* don't just use that same
header.

## Environment variables

See `.env.example` for the full list and defaults. Everything under `THEHIVE_*` and
`AUTHORITY_OPERATORS` / `AUTHORITY_REFRESH_S` can also be changed at runtime from the
Settings page without a restart — values set there take priority over the `.env` file.

`BRFB_PUBLIC_URL` points at an optional, separately-hosted tool (not included in this
repo) that gets embedded as an iframe in a "Broadcast a CVE to IR" section. Leave it
unset and that section is hidden entirely.

## What's not implemented

- A push-based callback from an external IR platform — the dashboard only polls
  TheHive (default every 10s, `AUTHORITY_REFRESH_S`).
- Broadcast-to-IR (beyond the optional BRFB iframe above) and sector recommendations —
  disabled placeholder cards in the "Respond" panel.
- Multi-user roles — a single shared authority account.

## Development

```
make test    # pytest, mocked TheHive client, no real TheHive needed
make lint    # compileall
make up      # docker compose up --build
```

Running the test suite outside Docker:

```
pip install -e .[test]
pytest src/authorities_portal/tests
```
