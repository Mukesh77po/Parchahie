import { useEffect, useMemo, useState } from "react";
import {
  audit,
  createNotice,
  packetUrl,
  timewarp,
} from "../api";
import NoticeDraft from "../components/NoticeDraft";

const ACTIVE_STATES = new Set(["confirmed", "noticed", "escalated", "resolved"]);

function dueAtFromEvents(events) {
  for (let index = events.length - 1; index >= 0; index -= 1) {
    if (events[index].kind !== "noticed") continue;
    try {
      const payload = JSON.parse(events[index].payload_json || "{}");
      if (payload.due_at) return payload.due_at;
    } catch {
      // Ignore a malformed audit payload; the other states still render.
    }
  }
  return null;
}

function formatClock(remainingMs) {
  const totalSeconds = Math.max(0, Math.floor(remainingMs / 1000));
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  return [hours, minutes, seconds]
    .map((part) => String(part).padStart(2, "0"))
    .join(":");
}

function Countdown({ dueAt }) {
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  if (!dueAt) {
    return (
      <div className="panel-soft p-4 sm:p-5">
        <p className="mono text-[38px] leading-none tracking-tight text-[#b3b5a8] sm:text-[46px]">
          --:--:--
        </p>
        <p className="mt-2 text-[11px] uppercase tracking-[0.12em] text-[#8b8e83]">
          The clock starts when the notice is drafted.
        </p>
      </div>
    );
  }

  const remainingMs = Date.parse(dueAt) - now;
  const breached = remainingMs <= 0;

  return (
    <div
      className={`rounded-xl border p-4 sm:p-5 ${
        breached
          ? "border-[#e6c2bb] bg-[#fdf1ee]"
          : "border-[#ece8dc] bg-[#faf8f1]"
      }`}
    >
      <p
        className={`mono text-[40px] leading-none tracking-tight sm:text-[52px] ${
          breached ? "text-[#a1332b]" : "text-[#15160f]"
        }`}
      >
        {formatClock(remainingMs)}
      </p>
      <p
        className={`mt-2 text-[10.5px] font-semibold uppercase tracking-[0.14em] ${
          breached ? "text-[#a1332b]" : "text-[#7d8076]"
        }`}
      >
        {breached
          ? "Breach — the claimed removal deadline has passed"
          : "Remaining before the claimed removal deadline"}
      </p>
      <p className="mt-1 text-[11px] text-[#8b8e83]">
        Deadline: {new Date(dueAt).toLocaleString()}
      </p>
    </div>
  );
}

function StatePill({ state }) {
  const map = {
    confirmed: { label: "Confirmed", className: "chip chip-amber" },
    noticed: { label: "Noticed", className: "chip chip-ice" },
    escalated: { label: "Escalated", className: "chip chip-rose" },
    resolved: { label: "Resolved", className: "chip chip-teal" },
  };
  const entry = map[state] || { label: state, className: "chip chip-line" };
  return <span className={entry.className}>{entry.label}</span>;
}

function PacketButton({ row }) {
  if (row.state === "escalated") {
    return (
      <a
        href={packetUrl(row.id)}
        download={`packet_${row.id}.pdf`}
        className="btn btn-primary"
      >
        Download packet
      </a>
    );
  }

  return (
    <button
      type="button"
      disabled
      className="btn btn-ghost"
      title="Available only after a re-check shows the post is still live"
    >
      Download packet
    </button>
  );
}

function EnforceCard({ row, refreshCases }) {
  const [notice, setNotice] = useState(null);
  const [name, setName] = useState("");
  const [draftVersion, setDraftVersion] = useState(0);
  const [dueAt, setDueAt] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [flash, setFlash] = useState("");

  useEffect(() => {
    let cancelled = false;

    if (row.state === "confirmed") {
      setDueAt(null);
      return () => {
        cancelled = true;
      };
    }

    if (
      row.state === "noticed" ||
      row.state === "escalated" ||
      row.state === "resolved"
    ) {
      audit(row.id)
        .then((events) => {
          if (cancelled) return;
          const recovered = dueAtFromEvents(events);
          if (recovered) setDueAt(recovered);
        })
        .catch(() => {
          // A reload without the audit endpoint still shows the notice link.
        });
    }

    return () => {
      cancelled = true;
    };
  }, [row.id, row.state]);

  async function startNotice() {
    setBusy(true);
    setError("");
    setFlash("");
    try {
      const result = await createNotice(row.id, name);
      setNotice(result);
      setDueAt(result.due_at);
      setFlash("Notice drafted. The enforcement clock has started.");
      setDraftVersion((value) => value + 1);
      await refreshCases();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function skipWait() {
    setBusy(true);
    setError("");
    setFlash("");
    try {
      const result = await timewarp(row.id);
      setFlash(
        result.checked_live
          ? "Re-check: the post is still live. The case is escalated."
          : "Re-check: the post is gone. The case is resolved.",
      );
      await refreshCases();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const resolved = row.state === "resolved";
  const escalated = row.state === "escalated";
  const noticed = row.state === "noticed";

  return (
    <article className="panel overflow-hidden">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#ece8dc] px-5 py-4 sm:px-6">
        <div className="min-w-0">
          <p className="eyebrow">
            Case {row.id} · {row.platform}
          </p>
          <a
            href={row.post_url}
            target="_blank"
            rel="noreferrer noopener"
            className="mono mt-1.5 block truncate text-[10.5px] text-[#6c6f65] underline decoration-[#c3bdae] underline-offset-2 hover:text-[#15160f]"
            title={row.post_url}
          >
            {row.post_url}
          </a>
        </div>
        <StatePill state={row.state} />
      </div>

      <div className="space-y-4 p-5 sm:p-6">
        {row.state === "confirmed" ? (
          <div className="rounded-xl border border-[#ead9a9] bg-[#fdf7e5] p-4">
            <p className="eyebrow text-[#8a5a00]">Clock not started</p>
            <p className="mt-1.5 max-w-[640px] text-[13px] leading-[1.65] text-[#6e4a00]">
              Confirmed, but the clock has not started. Drafting the notice creates a
              PDF and starts the enforcement deadline. Nothing is filed.
            </p>
            <button
              type="button"
              onClick={startNotice}
              disabled={busy}
              className="btn btn-primary mt-3"
            >
              {busy ? "Drafting…" : "Create notice & start clock"}
            </button>
          </div>
        ) : (
          <div className="space-y-3">
            <div className="panel-soft flex flex-wrap items-center gap-3 px-4 py-3">
              <a
                href={notice?.notice_pdf_url || `/notice_pdf/${row.id}`}
                target="_blank"
                rel="noreferrer noopener"
                className="link text-[13px] font-semibold"
              >
                Open notice PDF ↗
              </a>
              <span className="text-[11.5px] text-[#7d8076]">
                Draft for a human to review and submit
              </span>
            </div>

            {notice?.citations?.length ? (
              <details className="panel-soft px-4 py-3">
                <summary className="cursor-pointer text-[12.5px] font-medium text-[#3d4037]">
                  Citations and their statuses
                </summary>
                <ul className="mt-2 space-y-1.5">
                  {notice.citations.map((citation) => (
                    <li
                      key={citation.text}
                      className="text-[11.5px] leading-relaxed text-[#5f6258]"
                    >
                      <span
                        className={`mr-2 inline-block rounded px-1.5 py-0.5 text-[9.5px] font-bold ${
                          citation.status === "VERIFY"
                            ? "bg-[#fbf0cf] text-[#6e4a00]"
                            : "bg-[#efeee8] text-[#41443b]"
                        }`}
                      >
                        {citation.status}
                      </span>
                      {citation.text}
                    </li>
                  ))}
                </ul>
              </details>
            ) : null}
          </div>
        )}

        <NoticeDraft
          caseId={row.id}
          dueAt={dueAt}
          name={name}
          onNameChange={setName}
          version={draftVersion}
        />

        {resolved ? (
          <div className="rounded-xl border border-[#c5ded3] bg-[#f0f8f4] p-4">
            <p className="serif text-[24px] leading-tight text-[#175c47]">
              Removed — the post is no longer live.
            </p>
            <p className="mt-1 text-[12.5px] text-[#356b5a]">
              The re-check resolved this case. No packet is needed.
            </p>
          </div>
        ) : (
          <>
            <Countdown dueAt={dueAt} />
            {escalated ? (
              <div className="alert alert-error">
                The post is still live. The case is escalated for a human to act on.
              </div>
            ) : null}
          </>
        )}

        {flash ? <p className="text-[12.5px] text-[#3d4037]">{flash}</p> : null}
        {error ? (
          <p className="text-[12.5px] text-[#a1332b]" role="alert">
            {error}
          </p>
        ) : null}

        <div className="flex flex-wrap items-center gap-3">
          {noticed ? (
            <button
              type="button"
              onClick={skipWait}
              disabled={busy}
              className="btn btn-primary"
            >
              {busy ? "Re-checking…" : "Skip the 2-hour wait"}
            </button>
          ) : null}

          <PacketButton row={row} />

          <a href="tel:1930" className="btn btn-ghost">
            Call 1930
          </a>
        </div>
      </div>
    </article>
  );
}

export default function Enforce({ userId, goTo, cases, refreshCases }) {
  const active = useMemo(
    () => cases.filter((row) => ACTIVE_STATES.has(row.state)),
    [cases],
  );

  return (
    <section>
      <p className="eyebrow">04 · Enforce</p>
      <h2 className="display mt-4 text-[46px] text-[#15160f] sm:text-[62px]">
        On the clock.
      </h2>
      <p className="mt-5 max-w-[640px] text-[18px] leading-[1.62] text-[#4d5148] sm:text-[20px]">
        Draft the notice, watch the claimed deadline, and re-check whether the post is
        still live. A human submits every filing.
      </p>

      {!userId ? (
        <div className="panel mt-8 flex flex-wrap items-center gap-2 p-6 text-[13.5px] text-[#5f6258]">
          <span>Enroll first, then confirm a case.</span>
          <button
            type="button"
            onClick={() => goTo("enroll")}
            className="link font-semibold text-[#15160f]"
          >
            Go to Enroll
          </button>
        </div>
      ) : null}

      {userId && active.length === 0 ? (
        <div className="panel mt-8 flex flex-wrap items-center gap-2 p-6 text-[13.5px] text-[#5f6258]">
          <span>No confirmed cases yet.</span>
          <button
            type="button"
            onClick={() => goTo("review")}
            className="link font-semibold text-[#15160f]"
          >
            Go to Review
          </button>
        </div>
      ) : null}

      {active.length > 0 ? (
        <div className="mt-8 flex flex-wrap items-center justify-between gap-3">
          <p className="eyebrow">Active cases</p>
          <p className="text-[11.5px] text-[#7d8076]">
            {active.length} case{active.length === 1 ? "" : "s"} · nothing is filed
            automatically
          </p>
        </div>
      ) : null}

      <div className="mt-4 space-y-4">
        {active.map((row) => (
          <EnforceCard key={row.id} row={row} refreshCases={refreshCases} />
        ))}
      </div>

      {active.length > 0 ? (
        <p className="mt-6 text-[11.5px] leading-relaxed text-[#7d8076]">
          The clock follows the claimed IT Rules 2026 deadline — 2 hours for intimate
          content, 3 hours otherwise, marked VERIFY. This prototype is a
          demonstration, not legal advice, and nothing is submitted for you.
        </p>
      ) : null}
    </section>
  );
}
