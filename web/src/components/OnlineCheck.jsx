/**
 * Optional online reverse-image check.
 *
 * Lives next to the selfie uploader on Enroll, last in that card, because that
 * is where a photo is already being chosen. It expands in place so the results
 * sit with the photos instead of floating in a dialog.
 *
 * The panel asks the server for /online/status on mount. When ONLINE_CHECK is
 * unset the server reports enabled:false, the panel explains the switch, and no
 * image or check request is ever made.
 */

import React, { useEffect, useRef, useState } from 'react';
import { onlineCheck, onlineStatus } from '../api';

const ONLINE_CONSENT_TEXT =
  'This image will be sent to a third-party search API. Only check an image ' +
  'of yourself, or of someone who is present and has agreed.';

const ONLINE_DISABLED_TEXT =
  'Online check is off. Set ONLINE_CHECK=1 and an API key to enable it.';

function messageOf(error) {
  if (!error) return 'Something went wrong.';
  return error.message || String(error);
}

function fileToBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const value = String(reader.result || '');
      const comma = value.indexOf(',');
      resolve(comma >= 0 ? value.slice(comma + 1) : value);
    };
    reader.onerror = () =>
      reject(reader.error || new Error('Could not read the photo.'));
    reader.readAsDataURL(file);
  });
}

function platformTag(platformGuess) {
  if (platformGuess === 'instagram.com') return 'instagram';
  if (platformGuess === 'x.com') return 'x';
  if (platformGuess === 'facebook.com') return 'facebook';
  return 'other';
}

export default function OnlineCheck() {
  const [status, setStatus] = useState(null);
  const [open, setOpen] = useState(false);

  const [mode, setMode] = useState('url');
  const [subjectLabel, setSubjectLabel] = useState('');
  const [consent, setConsent] = useState(false);
  const [imageUrl, setImageUrl] = useState('');
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);

  const bodyRef = useRef(null);

  useEffect(() => {
    let alive = true;
    onlineStatus()
      .then((body) => {
        if (alive) setStatus(body || null);
      })
      .catch(() => {
        // Optional means optional: a failed probe just leaves it disabled.
        if (alive) setStatus(null);
      });
    return () => {
      alive = false;
    };
  }, []);

  const enabled = Boolean(status && status.enabled);
  const configured = Boolean(status && status.configured);
  const supportsUpload = Boolean(status && status.supports_upload);

  useEffect(() => {
    if (!supportsUpload && mode !== 'url') setMode('url');
  }, [supportsUpload, mode]);

  useEffect(() => {
    if (!open) return undefined;
    const node = bodyRef.current;
    if (node) node.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    return undefined;
  }, [open]);

  const hasInput =
    mode === 'upload' ? file !== null : imageUrl.trim().length > 0;
  const ready =
    enabled &&
    configured &&
    consent &&
    subjectLabel.trim().length > 0 &&
    hasInput &&
    !busy;
  const results = result && Array.isArray(result.results) ? result.results : [];

  function resetAnswer() {
    setError('');
    setResult(null);
  }

  async function submit(event) {
    event.preventDefault();
    if (!ready) return;
    setBusy(true);
    resetAnswer();
    try {
      let body;
      if (mode === 'upload') {
        const photoBase64 = await fileToBase64(file);
        body = await onlineCheck(subjectLabel.trim(), true, { photoBase64 });
      } else {
        body = await onlineCheck(subjectLabel.trim(), true, {
          imageUrl: imageUrl.trim(),
        });
      }
      setResult(body);
    } catch (failure) {
      setError(messageOf(failure));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="mt-6 rounded-xl border border-[#e4dfd1] bg-[#fbf9f2] p-4 sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="eyebrow">ONLINE CHECK</p>
          <p className="mt-1 max-w-[360px] text-[12px] leading-relaxed text-[#72756b]">
            Search the live web for a photo. Optional, and separate from the
            offline demo above.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span className="mono text-[8px] uppercase tracking-[0.16em] text-[#9a9d91]">
            OPTIONAL &middot; NEEDS INTERNET
          </span>
          <button
            type="button"
            className="btn btn-ghost px-3.5 py-2 text-[12.5px]"
            aria-expanded={open}
            aria-controls="online-check-body"
            onClick={() => setOpen((value) => !value)}
          >
            {open ? 'Hide online check' : 'Online check'}
          </button>
        </div>
      </div>

      {open ? (
        <div
          id="online-check-body"
          ref={bodyRef}
          className="mt-4 border-t border-[#ece8dc] pt-4"
        >
          <p className="rounded-lg border-l-2 border-[#c99b2e] bg-[#fdf7e5] px-3.5 py-3 text-[12.5px] leading-[1.6] text-[#6e4a00]">
            {ONLINE_CONSENT_TEXT}
          </p>

          {!enabled ? (
            <div
              className="mt-3 rounded-lg border border-[#ded9cc] bg-[#f7f5ee] px-3.5 py-3 text-[12.5px] leading-[1.6] text-[#4d5148]"
              role="status"
            >
              {ONLINE_DISABLED_TEXT}
            </div>
          ) : null}

          {enabled && !configured ? (
            <div className="alert alert-error mt-3" role="alert">
              Online check is enabled, but the server has no API key. Nothing
              will be sent.
            </div>
          ) : null}

          {enabled ? (
            <form onSubmit={submit} className="mt-3 space-y-3.5">
              <label className="flex items-start gap-2.5 text-[12.5px] leading-[1.5] text-[#34372e]">
                <input
                  type="checkbox"
                  checked={consent}
                  onChange={(event) => setConsent(event.target.checked)}
                  className="mt-0.5 h-4 w-4 accent-[#15160f]"
                />
                <span>They agreed / this is me</span>
              </label>

              <label className="block">
                <span className="mb-1.5 block text-[12px] font-medium text-[#3d4037]">
                  Who is this? (name or nickname)
                </span>
                <input
                  type="text"
                  className="field max-w-[320px]"
                  value={subjectLabel}
                  onChange={(event) => setSubjectLabel(event.target.value)}
                  maxLength={200}
                  placeholder="e.g. Ananya Demo"
                />
              </label>

              {supportsUpload ? (
                <div
                  className="inline-flex flex-wrap gap-1 rounded-lg border border-[#ded9cc] bg-[#f7f5ee] p-1"
                  role="tablist"
                  aria-label="Image input"
                >
                  <button
                    type="button"
                    role="tab"
                    aria-selected={mode === 'url'}
                    onClick={() => {
                      setMode('url');
                      resetAnswer();
                    }}
                    className={`rounded-md px-3 py-1.5 text-[12px] font-medium transition ${
                      mode === 'url'
                        ? 'bg-[#15160f] text-[#fbfaf5]'
                        : 'text-[#5f6258] hover:text-[#15160f]'
                    }`}
                  >
                    Image URL
                  </button>
                  <button
                    type="button"
                    role="tab"
                    aria-selected={mode === 'upload'}
                    onClick={() => {
                      setMode('upload');
                      resetAnswer();
                    }}
                    className={`rounded-md px-3 py-1.5 text-[12px] font-medium transition ${
                      mode === 'upload'
                        ? 'bg-[#15160f] text-[#fbfaf5]'
                        : 'text-[#5f6258] hover:text-[#15160f]'
                    }`}
                  >
                    Upload photo
                  </button>
                </div>
              ) : null}

              {mode === 'url' ? (
                <label className="block">
                  <span className="mb-1.5 block text-[12px] font-medium text-[#3d4037]">
                    Public image URL
                  </span>
                  <input
                    type="url"
                    className="field w-full max-w-[480px]"
                    value={imageUrl}
                    onChange={(event) => {
                      setImageUrl(event.target.value);
                      resetAnswer();
                    }}
                    placeholder="https://example.com/photo.jpg"
                    maxLength={2048}
                  />
                  <span className="mt-1.5 block text-[11px] leading-relaxed text-[#8b8e83]">
                    The URL is passed to the provider. Parchahi never fetches
                    the page or previews the image.
                  </span>
                </label>
              ) : (
                <label className="block">
                  <span className="mb-1.5 block text-[12px] font-medium text-[#3d4037]">
                    Photo of one person
                  </span>
                  <input
                    type="file"
                    accept="image/png,image/jpeg,image/webp"
                    onChange={(event) => {
                      const chosen =
                        event.target.files && event.target.files[0]
                          ? event.target.files[0]
                          : null;
                      setFile(chosen);
                      resetAnswer();
                    }}
                    className="block w-full max-w-[340px] text-[12px] text-[#5f6258] file:mr-3 file:rounded-lg file:border file:border-[#d7d1c2] file:bg-white file:px-3 file:py-2 file:text-[12px] file:font-semibold file:text-[#22241c] hover:file:bg-[#faf8f1]"
                  />
                </label>
              )}

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={!ready}
                >
                  {busy ? 'Checking\u2026' : 'Check'}
                </button>
                {busy ? (
                  <span className="chip chip-ice" role="status">
                    ONLINE: sent to a search API
                  </span>
                ) : null}
              </div>
            </form>
          ) : null}

          {error ? (
            <div className="alert alert-error mt-3" role="alert">
              {error}
            </div>
          ) : null}

          {result ? (
            <div className="mt-4" aria-live="polite">
              <p className="text-[13px] font-medium text-[#34372e]">
                {results.length === 0
                  ? 'No matching pages were returned.'
                  : `This image appears on ${results.length} page${
                      results.length === 1 ? '' : 's'
                    }:`}
              </p>

              {results.length > 0 ? (
                <ul className="mt-2.5 divide-y divide-[#ece8dc] rounded-lg border border-[#ece8dc] bg-white">
                  {results.map((item) => (
                    <li key={item.url} className="px-4 py-3">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="mono text-[11px] font-medium text-[#15160f]">
                          {item.domain}
                        </span>
                        <span className="chip chip-line">
                          {platformTag(item.platform_guess)}
                        </span>
                        <span className="text-[11.5px] text-[#6c6f65]">
                          appears on
                        </span>
                      </div>
                      <a
                        href={item.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="mono mt-1 block break-all text-[12px] text-[#12354e] underline decoration-[#b9c9d3] underline-offset-2 hover:decoration-[#12354e]"
                      >
                        {item.url}
                      </a>
                      {item.possible_account ? (
                        <p className="mt-1.5 text-[11.5px] text-[#6c6f65]">
                          possible account:{' '}
                          <span className="mono text-[11.5px] text-[#34372e]">
                            {item.possible_account}
                          </span>{' '}
                          ({item.possible_account_label})
                        </p>
                      ) : null}
                    </li>
                  ))}
                </ul>
              ) : null}

              <p className="mt-3 text-[11.5px] leading-[1.65] text-[#6c6f65]">
                {result.disclaimer}
              </p>
              <p className="mt-1.5 text-[11.5px] leading-[1.65] text-[#8b8e83]">
                Checked {new Date(result.checked_at).toLocaleString()}. These
                are page URLs only; nothing was fetched or verified.
              </p>
            </div>
          ) : null}

          <p className="mt-4 text-[11px] leading-relaxed text-[#8b8e83]">
            Online check is separate from the offline demo.
          </p>
        </div>
      ) : null}
    </section>
  );
}
