/**
 * Enroll screen.
 *
 * Selfies are read into memory as base64 only long enough to send one request,
 * then dropped. Nothing is written to localStorage, sessionStorage, or the
 * DOM: after enrollment the screen shows a face print, not photos.
 *
 * API contract (web/src/api.js):
 *   enroll(name, selfiesBase64[]) -> {user_id, photos_stored, embedding_dim}
 *   enrollDemo(name)              -> {user_id, photos_stored, embedding_dim}
 *   deleteFacePrint(userId)       -> {deleted}
 */

import React, { useRef, useState } from 'react';
import { deleteFacePrint, enroll, enrollDemo } from '../api';
import OnlineCheck from '../components/OnlineCheck';

const MIN_SELFIES = 3;
const MAX_SELFIES = 5;
const DEMO_NAME = 'Ananya Demo';

// Deterministic bar heights stand in for the 512-number print. No data here.
const PRINT_BARS = [
  38, 64, 22, 74, 48, 88, 30, 58, 92, 44, 68, 26, 80, 54, 34, 72, 46, 96, 28,
  62, 40, 84, 52, 24, 76, 36, 90, 42, 66, 32, 78, 50, 20, 70, 56, 86, 30, 60,
  94, 38, 74, 48, 82, 26, 68, 44, 88, 34, 58, 72, 24, 80, 40, 92, 52, 64, 28,
  76, 46, 84, 36, 70, 54, 22, 86, 42, 78, 32, 66, 50, 90, 28, 74, 44, 82, 38,
  60, 94, 34, 68, 48, 80, 26, 72, 56, 88, 40, 64, 30, 84, 52, 76, 36, 70, 46,
];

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

function UploadIcon() {
  return (
    <svg
      width="26"
      height="26"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.4"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M12 16V4" />
      <path d="m7 9 5-5 5 5" />
      <path d="M4 15v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3" />
    </svg>
  );
}

function ArrowIcon() {
  return (
    <svg
      width="22"
      height="22"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.3"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M4 12h16" />
      <path d="m14 6 6 6-6 6" />
    </svg>
  );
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

  const statusClass =
    status?.kind === 'error'
      ? 'alert alert-error'
      : status?.kind === 'ok'
        ? 'alert alert-ok'
        : 'alert';

  return (
    <section>
      <div className="grid gap-10 lg:grid-cols-[minmax(0,1fr)_350px] lg:gap-14">
        <div>
          <p className="eyebrow">01 · Enroll</p>
          <h2 className="display mt-4 text-[46px] text-[#15160f] sm:text-[62px]">
            Enroll once.
          </h2>
          <p className="mt-5 max-w-[560px] text-[18px] leading-[1.62] text-[#4d5148] sm:text-[20px]">
            Three to five selfies become a 512-number face print. The model runs on
            this machine, and the photos are deleted as soon as the print exists.
          </p>

          <div className="panel mt-9 overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#ece8dc] px-5 py-4 sm:px-6">
              <div>
                <p className="eyebrow">About you</p>
                <p className="mt-1 text-[13px] text-[#72756b]">
                  One person only. This is a local demo.
                </p>
              </div>
              <span className="chip chip-line">1 person</span>
            </div>

            <div className="space-y-6 p-5 sm:p-6">
              <div>
                <label
                  className="mb-2 block text-[13px] font-semibold text-[#2d2f27]"
                  htmlFor="enroll-name"
                >
                  Name for this demo
                </label>
                <input
                  id="enroll-name"
                  className="field"
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  autoComplete="off"
                  maxLength={200}
                  disabled={busy}
                  placeholder="e.g. Ananya Demo"
                />
              </div>

              <div>
                <div className="mb-2 flex items-center justify-between gap-2">
                  <span className="text-[13px] font-semibold text-[#2d2f27]">
                    Selfies
                  </span>
                  <span className="eyebrow text-[9.5px]">3–5 photos</span>
                </div>

                <label
                  className={`group flex cursor-pointer flex-col items-center justify-center gap-3 rounded-xl border border-dashed border-[#cfc8b7] bg-[#faf8f1] px-5 py-8 text-center transition hover:border-[#9d9787] hover:bg-[#f7f4ea] ${
                    busy ? 'pointer-events-none opacity-50' : ''
                  }`}
                >
                  <span className="grid h-12 w-12 place-items-center rounded-full border border-[#e1dccd] bg-white text-[#4d5148]">
                    <UploadIcon />
                  </span>
                  <span className="text-[14px] font-semibold text-[#22241c]">
                    Choose 3–5 selfies
                  </span>
                  <span className="text-[12px] text-[#7d8076]">
                    Clear, front-facing, one face. Nothing is uploaded anywhere.
                  </span>
                  <input
                    ref={inputRef}
                    type="file"
                    accept="image/*"
                    multiple
                    onChange={handleFiles}
                    disabled={busy}
                    className="sr-only"
                  />
                </label>

                <p className="mt-3 text-[12px] leading-relaxed text-[#797c71]">
                  {result && count === 0
                    ? 'Face print created. Choose files only if you want to replace it.'
                    : count === 0
                      ? 'No selfies selected. Pick 3 to 5 photos of one face.'
                      : `${count} selfie${count === 1 ? '' : 's'} selected` +
                        (countValid ? ' — ready.' : ` — pick ${MIN_SELFIES} to ${MAX_SELFIES}.`)}
                </p>

                {count > 0 ? (
                  <ul className="mt-3 divide-y divide-[#ece8dc] rounded-lg border border-[#ece8dc] bg-white">
                    {files.map((file) => (
                      <li
                        key={file.name + file.size}
                        className="flex items-center justify-between gap-3 px-3.5 py-2.5 text-[12.5px]"
                      >
                        <span className="truncate text-[#3d4037]">{file.name}</span>
                        <span className="mono shrink-0 text-[10.5px] text-[#8b8e83]">
                          {Math.max(1, Math.round(file.size / 1024))} KB
                        </span>
                      </li>
                    ))}
                  </ul>
                ) : null}
              </div>

              {progress > 0 || progressLabel ? (
                <div>
                  <div className="h-1.5 overflow-hidden rounded-full bg-[#ece8dc]">
                    <div
                      className="h-full rounded-full bg-[#15160f] transition-[width] duration-200"
                      style={{ width: `${progress}%` }}
                    />
                  </div>
                  <div
                    className="mt-2 flex items-center justify-between gap-3 text-[11.5px] text-[#6c6f65]"
                    aria-live="polite"
                  >
                    <span>{progressLabel || 'Working…'}</span>
                    <span className="mono text-[10.5px]">{progress}%</span>
                  </div>
                </div>
              ) : null}

              <div className="flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={handleEnroll}
                  disabled={!canSubmit}
                >
                  {busy
                    ? 'Working…'
                    : `Create face print from ${count || MIN_SELFIES} selfies`}
                </button>
                <button
                  type="button"
                  className="btn btn-ghost"
                  onClick={handleDemo}
                  disabled={busy}
                >
                  Use demo selfies
                </button>
              </div>

              {status ? (
                <div
                  className={statusClass}
                  role={status.kind === 'error' ? 'alert' : 'status'}
                >
                  {status.text}
                </div>
              ) : null}

              <OnlineCheck />
            </div>
          </div>

          {result ? (
            <div className="mt-6 rounded-xl border border-[#bcd9f4] bg-[#f4f9ff] p-5 sm:p-6">
              <p className="eyebrow text-[#516c82]">Enrollment complete</p>
              <h3 className="serif mt-2 text-[26px] leading-tight text-[#101b22]">
                Originals deleted — 0 photos stored
              </h3>
              <p className="mt-2 max-w-[560px] text-[14px] leading-relaxed text-[#3f5260]">
                Face print for <strong>{name.trim() || DEMO_NAME}</strong>: one{' '}
                {result.embedding_dim || 512}-number embedding. Photos stored:{' '}
                {result.photos_stored === 0 ? '0' : result.photos_stored}.
              </p>
              <p className="mt-2 max-w-[560px] text-[12px] leading-relaxed text-[#61707a]">
                The selfies existed in memory for one request only. No selfie was
                written to browser storage; the server keeps no image file.
              </p>
              <div className="mt-4 flex flex-wrap gap-3">
                <button
                  type="button"
                  className="btn btn-ghost"
                  onClick={handleDelete}
                  disabled={busy}
                >
                  Delete my face print
                </button>
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={() => typeof goTo === 'function' && goTo('watch')}
                >
                  Continue to Watch →
                </button>
              </div>
            </div>
          ) : activeUserId ? (
            <div className="panel mt-6 flex flex-wrap items-center justify-between gap-3 p-5">
              <div>
                <p className="eyebrow">Face print on file</p>
                <p className="mt-1 text-[14px] text-[#4d5148]">
                  A face print is already stored for this session.
                </p>
              </div>
              <button
                type="button"
                className="btn btn-ghost"
                onClick={handleDelete}
                disabled={busy}
              >
                Delete my face print
              </button>
            </div>
          ) : null}
        </div>

        <aside className="space-y-5">
          <div className="panel-soft p-5">
            <p className="eyebrow">From photos to a print</p>

            <div className="mt-5 flex items-center gap-3">
              <div className="relative h-[74px] w-[62px] shrink-0">
                <span className="absolute left-0 top-2 h-[64px] w-[46px] rotate-[-6deg] rounded-md border border-[#d8d2c3] bg-white" />
                <span className="absolute left-1 top-1 h-[64px] w-[46px] rotate-[-2deg] rounded-md border border-[#d8d2c3] bg-[#fbfaf4]" />
                <span className="absolute left-2 top-0 grid h-[64px] w-[46px] place-items-center rounded-md border border-[#cfc8b7] bg-white">
                  <span className="mono text-[10px] text-[#7d8076]">3–5</span>
                </span>
              </div>

              <span className="text-[#9a9d91]" aria-hidden="true">
                <ArrowIcon />
              </span>

              <div className="min-w-0 flex-1">
                <div className="barcode" aria-hidden="true">
                  {PRINT_BARS.map((height, index) => (
                    <span key={index} style={{ height: `${height}%` }} />
                  ))}
                </div>
                <p className="mono mt-1.5 text-[9.5px] uppercase tracking-[0.12em] text-[#7d8076]">
                  512 numbers
                </p>
              </div>
            </div>

            <div className="hairline mt-5 space-y-2.5 pt-4 text-[12.5px]">
              <div className="flex items-center justify-between gap-3">
                <span className="text-[#5f6258]">Photos kept</span>
                <span className="chip chip-ice">0</span>
              </div>
              <div className="flex items-center justify-between gap-3">
                <span className="text-[#5f6258]">Face print</span>
                <span className="chip chip-line">on this machine</span>
              </div>
              <div className="flex items-center justify-between gap-3">
                <span className="text-[#5f6258]">Sent to an LLM</span>
                <span className="chip chip-line">never</span>
              </div>
            </div>
          </div>

          <div className="panel p-5">
            <p className="eyebrow">Why three to five</p>
            <p className="mt-2 text-[13px] leading-[1.65] text-[#5a5e54]">
              More angles make the print steadier. Five is the cap so enrollment
              stays quick and the comparison stays honest.
            </p>
            <p className="mt-3 text-[12px] leading-[1.65] text-[#7d8076]">
              Detection is one signal, not proof. A match becomes a case only after
              you confirm it in Review.
            </p>
          </div>

          <p className="px-1 text-[11.5px] leading-relaxed text-[#7d8076]">
            Photos and face prints are never sent to an LLM. This is a local
            prototype: nothing is filed automatically.
          </p>
        </aside>
      </div>
    </section>
  );
}
