# Parchahi

Parchahi is an enforcement-clock prototype for finding non-consensual or
synthetic images, asking the affected person to confirm them, and drafting the
takedown notice that India's IT Rules are claimed to require.

The detector is only one signal. The product is the clock: a case moves from
`found` to `confirmed`, then `noticed`, then `resolved` or `escalated`, or it is
dismissed. Nothing is filed automatically, and there is no real submission path.

## Current branch

This branch combines both halves of the skeleton:

- **Part 1A:** local vision engine (`face`, `cluster`, `signals`, `feed`),
  placeholder synthetic corpus, model prefetch script, and `serve.py`.
- **Part 1B:** SQLite persistence, strict state machine, deterministic legal
  engine, notice integrity gate, Pydantic models, and `GET /health`.

The real demo corpus is in place: 8 posts, all synthetic faces or generated
scenes, listed in `DEMO_CONSENT.md`. `/scan` against the seeded corpus yields
exactly 2 cases, one of them a repost cluster of 2. The frontend screens are
still pending their owner.

The IT Rules 2026 claims are marked `VERIFY` in `app/legal/rules.py`. They are
not presented as confirmed law, and no rule number is invented. All citations
and the disclaimer live in the single `CITATIONS` dictionary.

## Run

```powershell
python -m pip install -r requirements.txt
python scripts/prefetch_models.py --check
pytest tests/test_legal.py tests/test_api.py -q
python serve.py
```

For the API alone, without model warm-up or frontend checks:

```powershell
uvicorn app.main:app --reload
```

`GET /health` returns `{"ok": true, "dry_run": true}` by default. Set
`DRY_RUN=false` only for local configuration checks; the prototype still has no
real filing code.

The demo must run offline against the seeded local corpus. Model weights are
fetched once by `scripts/prefetch_models.py` and never at runtime.

## Safety boundaries

- No image, face embedding, or enrolled user name is sent to an LLM.
- Legal rules are deterministic Python, never prompt instructions.
- Before confirmation, only a server-side blurred thumbnail is served.
- A case is confirmed only when the user answers `is_me=true` **and**
  `non_consensual=true`; every other answer dismisses it.

## Layout

```text
app/
  main.py config.py db.py models.py
  face.py cluster.py signals.py feed.py onnx_session.py
  routers/vision.py cases.py
  legal/rules.py notice.py packet.py
  legal/templates/notice.html packet.html
  demo/corpus.json images/
scripts/prefetch_models.py smoke_deps.py
tests/test_legal.py test_api.py test_enroll.py test_match.py test_cluster.py
web/                         # frontend pending
data/netra.db                # created at runtime; not committed
serve.py requirements.txt DEMO_CONSENT.md
```
