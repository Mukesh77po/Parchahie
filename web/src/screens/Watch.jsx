/**
 * Watch screen.
 *
 * Loads the seeded local corpus, lists those 8 posts, then runs one scan against
 * the current face print. The feed below is a display copy of
 * app/demo/corpus.json; the server remains the source of truth for the scan.
 *
 * API contract (web/src/api.js):
 *   loadDemo(userId) -> {posts_loaded}
 *   scan(userId)     -> {new_cases, scanned}
 * The screen also tolerates the older Scan shape ({scanned, found}).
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

function messageOf(error) {
  if (!error) return 'Something went wrong.';
  return error.message || String(error);
}

const ONLINE_CONSENT_TEXT =
  'This image will be sent to a third-party search API. Only check an image ' +
  'of yourself, or of someone who is present and has agreed.';

const ONLINE_DISABLED_TEXT =
  'Online check is off. Set ONLINE_CHECK=1 and an API key to enable it.';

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
function platformTag(platformGuess) {
  if (platformGuess === 'instagram.com') return 'instagram';
  if (platformGuess === 'x.com') return 'x';
  if (platformGuess === 'facebook.com') return 'facebook';
  return 'other';
}

function OnlineCheckPanel({ open, onClose, status }) {
  const enabled = Boolean(status && status.enabled);
  const configured = Boolean(status && status.configured);
  const supportsUpload = Boolean(status && status.supports_upload);

  const [mode, setMode] = useState('url');
  const [subjectLabel, setSubjectLabel] = useState('');
  const [consent, setConsent] = useState(false);
  const [imageUrl, setImageUrl] = useState('');
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);

  useEffect(() => {
    if (!open) return;
    setMode('url');
    setError('');
    setResult(null);
  }, [open]);

  useEffect(() => {
    if (!open) return undefined;
    const previous = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    function onKey(event) {
      if (event.key === 'Escape') onClose();
    }
    window.addEventListener('keydown', onKey);
    return () => {
      document.body.style.overflow = previous;
      window.removeEventListener('keydown', onKey);
    };
  }, [open, onClose]);

  if (!open) return null;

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

  async function submit(event) {
    event.preventDefault();
    if (!ready) return;
    setBusy(true);
    setError('');
    setResult(null);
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
    <div
      className="fixed inset-0 z-50 overflow-y-auto bg-[#f1eee4]/85 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label="Online check"
    >
      <div className="flex min-h-full items-center justify-center p-3 sm:p-6">
        <div className="w-full max-w-[680px] overflow-hidden rounded-2xl border border-[#e1dccd] bg-[#fcfbf7] shadow-[0_30px_100px_-40px_rgba(21,22,15,0.55)]">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#ece8dc] px-5 py-3.5 sm:px-6">
            <div>
              <p className="eyebrow">ONLINE CHECK</p>
              <p className="mt-1 text-[12px] text-[#72756b]">
                One image, one official reverse-image API.
              </p>
            </div>
            <div className="flex items-center gap-2">
              {busy ? (
                <span className="chip chip-ice" role="status">
                  ONLINE: sent to a search API
                </span>
              ) : null}
              <button
                type="button"
                className="btn btn-quiet px-3 py-1.5 text-[12px]"
                onClick={onClose}
              >
                Close &times;
              </button>
            </div>
          </div>

          <div className="px-5 py-5 sm:px-6">
            <p className="rounded-lg border-l-2 border-[#c99b2e] bg-[#fdf7e5] px-3.5 py-3 text-[13px] leading-[1.6] text-[#6e4a00]">
              {ONLINE_CONSENT_TEXT}
            </p>

            {!enabled ? (
              <div
                className="mt-4 rounded-lg border border-[#ded9cc] bg-[#f7f5ee] px-3.5 py-3 text-[13px] leading-[1.6] text-[#4d5148]"
                role="status"
              >
                {ONLINE_DISABLED_TEXT}
              </div>
            ) : null}

            {enabled && !configured ? (
              <div className="alert alert-error mt-4" role="alert">
                Online check is enabled, but the server has no API key. Nothing
                will be sent.
              </div>
            ) : null}

            {enabled ? (
              <form onSubmit={submit} className="mt-4 space-y-4">
                <label className="flex items-start gap-2.5 text-[13px] leading-[1.5] text-[#34372e]">
                  <input
                    type="checkbox"
                    checked={consent}
                    onChange={(event) => setConsent(event.target.checked)}
                    className="mt-0.5 h-4 w-4 accent-[#15160f]"
                  />
                  <span>They agreed / this is me</span>
                </label>

                <label className="block">
                  <span className="mb-1.5 block text-[12.5px] font-medium text-[#3d4037]">
                    Who is this? (name or nickname)
                  </span>
                  <input
                    type="text"
                    className="field max-w-[360px]"
                    value={subjectLabel}
                    onChange={(event) => setSubjectLabel(event.target.value)}
                    maxLength={200}
                    placeholder="e.g. Ananya Demo"
                  />
                </label>

                <div>
                  <div
                    className="flex flex-wrap gap-1 rounded-lg border border-[#ded9cc] bg-[#f7f5ee] p-1"
                    role="tablist"
                    aria-label="Image input"
                  >
                    <button
                      type="button"
                      role="tab"
                      aria-selected={mode === 'url'}
                      onClick={() => {
                        setMode('url');
                        setError('');
                        setResult(null);
                      }}
                      className={`rounded-md px-3 py-1.5 text-[12.5px] font-medium transition ${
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
                      disabled={!supportsUpload}
                      onClick={() => {
                        if (!supportsUpload) return;
                        setMode('upload');
                        setError('');
                        setResult(null);
                      }}
                      className={`rounded-md px-3 py-1.5 text-[12.5px] font-medium transition ${
                        mode === 'upload'
                          ? 'bg-[#15160f] text-[#fbfaf5]'
                          : 'text-[#5f6258] hover:text-[#15160f]'
                      } disabled:cursor-not-allowed disabled:opacity-40`}
                    >
                      Upload photo
                    </button>
                  </div>
                  {!supportsUpload ? (
                    <p className="mt-1.5 text-[11px] text-[#8b8e83]">
                      Not available with the current provider
                    </p>
                  ) : null}
                </div>

                {mode === 'url' ? (
                  <label className="block">
                    <span className="mb-1.5 block text-[12.5px] font-medium text-[#3d4037]">
                      Public image URL
                    </span>
                    <input
                      type="url"
                      className="field w-full max-w-[520px]"
                      value={imageUrl}
                      onChange={(event) => {
                        setImageUrl(event.target.value);
                        setResult(null);
                        setError('');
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
                    <span className="mb-1.5 block text-[12.5px] font-medium text-[#3d4037]">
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
                        setResult(null);
                        setError('');
                      }}
                      className="block w-full max-w-[360px] text-[12.5px] text-[#5f6258] file:mr-3 file:rounded-lg file:border file:border-[#d7d1c2] file:bg-white file:px-3 file:py-2 file:text-[12.5px] file:font-semibold file:text-[#22241c] hover:file:bg-[#faf8f1]"
                    />
                  </label>
                )}

                <button type="submit" className="btn btn-primary" disabled={!ready}>
                  {busy ? 'Checking…' : 'Check'}
                </button>
              </form>
            ) : null}

            {error ? (
              <div className="alert alert-error mt-4" role="alert">
                {error}
              </div>
            ) : null}

            {result ? (
              <div className="mt-5" aria-live="polite">
                <p className="text-[13.5px] font-medium text-[#34372e]">
                  {results.length === 0
                    ? 'No matching pages were returned.'
                    : `This image appears on ${results.length} page${
                        results.length === 1 ? '' : 's'
                      }:`}
                </p>

                {results.length > 0 ? (
                  <ul className="mt-3 divide-y divide-[#ece8dc] rounded-lg border border-[#ece8dc] bg-white">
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
          </div>
        </div>
      </div>
    </div>
  );
}

function StatusChip({ index, scanning, scanComplete, loaded, checked }) {
  if (scanning) {
    return (
      <span className="chip chip-ice">{index < checked ? 'checked' : 'queued'}</span>
    );
  }
  if (scanComplete) return <span className="chip chip-teal">checked</span>;
  if (loaded) return <span className="chip chip-line">loaded</span>;
  return <span className="chip chip-line text-[#9a9d91]">not loaded</span>;
}

export default function Watch({ userId, goTo, setCases, refreshCases }) {
  const [loaded, setLoaded] = useState(0);
  const [loading, setLoading] = useState(false);
  const [scanning, setScanning] = useState(false);
  const [checked, setChecked] = useState(0);
  const [newCases, setNewCases] = useState(null);
  const [openCases, setOpenCases] = useState(null);
  const [error, setError] = useState('');
  const [onlineStatusInfo, setOnlineStatusInfo] = useState(null);
  const [onlineOpen, setOnlineOpen] = useState(false);

  useEffect(() => {
    let alive = true;
    onlineStatus()
      .then((body) => {
        if (alive) setOnlineStatusInfo(body || null);
      })
      .catch(() => {
        // Optional means optional: a failed probe leaves the panel disabled.
        if (alive) setOnlineStatusInfo(null);
      });
    return () => {
      alive = false;
    };
  }, []);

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

  if (!userId) {
    return (
      <section>
        <p className="eyebrow">02 · Watch</p>
        <h2 className="display mt-4 text-[46px] text-[#15160f] sm:text-[62px]">
          Watch the corpus.
        </h2>
        <p className="mt-5 max-w-[560px] text-[18px] leading-[1.62] text-[#4d5148] sm:text-[20px]">
          A face print is needed before the corpus can be checked. Enroll first — it
          takes three selfies and a few seconds.
        </p>
        <div className="panel mt-8 flex flex-wrap items-center justify-between gap-4 p-6">
          <div>
            <p className="eyebrow">No face print yet</p>
            <p className="mt-1 text-[14px] text-[#5a5e54]">
              Enroll once, then come back here to run the local scan.
            </p>
          </div>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => typeof goTo === 'function' && goTo('enroll')}
          >
            Go to Enroll →
          </button>
        </div>
      </section>
    );
  }

  return (
    <section>
      <p className="eyebrow">02 · Watch</p>
      <h2 className="display mt-4 text-[46px] text-[#15160f] sm:text-[62px]">
        Watch the corpus.
      </h2>
      <p className="mt-5 max-w-[620px] text-[18px] leading-[1.62] text-[#4d5148] sm:text-[20px]">
        Load the seeded eight-post corpus, check it against the stored face print,
        then continue to Review. Everything runs on this machine.
      </p>

      <div className="mt-9 grid gap-8 lg:grid-cols-[minmax(0,1fr)_320px] lg:gap-10">
        <div className="space-y-6">
          <div className="panel overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#ece8dc] px-5 py-4 sm:px-6">
              <div>
                <p className="eyebrow">Local scan</p>
                <p className="mt-1 text-[13px] text-[#72756b]">
                  One request. No photos and no face print leave the machine.
                </p>
              </div>
              <span className={`chip ${scanning ? 'chip-ice' : 'chip-line'}`}>
                {scanning ? 'scanning' : 'offline'}
              </span>
            </div>

            <div className="p-5 sm:p-6">
              <div className="flex flex-wrap items-end gap-x-3 gap-y-2">
                <span className="mono text-[54px] leading-[0.85] tracking-tight text-[#15160f]">
                  {checked}
                </span>
                <span className="pb-1 text-[13px] text-[#6c6f65]">
                  of {loaded || DEMO_FEED.length} posts checked
                </span>
                {scanning ? (
                  <span className="mb-1 inline-flex items-center gap-2 text-[11.5px] text-[#6e4a00]">
                    <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-[#c99b2e]" />
                    the local model checks every post
                  </span>
                ) : null}
              </div>

              <div className="mt-5 flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  className="btn btn-ghost"
                  onClick={handleLoad}
                  disabled={loading || scanning}
                >
                  {loading ? 'Loading…' : 'Load demo corpus'}
                </button>
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={handleScan}
                  disabled={!loaded || scanning}
                >
                  {scanning ? 'Scanning…' : scanComplete ? 'Run scan again' : 'Run scan'}
                </button>
                {!scanning && !scanComplete && loaded ? (
                  <span className="text-[11.5px] text-[#7d8076]">
                    {loaded} posts loaded, not scanned yet
                  </span>
                ) : null}
              </div>

              {error ? (
                <div className="alert alert-error mt-4" role="alert">
                  {error}
                </div>
              ) : null}

              {scanComplete ? (
                <div className="alert alert-ok mt-4" role="status">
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
                <div className="mt-4">
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={() => typeof goTo === 'function' && goTo('review')}
                  >
                    Continue to Review →
                  </button>
                </div>
              ) : null}

              <p className="mt-4 text-[11.5px] leading-relaxed text-[#7d8076]">
                Detection is one signal only. A match is not a case until you confirm
                it.
              </p>
            </div>
          </div>

          <div className="panel overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#ece8dc] px-5 py-4 sm:px-6">
              <div>
                <p className="eyebrow">Seeded feed</p>
                <p className="mt-1 text-[13px] text-[#72756b]">
                  Eight demo posts. This list is a display copy of the local corpus.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2.5">
                <button
                  type="button"
                  className="btn btn-ghost px-4 py-2 text-[12.5px]"
                  onClick={() => setOnlineOpen(true)}
                >
                  Online check
                </button>
                <span className="mono text-[8px] uppercase tracking-[0.16em] text-[#9a9d91]">
                  OPTIONAL &middot; NEEDS INTERNET
                </span>
                <span className="chip chip-line">{DEMO_FEED.length} posts</span>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full min-w-[620px] border-collapse text-left text-[12.5px]">
                <thead>
                  <tr className="border-b border-[#ece8dc]">
                    <th className="px-5 py-2.5 font-medium text-[#8b8e83] sm:px-6">Post</th>
                    <th className="px-3 py-2.5 font-medium text-[#8b8e83]">Platform</th>
                    <th className="px-3 py-2.5 font-medium text-[#8b8e83]">URL</th>
                    <th className="px-3 py-2.5 font-medium text-[#8b8e83]">Flags</th>
                    <th className="px-5 py-2.5 text-right font-medium text-[#8b8e83] sm:px-6">
                      Status
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#f0ece1]">
                  {DEMO_FEED.map((post, index) => (
                    <tr key={post.id} className="transition hover:bg-[#faf8f1]">
                      <td className="whitespace-nowrap px-5 py-2.5 text-[#3d4037] sm:px-6">
                        {post.id}
                      </td>
                      <td className="whitespace-nowrap px-3 py-2.5 text-[#5f6258]">
                        {post.platform}
                      </td>
                      <td className="max-w-[240px] truncate px-3 py-2.5">
                        <a
                          href={post.postUrl}
                          target="_blank"
                          rel="noreferrer noopener"
                          className="mono text-[10.5px] text-[#7d8076] hover:text-[#15160f] hover:underline"
                          title={post.postUrl}
                        >
                          {post.postUrl}
                        </a>
                      </td>
                      <td className="px-3 py-2.5">
                        <div className="flex flex-wrap gap-1">
                          <span className={`chip ${post.intimate ? 'chip-amber' : 'chip-line'}`}>
                            {post.intimate ? 'intimate' : 'not intimate'}
                          </span>
                          <span className={`chip ${post.label ? 'chip-amber' : 'chip-line'}`}>
                            {post.label ? 'label present' : 'no label'}
                          </span>
                          <span className={`chip ${post.live ? 'chip-line' : 'chip-amber'}`}>
                            {post.live ? 'live' : 'down'}
                          </span>
                        </div>
                      </td>
                      <td className="whitespace-nowrap px-5 py-2.5 text-right sm:px-6">
                        <StatusChip
                          index={index}
                          scanning={scanning}
                          scanComplete={scanComplete}
                          loaded={loaded}
                          checked={checked}
                        />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>

        <aside className="space-y-5">
          <div className="panel-soft p-5">
            <p className="eyebrow">How watch works</p>
            <ol className="mt-4 space-y-4">
              <li className="flex gap-3">
                <span className="mono pt-0.5 text-[10px] text-[#8b8e83]">01</span>
                <p className="text-[12.5px] leading-[1.6] text-[#4d5148]">
                  Load the eight-post demo corpus from the local server.
                </p>
              </li>
              <li className="flex gap-3">
                <span className="mono pt-0.5 text-[10px] text-[#8b8e83]">02</span>
                <p className="text-[12.5px] leading-[1.6] text-[#4d5148]">
                  Run one scan. The face model compares every post with the stored
                  print on this machine.
                </p>
              </li>
              <li className="flex gap-3">
                <span className="mono pt-0.5 text-[10px] text-[#8b8e83]">03</span>
                <p className="text-[12.5px] leading-[1.6] text-[#4d5148]">
                  A match becomes a case only after you confirm it in Review.
                </p>
              </li>
            </ol>
          </div>

          <div className="rounded-xl border-l-2 border-[#8fb6d6] bg-[#f4f9ff] px-4 py-3.5">
            <p className="eyebrow text-[#516c82]">Privacy</p>
            <p className="mt-1.5 text-[12.5px] leading-[1.6] text-[#3f5260]">
              Nothing leaves this machine during the scan: no photos, no face print,
              no name.
            </p>
          </div>

          <p className="px-1 text-[11.5px] leading-relaxed text-[#7d8076]">
            The feed URLs are placeholders. The server is the source of truth for
            what the scan actually saw.
          </p>
        </aside>
      </div>

      <p className="mt-6 px-1 text-[11.5px] leading-relaxed text-[#7d8076]">
        Online check is separate from the offline demo.
      </p>

      <OnlineCheckPanel
        open={onlineOpen}
        onClose={() => setOnlineOpen(false)}
        status={onlineStatusInfo}
      />
    </section>
  );
}
