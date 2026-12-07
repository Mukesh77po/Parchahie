# Parchahi

Parchahi is an enforcement-clock prototype for finding non-consensual or
synthetic images, asking the affected person to confirm them, and drafting the
takedown notice that India's IT Rules are claimed to require.

The detector is only one signal. The product is the clock: a case moves from
`found` to `confirmed`, then `noticed`, then `resolved` or `escalated`, or it is
dismissed. Nothing is filed automatically, and there is no real submission path.

## Status

Parts 1 and 2 are merged: the local vision engine, SQLite state machine, legal
engine, case endpoints, and the vision endpoints all work.

- **Part 1A:** local vision engine (`face`, `cluster`, `signals`, `feed`),
  synthetic corpus, model prefetch script, and `serve.py`.
- **Part 1B:** SQLite persistence, strict state machine, deterministic legal
  engine, notice integrity gate, Pydantic models, and `GET /health`.
- **Part 2A:** enroll/load/scan endpoints and the 8-post synthetic demo corpus.
- **Part 2B:** case endpoints, blurred media, notice and packet PDFs.
- **Part 3A:** the Enroll and Watch screens and the offline end-to-end demo test.

The Enroll and Watch screens live in `web/src/screens/`. The app shell, Review,
and Enforce screens are B's part; until that shell lands, `serve.py` serves the
API only.

The IT Rules 2026 claims are marked `VERIFY` in `app/legal/rules.py`. They are
not presented as confirmed law, and no rule number is invented. All citations
and the disclaimer live in the single `CITATIONS` dictionary.

## Run

Windows PowerShell, from the repository root. Python 3.10+ and Node.js (for the
frontend build) are required.

```powershell
python -m pip install -r requirements.txt

# One time, while online. The runtime never downloads weights.
python scripts/prefetch_models.py
python scripts/prefetch_models.py --check

# Optional but recommended: prove the install works before the demo.
python -m pytest -q

python serve.py
```

Open <http://127.0.0.1:8000>. `serve.py` checks the weights, builds `web/dist`
if it is missing (when `web/package.json` exists), warms up the two local ONNX
models, and then starts uvicorn. After the prefetch, the whole demo runs
offline.

Useful environment variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `DRY_RUN` | `true` | Demo endpoints and timewarp are refused when false |
| `PARCHAHI_HOST` | `127.0.0.1` | Bind address |
| `PARCHAHI_PORT` | `8000` | Port |
| `PARCHAHI_DB_PATH` | `data/netra.db` | SQLite file |

For the API alone, without model warm-up or a frontend build:

```powershell
uvicorn app.main:app --reload
```

`GET /health` returns `{"ok": true, "dry_run": true}` by default. Set
`DRY_RUN=false` only for configuration checks; the prototype still has no real
filing code.

### Frontend without `serve.py`

```powershell
cd web
npm install
npm run build
```

Then start `python serve.py` from the repository root. The two screens owned by
A are `web/src/screens/Enroll.jsx` and `web/src/screens/Watch.jsx`; they use the
names in B's `web/src/api.js` contract (`enrollDemo`, `enroll`, `deleteFacePrint`,
`loadDemo`, `scan`, `listCases`).

## 90-second demo script

Times assume the models were warmed up by `python serve.py`. The exact Enroll
and Watch labels are below; the Review and Enforce copy belongs to B's screens,
so the action is given if a label differs.

| # | Screen | Do this | Expected on screen |
| --- | --- | --- | --- |
| 1 | Enroll | Leave the name as **Ananya Demo** and click **Use demo selfies** | Progress line, then **Originals deleted — 0 photos stored**, a 512-number face print, and **Continue to Watch →** |
| 2 | Enroll | Click **Continue to Watch →** | Watch opens; no face print is re-sent |
| 3 | Watch | Click **Load demo corpus** | **8 posts loaded**, the seeded feed table lists `post-01` … `post-08` with flags |
| 4 | Watch | Click **Run scan** | **Scanning…** badge; the counter climbs to **8 posts checked**; then **Scan complete — 2 cases found.** |
| 5 | Watch | Click **Continue to Review →** | Two cases: one repost cluster of 2 (`post-01` + `post-02`), one single post (`post-03`) |
| 6 | Review | For both cases answer **is_me = yes** and **non_consensual = yes**, then confirm | Both cases move `found → confirmed`; media switches from the blurred thumbnail to the original only now |
| 7 | Review / Enforce | Create the notice for both cases | Draft PDFs; deadlines show **2 hours** (intimate flag), with the IT Rules 2026 line marked **VERIFY** |
| 8 | Enforce | Advance the clock for both cases | `post-01` is still live → **escalated**; `post-03` is down → **resolved** |
| 9 | Enforce | Download the packet for `post-01`, then try `post-03` | `post-01` returns a PDF; `post-03` is refused with **409**, because a resolved case has no packet |

The same flow is asserted, with all sockets blocked, by:

```powershell
python -m pytest tests/test_e2e.py::test_full_offline_demo_under_90_seconds -q -s
```

It prints its own runtime and fails above 90 seconds.

## Credibility is not a feature: honest limits

- **Detection is one signal, and it is imperfect.** The face matcher uses a
  0.30 cosine threshold; the demo faces land at 0.97–0.99 for true matches and
  near 0.00 for others, but real photos, crops, and occlusion can false-positive
  or false-negative. A match never becomes a case until the person confirms it.
- **The corpus is local and tiny.** Eight seeded posts, one story, no platform
  API, no crawling, no real network calls at scan time.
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

## Credits

| Component | Used for | Licence |
| --- | --- | --- |
| [FastAPI](https://fastapi.tiangolo.com/) | HTTP API | MIT |
| [Uvicorn](https://www.uvicorn.org/) | ASGI server | BSD-3-Clause |
| [Pydantic](https://docs.pydantic.dev/) | request/response models | MIT |
| [HTTPX](https://www.python-httpx.org/) | `TestClient` transport | BSD-3-Clause |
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

Models and data:

- **Deepfake detector:** [prithivMLmods/Deep-Fake-Detector-v2-Model](https://huggingface.co/prithivMLmods/Deep-Fake-Detector-v2-Model),
  Apache-2.0, int8 ONNX export by
  [onnx-community](https://huggingface.co/onnx-community/Deep-Fake-Detector-v2-Model-ONNX).
- **Synthetic demo faces:** [bitmind/SyntheticFacesHQ](https://huggingface.co/datasets/bitmind/SyntheticFacesHQ)
  (`tiny-sample.zip`, StyleGAN / Stable Diffusion generations, no real people).
  The dataset card states no explicit licence; the derived images are used for
  this offline demo only. Exact source files are listed in `DEMO_CONSENT.md`.

## Safety boundaries

- No image, face embedding, or enrolled user name is sent to an LLM.
- Legal rules are deterministic Python, never prompt instructions.
- Before confirmation, only a server-side blurred thumbnail is served.
- A case is confirmed only when the user answers `is_me=true` **and**
  `non_consensual=true`; every other answer dismisses it.
- Only `db.create_case` and `db.transition` write a case state or an event;
  every transition writes exactly one event.

## Layout

```text
app/
  main.py config.py db.py models.py
  face.py cluster.py signals.py feed.py onnx_session.py
  routers/vision.py cases.py
  legal/rules.py notice.py packet.py pdf.py
  legal/templates/notice.html packet.html
  demo/corpus.json seed.py enroll/ images/
scripts/prefetch_models.py smoke_deps.py
tests/test_legal.py test_api.py test_enroll.py test_match.py
      test_cluster.py test_e2e.py
web/
  src/api.js            # B
  src/screens/Enroll.jsx  # A
  src/screens/Watch.jsx   # A
  src/...               # shell, Review, Enforce: B
data/netra.db                # created at runtime; not committed
serve.py requirements.txt DEMO_CONSENT.md
```
