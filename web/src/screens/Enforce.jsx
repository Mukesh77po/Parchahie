import { useEffect, useMemo, useState } from "react";
import {
  audit,
  createNotice,
  packetUrl,
  timewarp,
} from "../api";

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
      <div className="rounded-lg border border-slate-800 bg-slate-950 p-4">
        <p className="font-mono text-4xl font-bold tabular-nums text-slate-600">
          --:--:--
        </p>
        <p className="mt-1 text-xs text-slate-500">
          The clock starts when the notice is drafted.
        </p>
      </div>
    );
  }

  const remainingMs = Date.parse(dueAt) - now;
  const breached = remainingMs <= 0;

  return (
    <div
      className={`rounded-lg border p-4 ${
        breached
          ? "border-rose-500/60 bg-rose-500/10"
          : "border-teal-500/30 bg-slate-950"
      }`}
    >
      <p
        className={`font-mono text-4xl font-bold tabular-nums tracking-tight sm:text-6xl ${
          breached ? "text-rose-400" : "text-teal-300"
        }`}
      >
        {formatClock(remainingMs)}
      </p>
      <p
        className={`mt-1 text-xs font-semibold uppercase tracking-wider ${
          breached ? "text-rose-300" : "text-slate-500"
        }`}
      >
        {breached
          ? "Breach — the claimed removal deadline has passed"
          : "Remaining before the claimed removal deadline"}
      </p>
      <p className="mt-1 text-[11px] text-slate-500">
        Deadline: {new Date(dueAt).toLocaleString()}
      </p>
    </div>
  );
}

function StatePill({ state }) {
  const styles = {
    confirmed: "border-amber-400/40 bg-amber-400/10 text-amber-200",
    noticed: "border-teal-400/40 bg-teal-400/10 text-teal-200",
    escalated: "border-rose-400/40 bg-rose-400/10 text-rose-200",
    resolved: "border-emerald-400/40 bg-emerald-400/10 text-emerald-200",
  };
  return (
    <span
      className={`rounded-full border px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wider ${styles[state] || ""}`}
    >
      {state}
    </span>
  );
}

function PacketButton({ row }) {
  const enabled =
    "rounded-lg bg-slate-100 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-white";
  const disabled =
    "rounded-lg border border-slate-800 px-4 py-2 text-sm font-semibold text-slate-600";

  if (row.state === "escalated") {
    return (
      <a
        href={packetUrl(row.id)}
        download={`packet_${row.id}.pdf`}
        className={enabled}
      >
        Download packet
      </a>
    );
  }

  return (
    <button
      type="button"
      disabled
      className={disabled}
      title="Available only after a re-check shows the post is still live"
    >
      Download packet
    </button>
  );
}

function EnforceCard({ row, refreshCases }) {
  const [notice, setNotice] = useState(null);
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
      const result = await createNotice(row.id);
      setNotice(result);
      setDueAt(result.due_at);
      setFlash("Notice drafted. The enforcement clock has started.");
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
    <article className="space-y-4 rounded-xl border border-slate-700 bg-slate-900/60 p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-xs uppercase tracking-wider text-slate-500">
            Case {row.id} · {row.platform}
          </p>
          <a
            href={row.post_url}
            target="_blank"
            rel="noreferrer noopener"
            className="mt-1 block truncate text-sm text-slate-300 underline decoration-slate-600 underline-offset-2 hover:text-teal-200"
            title={row.post_url}
          >
            {row.post_url}
          </a>
        </div>
        <StatePill state={row.state} />
      </div>

      {row.state === "confirmed" ? (
        <div className="space-y-3 rounded-lg border border-amber-400/30 bg-amber-400/10 p-4">
          <p className="text-sm text-amber-100">
            Confirmed, but the clock has not started. Drafting the notice creates
            a PDF and starts the enforcement deadline. Nothing is filed.
          </p>
          <button
            type="button"
            onClick={startNotice}
            disabled={busy}
            className="rounded-lg bg-amber-400 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-amber-300 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {busy ? "Drafting…" : "Create notice & start clock"}
          </button>
        </div>
      ) : (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-800 bg-slate-950/70 p-3">
            <a
              href={notice?.notice_pdf_url || `/notice_pdf/${row.id}`}
              target="_blank"
              rel="noreferrer noopener"
              className="text-sm font-semibold text-teal-200 underline underline-offset-2 hover:text-teal-100"
            >
              Open notice PDF ↗
            </a>
            <span className="text-xs text-slate-500">
              Draft for a human to review and submit
            </span>
          </div>

          {notice?.citations?.length ? (
            <details className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
              <summary className="cursor-pointer text-sm font-medium text-slate-300">
                Citations and their statuses
              </summary>
              <ul className="mt-2 space-y-1.5">
                {notice.citations.map((citation) => (
                  <li
                    key={citation.text}
                    className="text-xs leading-relaxed text-slate-400"
                  >
                    <span
                      className={`mr-2 rounded px-1.5 py-0.5 text-[10px] font-bold ${
                        citation.status === "VERIFY"
                          ? "bg-amber-400/15 text-amber-200"
                          : "bg-slate-700 text-slate-200"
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

      {resolved ? (
        <div className="rounded-lg border border-emerald-400/40 bg-emerald-400/10 p-4">
          <p className="text-base font-semibold text-emerald-200">
            Removed — the post is no longer live.
          </p>
          <p className="mt-1 text-sm text-emerald-100/80">
            The re-check resolved this case. No packet is needed.
          </p>
        </div>
      ) : (
        <>
          <Countdown dueAt={dueAt} />
          {escalated ? (
            <div className="rounded-lg border border-rose-400/40 bg-rose-400/10 p-3 text-sm text-rose-100">
              The post is still live. The case is escalated for a human to act on.
            </div>
          ) : null}
        </>
      )}

      {flash ? <p className="text-sm text-slate-300">{flash}</p> : null}
      {error ? <p className="text-sm text-rose-300">{error}</p> : null}

      <div className="flex flex-wrap items-center gap-3">
        {noticed ? (
          <button
            type="button"
            onClick={skipWait}
            disabled={busy}
            className="rounded-lg bg-teal-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-teal-400 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {busy ? "Re-checking…" : "Skip the 2-hour wait"}
          </button>
        ) : null}

        <PacketButton row={row} />

        <a
          href="tel:1930"
          className="rounded-lg border border-slate-700 px-4 py-2 text-sm font-semibold text-slate-200 hover:border-teal-400"
        >
          Call 1930
        </a>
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
    <section className="space-y-5">
      <div>
        <h2 className="text-2xl font-semibold">Enforce</h2>
        <p className="mt-1 text-sm text-slate-400">
          Draft the notice, watch the claimed deadline, and re-check whether the
          post is still live. A human submits every filing.
        </p>
      </div>

      {!userId ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 text-sm text-slate-400">
          Enroll first, then confirm a case.
          <button
            type="button"
            onClick={() => goTo("enroll")}
            className="ml-2 font-semibold text-teal-300 underline underline-offset-2"
          >
            Go to Enroll
          </button>
        </div>
      ) : null}

      {userId && active.length === 0 ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 text-sm text-slate-400">
          No confirmed cases yet.
          <button
            type="button"
            onClick={() => goTo("review")}
            className="ml-2 font-semibold text-teal-300 underline underline-offset-2"
          >
            Go to Review
          </button>
        </div>
      ) : null}

      <div className="space-y-4">
        {active.map((row) => (
          <EnforceCard key={row.id} row={row} refreshCases={refreshCases} />
        ))}
      </div>
    </section>
  );
}
