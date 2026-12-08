/**
 * Watch screen (A-owned, Part 3A).
 *
 * Loads the seeded local corpus, lists those 8 posts, then runs one scan against
 * the current face print. The feed below is a display copy of
 * app/demo/corpus.json; the server remains the source of truth for the scan.
 *
 * API contract (B-owned web/src/api.js):
 *   loadDemo(userId) -> {posts_loaded}
 *   scan(userId)     -> {new_cases, scanned}
 * The screen also tolerates B's older Scan shape ({scanned, found}).
 */

import React, { useEffect, useState } from 'react';
import { listCases, loadDemo, onlineCheck, onlineStatus, scan } from '../api';

// Mirrors app/demo/corpus.json. Eight posts, one story.
const DEMO_FEED = [
  { id: 'post-01', platform: 'instagram', postUrl: 'https://example.invalid/p/post-01', intimate: true, label: false, live: true },
  { id: 'post-02', platform: 'x', postUrl: 'https://example.invalid/status/post-02', intimate: true, label: false, live: true },
  { id: 'post-03', platform: 'reddit', postUrl: 'https://example.invalid/r/post-03', intimate: true, label: true, live: false },
  { id: 'post-04', platform: 'instagram', postUrl: 'https://example.invalid/p/post-04', intimate: false, label: false, live: true },
  { id: 'post-05', platform: 'facebook', postUrl: 'https://example.invalid/p/post-05', intimate: true, label: true, live: true },
  { id: 'post-06', platform: 'instagram', postUrl: 'https://example.invalid/p/post-06', intimate: false, label: false, live: true },
  { id: 'post-07', platform: 'x', postUrl: 'https://example.invalid/status/post-07', intimate: false, label: false, live: true },
  { id: 'post-08', platform: 'reddit', postUrl: 'https://example.invalid/r/post-08', intimate: false, label: false, live: true },
];

const colors = {
  bg: '#020617',
  card: 'rgba(15, 23, 42, 0.6)',
  line: '#1e293b',
  text: '#e2e8f0',
  muted: '#94a3b8',
  accent: '#2dd4bf',
  ok: '#6ee7b7',
  warn: '#fcd34d',
  error: '#fda4af',
};

const s = {
  page: {
    background: 'transparent',
    color: colors.text,
    padding: '0 0 48px',
  },
  wrap: { maxWidth: 900, margin: '0 auto' },
  kicker: {
    color: colors.accent,
    fontSize: 12,
    letterSpacing: '0.14em',
    textTransform: 'uppercase',
    margin: '0 0 10px',
  },
  h1: { fontSize: 32, lineHeight: 1.2, margin: '0 0 12px' },
  lede: { color: colors.muted, fontSize: 16, lineHeight: 1.6, margin: '0 0 24px' },
  card: {
    background: colors.card,
    border: `1px solid ${colors.line}`,
    borderRadius: 14,
    padding: 22,
    marginBottom: 18,
  },
  row: { display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' },
  button: {
    appearance: 'none',
    border: `1px solid ${colors.line}`,
    background: 'rgba(30, 41, 59, 0.6)',
    color: colors.text,
    borderRadius: 8,
    padding: '11px 16px',
    fontSize: 14,
    fontWeight: 600,
    cursor: 'pointer',
  },
  primary: {
    appearance: 'none',
    border: '1px solid #0d9488',
    background: '#14b8a6',
    color: '#04231f',
    borderRadius: 8,
    padding: '11px 18px',
    fontSize: 14,
    fontWeight: 700,
    cursor: 'pointer',
  },
  buttonDisabled: { opacity: 0.45, cursor: 'not-allowed' },
  table: { width: '100%', borderCollapse: 'collapse', fontSize: 13 },
  th: {
    textAlign: 'left',
    color: colors.muted,
    fontWeight: 600,
    padding: '8px 10px',
    borderBottom: `1px solid ${colors.line}`,
    whiteSpace: 'nowrap',
  },
  td: {
    padding: '9px 10px',
    borderBottom: `1px solid ${colors.line}`,
    verticalAlign: 'top',
  },
  url: { color: colors.muted, fontSize: 12, wordBreak: 'break-all' },
  flag: {
    display: 'inline-block',
    borderRadius: 999,
    padding: '1px 8px',
    fontSize: 11,
    border: `1px solid ${colors.line}`,
    color: colors.muted,
    marginRight: 4,
  },
  flagOn: { borderColor: '#4b3b1c', color: colors.warn },
  statusText: { color: colors.muted, fontSize: 12, whiteSpace: 'nowrap' },
  counter: {
    display: 'flex',
    alignItems: 'baseline',
    gap: 10,
    marginTop: 14,
    flexWrap: 'wrap',
  },
  bigNumber: { fontSize: 30, fontWeight: 800, lineHeight: 1 },
  bigLabel: { color: colors.muted, fontSize: 14 },
  pulse: {
    display: 'inline-block',
    width: 8,
    height: 8,
    borderRadius: 999,
    background: colors.warn,
    marginRight: 8,
    boxShadow: '0 0 0 4px rgba(255, 207, 112, 0.15)',
  },
  status: (kind) => ({
    marginTop: 14,
    borderRadius: 10,
    padding: '12px 14px',
    fontSize: 14,
    lineHeight: 1.5,
    border: `1px solid ${
      kind === 'error' ? '#5b2b2b' : kind === 'ok' ? '#24503f' : colors.line
    }`,
    background: kind === 'error' ? '#2a1717' : kind === 'ok' ? '#12251d' : '#171c23',
    color: kind === 'error' ? colors.error : kind === 'ok' ? colors.ok : colors.text,
  }),
  small: { color: colors.muted, fontSize: 12, lineHeight: 1.55 },
  onlineBox: {
    marginTop: 8,
    background: colors.card,
    border: `1px solid ${colors.line}`,
    borderRadius: 14,
    padding: '14px 18px',
  },
  onlineSummary: {
    cursor: 'pointer',
    fontSize: 16,
    fontWeight: 700,
    color: colors.text,
  },
  onlineConsent: {
    color: colors.warn,
    fontSize: 13,
    lineHeight: 1.65,
    margin: '14px 0',
    borderLeft: `3px solid ${colors.warn}`,
    paddingLeft: 12,
  },
  onlineField: {
    display: 'block',
    marginBottom: 12,
    color: colors.muted,
    fontSize: 13,
    lineHeight: 1.5,
  },
  onlineCheckRow: {
    display: 'flex',
    gap: 9,
    alignItems: 'flex-start',
    margin: '4px 0 14px',
    color: colors.text,
    fontSize: 13,
    lineHeight: 1.5,
  },
  onlineResults: { listStyle: 'none', padding: 0, margin: '10px 0' },
  onlineResult: {
    borderTop: `1px solid ${colors.line}`,
    padding: '10px 0',
  },
  onlineLink: {
    color: colors.accent,
    fontSize: 13,
    wordBreak: 'break-all',
  },
};

function messageOf(error) {
  if (!error) return 'Something went wrong.';
  return error.message || String(error);
}

const ONLINE_CONSENT_TEXT =
  'This photo will be sent to Google for reverse image search. Only check a ' +
  'photo of yourself, or of someone who is present and has agreed.';

function fileToBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const value = String(reader.result || '');
      const comma = value.indexOf(',');
      resolve(comma >= 0 ? value.slice(comma + 1) : value);
    };
    reader.onerror = () => reject(reader.error || new Error('Could not read the photo.'));
    reader.readAsDataURL(file);
  });
}

/**
 * Optional online reverse-image check. Renders nothing unless the server says
 * ONLINE_CHECK=true. The consent text appears before the photo picker, and the
 * photo is read into memory only; the panel never writes it to storage.
 */
function OnlineCheckPanel() {
  const [status, setStatus] = useState(null);
  const [subjectLabel, setSubjectLabel] = useState('');
  const [consent, setConsent] = useState(false);
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);

  useEffect(() => {
    let alive = true;
    onlineStatus()
      .then((body) => {
        if (alive) setStatus(body || null);
      })
      .catch(() => {
        // If the probe fails, hide the panel: optional means optional.
        if (alive) setStatus(null);
      });
    return () => {
      alive = false;
    };
  }, []);

  if (!status || status.enabled !== true) return null;

  const configured = status.configured === true;
  const ready =
    configured &&
    consent &&
    subjectLabel.trim().length > 0 &&
    file !== null &&
    !busy;
  const results = result && Array.isArray(result.results) ? result.results : [];

  async function submit(event) {
    event.preventDefault();
    if (!ready) return;
    setBusy(true);
    setError('');
    setResult(null);
    try {
      const photo = await fileToBase64(file);
      const body = await onlineCheck(subjectLabel.trim(), true, photo);
      setResult(body);
    } catch (failure) {
      setError(messageOf(failure));
    } finally {
      setBusy(false);
    }
  }

  return (
    <details style={s.onlineBox}>
      <summary style={s.onlineSummary}>
        Online Check (optional, needs internet)
      </summary>

      <p style={s.onlineConsent}>{ONLINE_CONSENT_TEXT}</p>

      {!configured ? (
        <div style={s.status('error')} role="alert">
          Online check is enabled, but the server has no GOOGLE_VISION_API_KEY.
          Nothing will be sent.
        </div>
      ) : null}

      <form onSubmit={submit}>
        <label style={s.onlineCheckRow}>
          <input
            type="checkbox"
            checked={consent}
            onChange={(event) => setConsent(event.target.checked)}
          />
          <span>I have consent to check this photo.</span>
        </label>

        <label style={s.onlineField}>
          Whose photo is this? (name or nickname)
          <input
            type="text"
            value={subjectLabel}
            onChange={(event) => setSubjectLabel(event.target.value)}
            maxLength={200}
            style={{ ...s.input, marginTop: 6 }}
            placeholder="e.g. Ananya Demo"
          />
        </label>

        <label style={s.onlineField}>
          Photo of one person
          <input
            type="file"
            accept="image/png,image/jpeg,image/webp"
            onChange={(event) => {
              const chosen =
                event.target.files && event.target.files[0]
                  ? event.target.files[0]
                  : null;
              setFile(chosen);
              setResult(null);
              setError('');
            }}
            style={{ display: 'block', marginTop: 6 }}
          />
        </label>

        <button
          type="submit"
          style={{ ...s.primary, ...(ready ? null : s.buttonDisabled) }}
          disabled={!ready}
        >
          {busy ? 'Checking…' : 'Check this photo'}
        </button>
      </form>

      {error ? (
        <div style={s.status('error')} role="alert">
          {error}
        </div>
      ) : null}

      {result ? (
        <div style={{ marginTop: 14 }} aria-live="polite">
          <p style={{ ...s.small, color: colors.text }}>
            {results.length === 0
              ? 'No matching pages were returned.'
              : `This photo appears on ${results.length} page${
                  results.length === 1 ? '' : 's'
                }:`}
          </p>

          {results.length > 0 ? (
            <ul style={s.onlineResults}>
              {results.map((item) => (
                <li key={item.url} style={s.onlineResult}>
                  <a
                    href={item.url}
                    target="_blank"
                    rel="noreferrer noopener"
                    style={s.onlineLink}
                  >
                    {item.url}
                  </a>
                  <div style={s.small}>
                    {item.domain} · {item.platform_guess}
                    {' · '}
                    {item.possible_account
                      ? `possible account ${item.possible_account} (${item.possible_account_label})`
                      : 'no clear account in the URL'}
                  </div>
                </li>
              ))}
            </ul>
          ) : null}

          <p style={s.small}>{result.disclaimer}</p>
          <p style={s.small}>
            Checked {new Date(result.checked_at).toLocaleString()}. These are
            page URLs only; nothing was fetched or verified.
          </p>
        </div>
      ) : null}
    </details>
  );
}

export default function Watch({ userId, goTo, setCases, refreshCases }) {
  const [loaded, setLoaded] = useState(0);
  const [loading, setLoading] = useState(false);
  const [scanning, setScanning] = useState(false);
  const [checked, setChecked] = useState(0);
  const [newCases, setNewCases] = useState(null);
  const [openCases, setOpenCases] = useState(null);
  const [error, setError] = useState('');

  const scanComplete = newCases !== null;

  // Cosmetic progress while the single scan request is in flight. The final
  // count always comes from the server's `scanned` value.
  useEffect(() => {
    if (!scanning) return undefined;
    const timer = setInterval(() => {
      setChecked((current) =>
        current < DEMO_FEED.length - 1 ? current + 1 : current,
      );
    }, 350);
    return () => clearInterval(timer);
  }, [scanning]);

  async function handleLoad() {
    if (!userId) return;
    setLoading(true);
    setError('');
    setNewCases(null);
    setOpenCases(null);
    setChecked(0);
    try {
      const body = await loadDemo(userId);
      setLoaded(Number(body && body.posts_loaded) || DEMO_FEED.length);
    } catch (failure) {
      setError(messageOf(failure));
    } finally {
      setLoading(false);
    }
  }

  async function handleScan() {
    if (!userId || !loaded) return;
    setScanning(true);
    setError('');
    setChecked(0);
    setNewCases(null);
    setOpenCases(null);
    try {
      const body = await scan(userId);
      const scanned = Number(body && body.scanned);
      setChecked(Number.isFinite(scanned) && scanned > 0 ? scanned : DEMO_FEED.length);
      const found = Number(body && (body.new_cases ?? body.found)) || 0;
      setNewCases(found);

      // A second scan finds no *new* cases, but the earlier ones still exist.
      // refreshCases also updates the shell, so Review sees the new list.
      let total = found;
      try {
        const rows =
          typeof refreshCases === 'function'
            ? await refreshCases(userId)
            : await listCases(userId);
        if (Array.isArray(rows)) {
          total = rows.length;
          if (typeof setCases === 'function') setCases(rows);
        }
      } catch (ignored) {
        total = found;
      }
      setOpenCases(total);
    } catch (failure) {
      setChecked(0);
      setError(messageOf(failure));
    } finally {
      setScanning(false);
    }
  }

  function rowStatus(index) {
    if (scanning) return index < checked ? 'checked' : 'queued';
    if (scanComplete) return 'checked';
    if (loaded) return 'loaded';
    return 'not loaded';
  }

  if (!userId) {
    return (
      <main style={s.page}>
        <div style={s.wrap}>
          <p style={s.kicker}>Parchahi · Step 2 of 4</p>
          <h1 style={s.h1}>Watch</h1>
          <p style={s.lede}>
            A face print is needed before the corpus can be checked. Enroll first —
            it takes three selfies and a few seconds.
          </p>
          <button
            type="button"
            style={s.primary}
            onClick={() => typeof goTo === 'function' && goTo('enroll')}
          >
            Go to Enroll
          </button>
        </div>
      </main>
    );
  }

  return (
    <main style={s.page}>
      <div style={s.wrap}>
        <p style={s.kicker}>Parchahi · Step 2 of 4</p>
        <h1 style={s.h1}>Watch</h1>
        <p style={s.lede}>
          Load the seeded eight-post corpus, check it against the stored face print,
          then continue to Review. Everything runs on this machine.
        </p>

        <section style={s.card}>
          <div style={s.row}>
            <button
              type="button"
              style={{ ...s.button, ...(loading || scanning ? s.buttonDisabled : null) }}
              onClick={handleLoad}
              disabled={loading || scanning}
            >
              {loading ? 'Loading…' : 'Load demo corpus'}
            </button>
            <button
              type="button"
              style={{
                ...s.primary,
                ...(!loaded || scanning ? s.buttonDisabled : null),
              }}
              onClick={handleScan}
              disabled={!loaded || scanning}
            >
              {scanning ? 'Scanning…' : scanComplete ? 'Run scan again' : 'Run scan'}
            </button>
          </div>

          {error ? (
            <div style={s.status('error')} role="alert">
              {error}
            </div>
          ) : null}

          <div style={s.counter} aria-live="polite">
            <span style={s.bigNumber}>{checked}</span>
            <span style={s.bigLabel}>posts checked</span>
            {scanning ? (
              <span style={{ ...s.statusText, color: colors.warn }}>
                <span style={s.pulse} aria-hidden="true" />
                scanning — the local model checks every post
              </span>
            ) : null}
            {!scanning && !scanComplete && loaded ? (
              <span style={s.statusText}>{loaded} posts loaded, not scanned yet</span>
            ) : null}
          </div>

          {scanComplete ? (
            <div style={s.status('ok')}>
              {newCases > 0
                ? `Scan complete — ${newCases} case${newCases === 1 ? '' : 's'} found.`
                : openCases > 0
                ? `Scan complete — no new cases. ${openCases} case${openCases === 1 ? '' : 's'} already open.`
                : 'Scan complete — nothing matched the stored face print.'}{' '}
              {openCases > 0
                ? 'The affected person confirms each case in Review before anything moves.'
                : ''}
            </div>
          ) : null}

          {scanComplete && openCases > 0 ? (
            <div style={{ ...s.row, marginTop: 14 }}>
              <button
                type="button"
                style={s.primary}
                onClick={() => typeof goTo === 'function' && goTo('review')}
              >
                Continue to Review →
              </button>
            </div>
          ) : null}

          <p style={s.small}>
            Detection is one signal only. A match is not a case until you confirm it.
          </p>
        </section>

        <section style={s.card}>
          <h2 style={{ fontSize: 18, margin: '0 0 4px' }}>Seeded feed</h2>
          <p style={{ ...s.small, marginTop: 0 }}>
            Eight demo posts. The list is a display copy of the local corpus.
          </p>
          <table style={s.table}>
            <thead>
              <tr>
                <th style={s.th}>Post</th>
                <th style={s.th}>Platform</th>
                <th style={s.th}>URL</th>
                <th style={s.th}>Flags</th>
                <th style={s.th}>Status</th>
              </tr>
            </thead>
            <tbody>
              {DEMO_FEED.map((post, index) => (
                <tr key={post.id}>
                  <td style={s.td}>{post.id}</td>
                  <td style={s.td}>{post.platform}</td>
                  <td style={{ ...s.td, ...s.url }}>{post.postUrl}</td>
                  <td style={s.td}>
                    {post.intimate ? (
                      <span style={{ ...s.flag, ...s.flagOn }}>intimate</span>
                    ) : (
                      <span style={s.flag}>not intimate</span>
                    )}
                    <span style={post.label ? { ...s.flag, ...s.flagOn } : s.flag}>
                      {post.label ? 'label present' : 'no label'}
                    </span>
                    <span style={post.live ? s.flag : { ...s.flag, ...s.flagOn }}>
                      {post.live ? 'live' : 'down'}
                    </span>
                  </td>
                  <td style={{ ...s.td, ...s.statusText }}>{rowStatus(index)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>

        <p style={s.small}>
          Nothing leaves this machine during the scan: no photos, no face print, no name.
        </p>

        <OnlineCheckPanel />
      </div>
    </main>
  );
}
