/**
 * The draft takedown notice, shown on Enforce before anything is filed.
 *
 * The text comes from the server's fixed template, so the screen, the HTML
 * view and the PDF cannot say different things. The only thing the client can
 * change is the complainant placeholder.
 */

import React, { useEffect, useMemo, useState } from 'react';
import { noticeDraft } from '../api';

const NAME_PLACEHOLDER = '[COMPLAINANT NAME]';

export default function NoticeDraft({
  caseId,
  dueAt,
  name,
  onNameChange,
  version = 0,
}) {
  const [draft, setDraft] = useState(null);
  const [error, setError] = useState('');
  const [open, setOpen] = useState(true);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    let alive = true;
    setDraft(null);
    setError('');
    noticeDraft(caseId)
      .then((body) => {
        if (alive) setDraft(body);
      })
      .catch((failure) => {
        if (alive) setError(failure.message || 'Could not load the draft.');
      });
    return () => {
      alive = false;
    };
  }, [caseId, version]);

  const text = useMemo(() => {
    if (!draft) return '';
    const replacement = name.trim() || NAME_PLACEHOLDER;
    return draft.draft_text.split(NAME_PLACEHOLDER).join(replacement);
  }, [draft, name]);

  useEffect(() => {
    if (!copied) return undefined;
    const timer = window.setTimeout(() => setCopied(false), 2000);
    return () => window.clearTimeout(timer);
  }, [copied]);

  async function copyDraft() {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
    } catch {
      setCopied(false);
      setError('The browser blocked clipboard access. Select the text instead.');
    }
  }

  const windowLabel = draft?.deadline || '';
  const dueLabel = dueAt || draft?.due_at || '';

  return (
    <section className="overflow-hidden rounded-xl border border-[#e1dccd] bg-[#fffdf7]">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#ece8dc] px-4 py-3.5 sm:px-5">
        <div>
          <p className="eyebrow">Draft notice</p>
          <p className="serif mt-1 text-[21px] leading-tight text-[#15160f]">
            Request for removal of unlawful content
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span className="chip chip-amber">DRAFT</span>
          <span className="chip chip-line">template &middot; not filed</span>
          <button
            type="button"
            className="btn btn-ghost px-3 py-1.5 text-[12px]"
            onClick={() => setOpen((value) => !value)}
            aria-expanded={open}
          >
            {open ? 'Hide' : 'Show'}
          </button>
        </div>
      </div>

      {open ? (
        <div className="px-4 py-4 sm:px-5">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <label className="block">
              <span className="mb-1.5 block text-[11.5px] font-medium text-[#3d4037]">
                Name to print in the draft (optional)
              </span>
              <input
                type="text"
                className="field max-w-[280px]"
                value={name}
                onChange={(event) => onNameChange(event.target.value)}
                maxLength={120}
                placeholder="Optional"
              />
            </label>
            <button
              type="button"
              className="btn btn-ghost px-3 py-1.5 text-[12px]"
              onClick={copyDraft}
              disabled={!draft}
            >
              {copied ? 'Copied' : 'Copy draft'}
            </button>
          </div>

          <p className="mt-3 text-[11.5px] leading-relaxed text-[#7d8076]">
            Addressed to the platform&rsquo;s Grievance Officer. Requests removal
            within {windowLabel || 'the statutory window'}
            {dueLabel ? ` (by ${new Date(dueLabel).toLocaleString()})` : ''}, under
            Section 79(3) of the IT Act, 2000 read with Rule 3(1)(b) of the IT
            Rules, 2021.
          </p>

          {error ? (
            <p className="mt-3 text-[12px] text-[#a1332b]" role="alert">
              {error}
            </p>
          ) : null}

          {!draft && !error ? (
            <p className="mt-3 text-[12px] text-[#7d8076]">Loading the draftâ€¦</p>
          ) : null}

          {draft ? (
            <>
              <pre className="mt-3 max-h-[420px] overflow-auto whitespace-pre-wrap rounded-lg border border-[#ece8dc] bg-white p-4 font-mono text-[11px] leading-[1.75] text-[#34372e]">
                {text}
              </pre>
              <p className="mt-2 text-[11px] leading-relaxed text-[#8b8e83]">
                Generated from a fixed template. Citations marked VERIFY are
                claims a human must check before sending. Nothing here has been
                filed.
              </p>
            </>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}

