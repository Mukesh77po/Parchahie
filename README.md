# Parchahi

Parchahi is an enforcement-clock prototype for finding non-consensual or
synthetic images, asking the affected person to confirm them, and drafting the
takedown notice that India's IT Rules are claimed to require.

The detector is only one signal. The product is the clock: a case moves from
`found` to `confirmed`, then `noticed`, then `resolved` or `escalated`, or it is
dismissed. Nothing is filed automatically, and there is no real submission path.

## Demo flow

The frontend has exactly four screens:

1. **Enroll** — create a face print from 3–5 selfies, or use the seeded demo
   identity. Only a 512-d embedding is stored.
2. **Watch** — scan the offline corpus and open one case per matched cluster.
3. **Review** — for each case, see only the server-blurred thumbnail and answer
   two questions. Both answers are required. A case is confirmed only when
   `is_me=true` **and** `non_consensual=true`; every other answer dismisses it.
4. **Enforce** — draft the notice PDF, start the claimed deadline, watch the
   countdown, re-check whether the post is still live, and download the evidence
   packet when escalated. A human submits every filing.

A persistent `DRY RUN` badge appears on every screen, and the shell has one
progress indicator: Enroll → Watch → Review → Enforce. There is no login, no
settings, and no other navigation.

## State machine

```text
found ──> confirmed ──> noticed ──> resolved
  │                                  └─> escalated
  └─────> dismissed
```

- Exactly one event is written per transition, including the creation of a case
  in `found`.
- Only `db.create_case` and `db.transition` write states or events.
- Illegal moves raise `ValueError` and become `409 Conflict` at the API.
- `resolved` and `escalated` are terminal. `escalated` means the post survived
  the deadline; it is not a filing.
- Time itself never changes a case. The clock is rebuilt from the `noticed`
  event and displayed; the demo can move it forward only through the explicit
  `timewarp` re-check while `DRY_RUN` is true.

## Deterministic legal rules

Every citation, section number, deadline, and disclaimer lives in one
`CITATIONS` dictionary in `app/legal/rules.py`, each tagged `OK` or `VERIFY`.
The IT Rules 2026 claims (2-hour NCII/deepfake removal, 3-hour other synthetic
removal, and the labelling duty) use the placeholder `Rule [VERIFY]` until a
human checks the source. No rule number is invented.

Deadlines are computed in Python from the case facts. Intimate content, a high
NSFW signal, or a high deepfake signal selects two hours; otherwise the draft
uses three hours. Missing scores never count as high.

Determinism is a safety property, not a style preference. The legal rules are
never prompt instructions. If an optional prose model were added, it could only
rewrite narrative text, never a citation, section number, deadline, or
disclaimer. A wrong model decision is therefore a rejected function call or an
unchanged template — not a wrong filing or an invented law. `integrity_ok`
discards changed citations/disclaimers, and the template remains the fallback.

## Privacy and DPDP handling

- **Consent.** The demo corpus contains only synthetic faces or generated scenes,
  recorded in `DEMO_CONSENT.md`. Real photos require written consent there.
- **Embedding only.** Enrollment keeps a 512-dimensional face embedding in
  SQLite. Selfie images are handled in memory and are not persisted.
- **Purpose limitation.** An embedding is used only to match corpus posts for
  that user. It is not reused for advertising, profiling, or any other purpose.
- **Data minimisation.** Cases store the platform, post URL, match/harm signals,
  state, deadline, and events. The public case API omits `face_score`,
  `fake_score`, `nsfw_score`, and `pdq_hash`.
- **Deletion.** `DELETE /enroll/{user_id}` removes the user, their embedding,
  their cases, and those cases' events.
- **Blur before confirmation.** A case in `found` is served only as a
  server-downscaled, Gaussian-blurred thumbnail. The original is available only
  after confirmation.
- **No sensitive data to an LLM.** No image, face embedding, or enrolled user
  name is ever sent to a language model. There is no remote submission or
  third-party analytics path in this build.
- **Offline demo.** The corpus, images, and SQLite database are local. Model
  weights are fetched once by `scripts/prefetch_models.py`, never at runtime.

## Misuse safeguards

- Confirmation is not a single button. Both answers are required, and any “No”
  dismisses the case with exactly one event.
- The app never files, emails, or posts anything. It produces drafts and packets
  for a human.
- `DRY_RUN` defaults to true. The timewarp endpoint returns `403` when it is
  false. There is no real submission code to enable.
- Detector scores are internal. The UI and case list never display them, so a
  model score cannot be mistaken for the user's decision.
- Citations are displayed with their `VERIFY` status. Generated documents say
  `Generated draft — not legal advice.`
- The evidence packet says `Not filed — a human must submit.`
- Only four screens exist; there is no bulk-upload, scraping, or auto-report
  feature.
- The escalation path points to `cybercrime.gov.in` and the national helpline
  `1930`; it does not contact either automatically.

## The FeedSource seam

`app/feed.py` defines the `FeedSource` protocol and a `LocalCorpusSource` that
reads `app/demo/corpus.json` offline. Consumers only call `feed.posts()`,
`feed.get_post_by_url()`, and `feed.still_live()`. A real platform connector
would implement the same three reads, return absolute image paths, and be
swapped in at `get_source()`. No router, legal rule, or screen needs to change.
`still_live` is always a corpus read in this build; it never touches the
network.

## How it scales

- **Queued scans.** `/scan` is synchronous for the demo. In production, a scan
  job would be queued per user, with per-post results cached by content hash so
  rehearsals and retries are idempotent.
- **Per-platform connectors.** Each platform gets a `FeedSource` implementation
  with its own rate limits, credentials, and normalization. The case and clock
  layers stay platform-agnostic.
- **Storage.** SQLite is enough for one demo laptop. The schema maps directly to
  Postgres, with images in object storage or left at the source.
- **Deadline scheduling.** The `noticed` event is the source of truth. A durable
  scheduler can enqueue a re-check at `due_at`; replay is safe because a case
  can only move forward once.
- **Human review.** Escalated cases already produce a packet with a timeline,
  citations, re-check result, and disclaimer. A review queue can assign those
  packets to people; automation stops at the filing boundary.

## Run

```powershell
python -m pip install -r requirements.txt
python scripts/prefetch_models.py --check
pytest -q
python serve.py
```

`serve.py` checks the local model weights, builds the frontend only if
`web/dist/index.html` is missing, then starts FastAPI. The committed
`web/dist/` means the presentation laptop needs no Node.js. Open
`http://127.0.0.1:8000`.

For the API alone:

```powershell
uvicorn app.main:app --reload
```

`GET /health` returns `{"ok": true, "dry_run": true}` by default. Set
`DRY_RUN=false` only for local configuration checks; there is still no real
filing code.

The demo must run offline against the seeded local corpus. Model weights are
fetched once by `scripts/prefetch_models.py` and never at runtime.

## Layout

```text
app/
  main.py config.py db.py models.py
  face.py cluster.py signals.py feed.py onnx_session.py
  routers/vision.py cases.py
  legal/rules.py notice.py packet.py pdf.py
  legal/templates/notice.html packet.html
  demo/corpus.json images/ enroll/
scripts/prefetch_models.py smoke_deps.py
tests/test_legal.py test_api.py test_enroll.py test_match.py test_cluster.py
web/
  src/App.jsx api.js index.css main.jsx
  src/screens/Enroll.jsx Watch.jsx Review.jsx Enforce.jsx
  dist/                      # committed build; no Node needed on stage
data/netra.db                # created at runtime; not committed
serve.py requirements.txt DEMO_CONSENT.md
```

Ownership: engineer A owns the vision engine, demo corpus, `serve.py`,
`requirements.txt`, and `web/src/screens/Enroll.jsx` plus `Watch.jsx`.
Engineer B owns the API shell, persistence, legal engine, the rest of `web/`,
and the case/legal tests. The current `Enroll` and `Watch` screens are stubs for
A to replace; `Review` and `Enforce` are complete.
