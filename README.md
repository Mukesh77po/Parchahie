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
4. **Enforce** — read the draft notice in place (a fixed template, with an
   optional name), create the PDF, start the claimed deadline, watch the
   countdown, re-check whether the post is still live, and download the evidence
   packet when escalated. A human submits every filing.

A persistent `DRY RUN` badge appears on every screen, and the shell has one
progress indicator: Enroll → Watch → Review → Enforce. There is no login, no
settings, and no other navigation. An **Online check** block sits last in the
Enroll card, directly under the selfie uploader, and expands in place; it is
only functional when the server enables it, and it is not a fifth screen.

## Interface

The four screens sit on one printed sheet: a warm paper background, a single
hairline card, and a four-dot progress rule across the top. Headlines use
Bodoni Moda, body copy uses Outfit, and technical labels use the system
monospace. The palette stays quiet — ink, paper, and one ice-blue highlight —
so the server-blurred photo and the amber/red case states carry the attention.

Both fonts are bundled in `web/src/assets/fonts/` under the SIL Open Font
License, so the build and the demo never fetch a font or icon CDN. The layout
is responsive: two columns on a wide screen, one column on a laptop or phone.

The demo opens on a quiet landing page: a slowly drifting engraved burst behind
the title, then **Get started** or **See how it works in 30 seconds**. The
walkthrough is a short, skippable film in a dialog — a four-step timeline
(Enroll, Watch, Review, Enforce), an animated stage per step, and Play,
Restart, a scrubber, and keyboard controls (Space, arrow keys, Escape). It is a
demo aid, not a fifth screen: closing it leaves the four screens and their API
calls untouched. All motion respects `prefers-reduced-motion`.

## 90-second demo script

Times assume the two ONNX models were warmed up by `python serve.py`. The
buttons below are the labels on screen.

| # | Screen | Do this | Expected on screen |
| --- | --- | --- | --- |
| 1 | Enroll | Leave the name as **Ananya Demo** and click **Use demo selfies** | Progress line, then **Originals deleted — 0 photos stored**, a 512-number face print, and **Continue to Watch →** |
| 2 | Enroll | Click **Continue to Watch →** | Watch opens; no selfie or face print is re-sent |
| 3 | Watch | Click **Load demo corpus** | **8 posts loaded**, and the seeded feed table lists `post-01` … `post-08` |
| 4 | Watch | Click **Run scan** | **Scanning…** badge; the counter climbs to **8 posts checked**; then **Scan complete — 2 cases found.** |
| 5 | Watch | Click **Continue to Review →** | Two cases: one repost cluster of 2 (`post-01` + `post-02`), one single post (`post-03`) |
| 6 | Review | In each case answer **Yes** to **This is me** and **Yes** to **Not consensual**, then click **Confirm and continue** | Both cases become `confirmed`; only now does the original replace the blurred thumbnail |
| 7 | Enforce | Read the **Draft notice** card, type a name if you want one printed, then for both cases click **Create notice & start clock** | The draft is addressed to the platform's Grievance Officer and cites Section 79(3) IT Act 2000, Section 66E, cybercrime.gov.in and 1930; it is marked **DRAFT**, cites **Rule [VERIFY]** for IT Rules 2026, and requests removal within **2 hours** |
| 8 | Enforce | For both cases click **Skip the 2-hour wait** | `post-01` is still live → **escalated**; `post-03` is down → **resolved** |
| 9 | Enforce | Click **Download packet** on `post-01`, then look at `post-03` | `post-01` downloads a PDF; `post-03` shows a disabled **Download packet** button and **No packet is needed**, because a resolved case has no packet |

The same flow is asserted, with every socket blocked, by:

```powershell
python -m pytest tests/test_e2e.py::test_full_offline_demo_under_90_seconds -q -s
```

It prints its own runtime and fails above 90 seconds.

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
- **The online check is opt-in and memory-only.** Only when `ONLINE_CHECK=true`
  and the person ticks consent is one photo sent to Google Cloud Vision. It is
  not stored; the audit row keeps only a label, timestamp, result count, and
  provider. With the flag false (the default), no online route can touch a
  photo.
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

Windows PowerShell, from the repository root. Python 3.10+ is required. Node.js
is only needed if you rebuild the frontend; the committed `web/dist/` means the
demo laptop does not need it.

```powershell
python -m pip install -r requirements.txt

# One time, while online. The runtime never downloads weights.
python scripts/prefetch_models.py
python scripts/prefetch_models.py --check

# Optional but recommended: prove the install works before the demo.
python -m pytest -q

python serve.py
```

`serve.py` checks the local model weights, builds the frontend if
`web/dist/index.html` is missing and `web/package.json` exists, warms up the two
ONNX models, then starts FastAPI. Open <http://127.0.0.1:8000>. After the
prefetch, the whole demo runs offline.

Useful environment variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `DRY_RUN` | `true` | Demo endpoints and timewarp are refused when false |
| `ONLINE_CHECK` | `false` | Optional online reverse-image panel; off means checks return 403 |
| `ONLINE_PROVIDER` | `google_vision` | `google_vision` (bytes + URL), `serpapi_google_lens` or `openwebninja` (URL only) |
| `GOOGLE_VISION_API_KEY` | unset | Key for Google Cloud Vision, only read when `ONLINE_CHECK=true` |
| `SERPAPI_API_KEY` | unset | Key for SerpApi's Google Lens engine (URL-only provider) |
| `OPENWEBNINJA_API_KEY` | unset | Key for OpenWeb Ninja Reverse Image Search (URL-only provider) |
| `PARCHAHI_HOST` | `127.0.0.1` | Bind address |
| `PARCHAHI_PORT` | `8000` | Port |
| `PARCHAHI_DB_PATH` | `data/netra.db` | SQLite file |

For the API alone, without model warm-up or a frontend build:

```powershell
uvicorn app.main:app --reload
```

`GET /health` returns `{"ok": true, "dry_run": true}` by default. Set
`DRY_RUN=false` only for local configuration checks; there is still no real
filing code.

### Rebuilding the frontend

Only when the screens change:

```powershell
cd web
npm install
npm run build
```

Then commit the regenerated `web/dist/` and start `python serve.py` from the
repository root.

## Optional online check (off by default)

The offline demo never uses the network. A separate, opt-in block that sits
last in the **Enroll** card, directly under the selfie uploader, can ask **one
official reverse-image API** whether an image appears elsewhere. It expands in
place so the results stay next to the photos. It is deliberately narrow:

- **Off unless enabled.** `ONLINE_CHECK` defaults to `false`. While false, the
  block is still visible, but it opens in a disabled state (“Online check is
  off. Set ONLINE_CHECK=1 and an API key to enable it.”) and
  `POST /online/check` returns `403`. The status probe is the one online route
  that stays readable while disabled, because the UI needs it to explain the
  state.
- **Two input modes when supported.** The panel always starts with **Image
  URL**. **Upload photo** appears only when the active provider accepts image
  bytes; URL-only providers show no upload option at all, and the server still
  rejects `photo` with `400 upload not supported by this provider`.
- **Consent first.** The panel shows, before either input: “This image will be
  sent to a third-party search API. Only check an image of yourself, or of
  someone who is present and has agreed.” The checkbox (“They agreed / this is
  me”) and a subject label (name or nickname) are both required; the server
  re-checks both.
- **One person per uploaded check.** An uploaded photo is decoded in memory and
  the local face model must find exactly one face. Zero or several faces return
  `400`. At most one of `image_url` and `photo` may be sent; both or neither is
  `400`.
- **Public URLs only.** `image_url` must be `http`/`https` and a public host.
  Localhost, private and link-local IP literals, credentials in the URL, and
  `file:` or other schemes are rejected. The server never fetches the URL: it
  only passes the string to the provider, and results are never previewed.
- **One official provider, no scraping.** Set `ONLINE_PROVIDER` to
  `google_vision` (default), `serpapi_google_lens`, or `openwebninja`. Google
  Vision takes bytes and public URLs; the other two are URL-only. Each provider
  reads its own key (`GOOGLE_VISION_API_KEY`, `SERPAPI_API_KEY`,
  `OPENWEBNINJA_API_KEY`). There is no login, no headless browser, no page
  fetch, and no scraping fallback.
- **URL-only interpretation.** For every page URL the API returns the domain, a
  `platform_guess` from the hostname, and a `possible_account` parsed from the
  path only when the pattern is clear. The account guess is always labelled
  `unverified, from URL only`. Result URLs are not fetched.
- **Honest wording.** The response says a visually similar image *appears on* a
  page. It never says who uploaded it, and an empty list never means the image
  is not online.
- **Bounded and audited.** At most 5 checks per process per rolling hour, with
  no batch endpoint. Each completed check writes one row to `online_checks`
  (`subject_label`, `consent_at`, `result_count`, `provider`) with no image,
  embedding, or URL. It never creates a case or an event.
- **In memory only.** An uploaded photo and any face work stay in memory.
  Nothing is written to disk, no embedding is stored, and no image or embedding
  is sent to an LLM.

Enable it for a local session only:

```powershell
$env:ONLINE_CHECK = "true"
$env:GOOGLE_VISION_API_KEY = "<your-key>"       # or the key for another provider
# $env:ONLINE_PROVIDER = "serpapi_google_lens"  # optional, URL-only
python serve.py
```

`GET /online/status` returns `enabled`, `configured`, `provider`, and
`supports_upload` so the panel knows which tab to offer. Unset the variables to
return to the fully offline demo. The tests mock the provider and never call a
real API.

## Honest limits

- **Detection is one signal, and it is imperfect.** The face matcher uses a
  0.30 cosine threshold; the demo faces land at 0.97–0.99 for true matches and
  near 0.00 for others, but real photos, crops, and occlusion can false-positive
  or false-negative. A match never becomes a case until the person confirms it.
- **The corpus is local and tiny.** Eight seeded posts, one story, no platform
  API, no crawling, and no network calls at scan time.
- **Enrollment assumes clean selfies.** Three to five clear, front-facing
  photos of one person. Mixed-person sets are rejected; photos without a
  detectable face are rejected with a reason.
- **The demo faces are synthetic.** There are no real people's photos in the
  repository. Provenance is recorded per file in `DEMO_CONSENT.md`.
- **The deepfake score is a quantised ViT classifier**, not proof. There is no
  NSFW model in this build, so `nsfw_score` is always `None`.
- **The legal packet is a draft, not legal advice.** Only the IT Act sections
  are marked `OK`; every IT Rules 2026 deadline and the labelling duty are
  marked `VERIFY` until checked against the official gazette. No rule number is
  invented.
- **InsightFace model weights are non-commercial research only.** The code is
  MIT, but the `buffalo_l` pretrained pack must not be used commercially
  without a licence from InsightFace. This repository is a hackathon prototype.
- **Nothing is filed.** `DRY_RUN` defaults to true, timewarp reads the corpus
  flag, and there is no submission transport anywhere in the code.
- **Online results are not proof.** The optional Google check lists pages where
  a visually similar image appears. It cannot identify the uploader, may miss
  pages, and a URL-only account guess can be wrong. The feature is off by
  default, limited to five checks per process per hour, and never scrapes.

## Credits

| Component | Used for | Licence |
| --- | --- | --- |
| [FastAPI](https://fastapi.tiangolo.com/) | HTTP API | MIT |
| [Uvicorn](https://www.uvicorn.org/) | ASGI server | BSD-3-Clause |
| [Pydantic](https://docs.pydantic.dev/) | request/response models | MIT |
| [HTTPX](https://www.python-httpx.org/) | `TestClient` transport | BSD-3-Clause |
| [requests](https://requests.readthedocs.io/) | optional Vision HTTPS call | Apache-2.0 |
| [python-multipart](https://github.com/Kludex/python-multipart) | form parsing support | Apache-2.0 |
| [Pillow](https://python-pillow.org/) | image decode, thumbnails, blur | HPND (MIT-CMU) |
| [NumPy](https://numpy.org/) | embedding math | BSD-3-Clause |
| [OpenCV](https://opencv.org/) | image handling via InsightFace | Apache-2.0 |
| [InsightFace](https://github.com/deepinsight/insightface) | face detection + 512-d recognition (`buffalo_l`) | MIT code; model pack non-commercial |
| [ONNX](https://onnx.ai/) | model format | Apache-2.0 |
| [ONNX Runtime](https://onnxruntime.ai/) | local CPU inference | MIT |
| [scikit-image](https://scikit-image.org/) | image utilities | BSD-3-Clause |
| [pdqhash](https://github.com/faustomorales/pdqhash) | 256-bit perceptual hash | MIT |
| [ImageHash](https://github.com/JohannesBuchner/imagehash) | pHash fallback (8/64) | BSD-2-Clause |
| [PyWavelets](https://pywavelets.readthedocs.io/) | pHash dependency | MIT |
| [c2pa-python](https://github.com/contentauth/c2pa-python) | Content Credentials probe | MIT OR Apache-2.0 |
| [ReportLab](https://www.reportlab.com/) | notice and packet PDFs | BSD-3-Clause |
| [pytest](https://pytest.org/) | tests | MIT |
| [React](https://react.dev/) | screens | MIT |
| [Vite](https://vite.dev/) | frontend build | MIT |
| [Tailwind CSS](https://tailwindcss.com/) | shell styling | MIT |
| [Bodoni Moda](https://fonts.google.com/specimen/Bodoni+Moda) | display type | SIL OFL 1.1 |
| [Outfit](https://fonts.google.com/specimen/Outfit) | body type | SIL OFL 1.1 |

Models and data:

- **Deepfake detector:** [prithivMLmods/Deep-Fake-Detector-v2-Model](https://huggingface.co/prithivMLmods/Deep-Fake-Detector-v2-Model),
  Apache-2.0, int8 ONNX export by
  [onnx-community](https://huggingface.co/onnx-community/Deep-Fake-Detector-v2-Model-ONNX).
- **Synthetic demo faces:** [bitmind/SyntheticFacesHQ](https://huggingface.co/datasets/bitmind/SyntheticFacesHQ)
  (`tiny-sample.zip`, StyleGAN / Stable Diffusion generations, no real people).
  The dataset card states no explicit licence; the derived images are used for
  this offline demo only. Exact source files are listed in `DEMO_CONSENT.md`.
- **Optional online provider:** [Google Cloud Vision Web Detection](https://cloud.google.com/vision/docs/detecting-web).
  Used only when `ONLINE_CHECK=true` with a `GOOGLE_VISION_API_KEY`, and subject
  to Google Cloud terms and pricing. The app sends one image per consented
  check and does not fetch the returned pages.

## Layout

```text
app/
  main.py config.py db.py models.py
  face.py cluster.py signals.py feed.py onnx_session.py online_check.py
  routers/vision.py cases.py online.py
  legal/rules.py notice.py packet.py pdf.py
  legal/templates/notice.html packet.html
  demo/corpus.json seed.py enroll/ images/
scripts/prefetch_models.py smoke_deps.py
tests/test_legal.py test_api.py test_enroll.py test_match.py
      test_cluster.py test_e2e.py test_online.py
web/
  src/App.jsx api.js index.css main.jsx
  src/assets/fonts/         # bundled Bodoni Moda + Outfit, SIL OFL
  src/screens/Enroll.jsx Watch.jsx Review.jsx Enforce.jsx
  dist/                      # committed build; no Node needed on stage
data/netra.db                # created at runtime; not committed
serve.py requirements.txt DEMO_CONSENT.md
```

Ownership: engineer A owns the vision engine, demo corpus, `serve.py`,
`requirements.txt`, and `web/src/screens/Enroll.jsx` plus `Watch.jsx`.
Engineer B owns the API shell, persistence, legal engine, the rest of `web/`,
and the case/legal tests. `Review` and `Enforce` are complete, and the Enroll
and Watch screens are the real ones described above.
