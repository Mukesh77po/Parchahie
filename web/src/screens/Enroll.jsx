/**
 * Enroll screen (A-owned, Part 3A).
 *
 * Selfies are read into memory as base64 only long enough to send one request,
 * then dropped. Nothing is written to localStorage, sessionStorage, or the
 * DOM: after enrollment the screen shows a face print, not photos.
 *
 * API contract (B-owned web/src/api.js):
 *   enroll(name, selfiesBase64[]) -> {user_id, photos_stored, embedding_dim}
 *   enrollDemo(name)              -> {user_id, photos_stored, embedding_dim}
 *   deleteFacePrint(userId)       -> {deleted}
 */

import React, { useRef, useState } from 'react';
import { deleteFacePrint, enroll, enrollDemo } from '../api';

const MIN_SELFIES = 3;
const MAX_SELFIES = 5;
const DEMO_NAME = 'Ananya Demo';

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
  wrap: { maxWidth: 760, margin: '0 auto' },
  kicker: {
    color: colors.accent,
    fontSize: 12,
    letterSpacing: '0.14em',
    textTransform: 'uppercase',
    margin: '0 0 10px',
  },
  h1: { fontSize: 32, lineHeight: 1.2, margin: '0 0 12px' },
  lede: { color: colors.muted, fontSize: 16, lineHeight: 1.6, margin: '0 0 28px' },
  card: {
    background: colors.card,
    border: `1px solid ${colors.line}`,
    borderRadius: 14,
    padding: 22,
    marginBottom: 18,
  },
  label: { display: 'block', fontSize: 13, fontWeight: 600, marginBottom: 8 },
  input: {
    width: '100%',
    boxSizing: 'border-box',
    background: '#020617',
    color: colors.text,
    border: `1px solid ${colors.line}`,
    borderRadius: 8,
    padding: '11px 12px',
    fontSize: 15,
    outline: 'none',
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
  filePicker: {
    display: 'inline-block',
    border: `1px dashed ${colors.line}`,
    borderRadius: 8,
    padding: '11px 16px',
    fontSize: 14,
    fontWeight: 600,
    color: colors.accent,
    cursor: 'pointer',
  },
  hint: { color: colors.muted, fontSize: 13, lineHeight: 1.55, margin: '10px 0 0' },
  progressTrack: {
    height: 8,
    background: '#020617',
    border: `1px solid ${colors.line}`,
    borderRadius: 999,
    overflow: 'hidden',
    marginTop: 14,
  },
  progressFill: { height: '100%', background: colors.accent, transition: 'width 200ms ease' },
  progressText: { color: colors.muted, fontSize: 13, marginTop: 8 },
  status: (kind) => ({
    marginTop: 16,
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
  okTitle: { fontSize: 17, fontWeight: 700, marginBottom: 6 },
  list: { margin: '12px 0 0', padding: 0, listStyle: 'none' },
  listItem: {
    color: colors.muted,
    fontSize: 13,
    padding: '4px 0',
    borderBottom: `1px solid ${colors.line}`,
  },
  small: { color: colors.muted, fontSize: 12, lineHeight: 1.55 },
  footer: { marginTop: 18, display: 'flex', gap: 10, flexWrap: 'wrap' },
};

function messageOf(error) {
  if (!error) return 'Something went wrong.';
  return error.message || String(error);
}

function readAsBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = String(reader.result || '');
      const comma = result.indexOf(',');
      resolve(comma >= 0 ? result.slice(comma + 1) : result);
    };
    reader.onerror = () => reject(reader.error || new Error(`Could not read ${file.name}`));
    reader.readAsDataURL(file);
  });
}

export default function Enroll({ userId, setUserId, goTo }) {
  const inputRef = useRef(null);
  const [name, setName] = useState(DEMO_NAME);
  const [files, setFiles] = useState([]);
  const [progress, setProgress] = useState(0);
  const [progressLabel, setProgressLabel] = useState('');
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState(null);
  const [result, setResult] = useState(null);

  const count = files.length;
  const countValid = count >= MIN_SELFIES && count <= MAX_SELFIES;
  const activeUserId = result ? result.user_id : userId || null;
  const canSubmit = !busy && countValid && name.trim().length > 0;

  function applySuccess(body, label) {
    setResult(body);
    setProgress(100);
    setProgressLabel('Done');
    setFiles([]);
    if (inputRef.current) inputRef.current.value = '';
    setStatus({ kind: 'ok', text: label });
    if (typeof setUserId === 'function') setUserId(body.user_id);
  }

  function handleFiles(event) {
    const picked = Array.from(event.target.files || []);
    setFiles(picked);
    setProgress(0);
    setProgressLabel('');
    setResult(null);
    setStatus(null);
    if (picked.length < MIN_SELFIES || picked.length > MAX_SELFIES) {
      setStatus({
        kind: 'error',
        text:
          picked.length < MIN_SELFIES
            ? `Choose ${MIN_SELFIES} to ${MAX_SELFIES} selfies. You picked ${picked.length}.`
            : `Choose at most ${MAX_SELFIES} selfies. You picked ${picked.length}.`,
      });
    }
  }

  async function handleEnroll() {
    if (!canSubmit) return;
    setBusy(true);
    setStatus({ kind: 'info', text: 'Reading the selfies in your browser…' });
    setProgress(4);
    setProgressLabel(`Reading 0 of ${count} selfies`);

    try {
      const selfies = [];
      for (let index = 0; index < files.length; index += 1) {
        // Base64 lives in this local array only until the request ends.
        selfies.push(await readAsBase64(files[index]));
        setProgress(Math.round(((index + 1) / count) * 40));
        setProgressLabel(`Reading ${index + 1} of ${count} selfies`);
      }

      setProgress(55);
      setProgressLabel('Running the face model on this machine');
      const body = await enroll(name.trim(), selfies);
      applySuccess(body, `Enrolled ${name.trim()}. The original selfies are gone.`);
    } catch (error) {
      setProgress(0);
      setProgressLabel('');
      setStatus({ kind: 'error', text: messageOf(error) });
    } finally {
      setBusy(false);
    }
  }

  async function handleDemo() {
    setBusy(true);
    setProgress(55);
    setProgressLabel('Running the face model on this machine');
    setStatus({ kind: 'info', text: 'Enrolling from the bundled demo selfies…' });
    try {
      const body = await enrollDemo(name.trim() || DEMO_NAME);
      applySuccess(body, 'Enrolled from the bundled demo selfies.');
    } catch (error) {
      setProgress(0);
      setProgressLabel('');
      setStatus({ kind: 'error', text: messageOf(error) });
    } finally {
      setBusy(false);
    }
  }

  async function handleDelete() {
    if (!activeUserId) return;
    setBusy(true);
    setStatus({ kind: 'info', text: 'Deleting the face print…' });
    try {
      await deleteFacePrint(activeUserId);
      setResult(null);
      setProgress(0);
      setProgressLabel('');
      setStatus({
        kind: 'ok',
        text: 'Face print deleted. Cases opened for it are gone too.',
      });
      if (typeof setUserId === 'function') setUserId(null);
    } catch (error) {
      setStatus({ kind: 'error', text: messageOf(error) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <main style={s.page}>
      <div style={s.wrap}>
        <p style={s.kicker}>Parchahi · Step 1 of 4</p>
        <h1 style={s.h1}>Enroll your face print</h1>
        <p style={s.lede}>
          Add three to five clear selfies of one person. The face model runs on this
          machine and keeps a 512-number face print. The photos themselves are never
          stored.
        </p>

        <section style={s.card}>
          <label style={s.label} htmlFor="enroll-name">
            Name for this demo
          </label>
          <input
            id="enroll-name"
            style={s.input}
            value={name}
            onChange={(event) => setName(event.target.value)}
            autoComplete="off"
            maxLength={200}
            disabled={busy}
          />

          <div style={{ marginTop: 18 }}>
            <label style={{ ...s.filePicker, ...(busy ? s.buttonDisabled : null) }}>
              Choose 3–5 selfies
              <input
                ref={inputRef}
                type="file"
                accept="image/*"
                multiple
                onChange={handleFiles}
                disabled={busy}
                style={{ display: 'none' }}
              />
            </label>
            <p style={s.hint}>
              {result && count === 0
                ? 'Face print created. Choose files only if you want to replace it.'
                : count === 0
                ? 'No selfies selected. Pick 3 to 5 photos of one face.'
                : `${count} selfie${count === 1 ? '' : 's'} selected` +
                  (countValid ? ' — ready.' : ` — pick ${MIN_SELFIES} to ${MAX_SELFIES}.`)}
            </p>

            {count > 0 ? (
              <ul style={s.list}>
                {files.map((file) => (
                  <li key={file.name + file.size} style={s.listItem}>
                    {file.name} · {Math.max(1, Math.round(file.size / 1024))} KB
                  </li>
                ))}
              </ul>
            ) : null}
          </div>

          {progress > 0 || progressLabel ? (
            <div>
              <div style={s.progressTrack} aria-hidden="true">
                <div style={{ ...s.progressFill, width: `${progress}%` }} />
              </div>
              <div style={s.progressText} aria-live="polite">
                {progressLabel || 'Working…'} {progress > 0 ? `(${progress}%)` : ''}
              </div>
            </div>
          ) : null}

          <div style={{ ...s.row, marginTop: 18 }}>
            <button
              type="button"
              style={{ ...s.primary, ...(canSubmit ? null : s.buttonDisabled) }}
              onClick={handleEnroll}
              disabled={!canSubmit}
            >
              {busy ? 'Working…' : `Create face print from ${count || MIN_SELFIES} selfies`}
            </button>
            <button
              type="button"
              style={{ ...s.button, ...(busy ? s.buttonDisabled : null) }}
              onClick={handleDemo}
              disabled={busy}
            >
              Use demo selfies
            </button>
          </div>

          {status ? (
            <div style={s.status(status.kind)} role={status.kind === 'error' ? 'alert' : 'status'}>
              {status.text}
            </div>
          ) : null}
        </section>

        {result ? (
          <section style={{ ...s.card, borderColor: '#24503f' }}>
            <div style={s.okTitle}>Originals deleted — 0 photos stored</div>
            <p style={{ ...s.lede, margin: '0 0 10px' }}>
              Face print for <strong>{name.trim() || DEMO_NAME}</strong>: one{' '}
              {result.embedding_dim || 512}-number embedding. Photos stored:{' '}
              {result.photos_stored === 0 ? '0' : result.photos_stored}.
            </p>
            <p style={s.small}>
              The selfies existed in memory for one request only. No selfie was written
              to browser storage; the server keeps no image file.
            </p>
            <div style={s.row}>
              <button
                type="button"
                style={{ ...s.button, ...(busy ? s.buttonDisabled : null) }}
                onClick={handleDelete}
                disabled={busy}
              >
                Delete my face print
              </button>
              <button
                type="button"
                style={s.primary}
                onClick={() => typeof goTo === 'function' && goTo('watch')}
              >
                Continue to Watch →
              </button>
            </div>
          </section>
        ) : activeUserId ? (
          <section style={s.card}>
            <p style={{ ...s.lede, margin: '0 0 12px' }}>
              A face print is already stored for this session.
            </p>
            <button
              type="button"
              style={{ ...s.button, ...(busy ? s.buttonDisabled : null) }}
              onClick={handleDelete}
              disabled={busy}
            >
              Delete my face print
            </button>
          </section>
        ) : null}

        <p style={s.small}>
          Photos and face prints are never sent to an LLM. This is a local prototype:
          nothing is filed automatically.
        </p>
      </div>
    </main>
  );
}
