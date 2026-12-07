import { useMemo, useState } from "react";
import { confirm, mediaUrl } from "../api";

const VISIBLE_STATES = new Set(["found", "confirmed", "dismissed"]);

function ClusterBadge({ size }) {
  if (!size || size <= 1) return null;
  return (
    <span className="rounded-full border border-sky-400/40 bg-sky-400/10 px-2.5 py-1 text-[11px] font-semibold text-sky-200">
      {size} reposts, 1 case
    </span>
  );
}

function StatePill({ state }) {
  const styles = {
    found: "border-amber-400/40 bg-amber-400/10 text-amber-200",
    confirmed: "border-teal-400/40 bg-teal-400/10 text-teal-200",
    dismissed: "border-slate-600 bg-slate-800 text-slate-300",
  };
  return (
    <span
      className={`rounded-full border px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wider ${styles[state] || styles.dismissed}`}
    >
      {state}
    </span>
  );
}

function Answer({ label, value, onChange }) {
  const base =
    "rounded-lg border px-3 py-2 text-sm font-semibold transition focus:outline-none focus:ring-2 focus:ring-teal-400/60";
  const selectedYes =
    "border-teal-400 bg-teal-400/15 text-teal-100";
  const selectedNo =
    "border-rose-400 bg-rose-400/15 text-rose-100";
  const idle = "border-slate-700 bg-slate-950 text-slate-300 hover:border-slate-500";

  return (
    <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
      <p className="text-sm font-medium text-slate-200">{label}</p>
      <div className="mt-2 flex gap-2" role="group" aria-label={label}>
        <button
          type="button"
          aria-pressed={value === true}
          onClick={() => onChange(true)}
          className={`${base} ${value === true ? selectedYes : idle}`}
        >
          Yes
        </button>
        <button
          type="button"
          aria-pressed={value === false}
          onClick={() => onChange(false)}
          className={`${base} ${value === false ? selectedNo : idle}`}
        >
          No
        </button>
      </div>
    </div>
  );
}

function CaseCard({ row, goTo, refreshCases }) {
  const [isMe, setIsMe] = useState(null);
  const [nonConsensual, setNonConsensual] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const bothAnswered = isMe !== null && nonConsensual !== null;
  const bothYes = isMe === true && nonConsensual === true;
  const blurred = row.state === "found";
  const confirmed = row.state === "confirmed";
  const dismissed = row.state === "dismissed";

  async function submit(event) {
    event.preventDefault();
    if (!bothAnswered || busy) return;
    setBusy(true);
    setError("");
    try {
      await confirm(row.id, isMe, nonConsensual);
      await refreshCases();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <article
      className={`overflow-hidden rounded-xl border bg-slate-900/60 ${
        dismissed ? "border-slate-800 opacity-80" : "border-slate-700"
      }`}
    >
      <div className="grid gap-0 md:grid-cols-[minmax(0,15rem)_1fr]">
        <div className="relative min-h-44 bg-slate-950">
          {dismissed ? (
            <div className="grid h-full place-items-center p-6 text-center text-sm text-slate-500">
              Dismissed. The image is hidden and no notice was sent.
            </div>
          ) : (
            <>
              <img
                src={`${mediaUrl(row.id)}?v=${row.state}`}
                alt={
                  blurred
                    ? "Server-blurred preview of the reported post"
                    : "Reported post, shown after confirmation"
                }
                className={`h-full max-h-72 w-full object-cover ${
                  blurred ? "scale-105 blur-2xl" : ""
                }`}
              />
              {blurred ? (
                <div className="absolute inset-x-0 bottom-0 bg-slate-950/80 px-3 py-2 text-center text-xs font-medium text-slate-300">
                  Blurred by the server until you confirm
                </div>
              ) : null}
            </>
          )}
        </div>

        <div className="space-y-4 p-4">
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
            <div className="flex flex-wrap items-center gap-2">
              <ClusterBadge size={row.cluster_size} />
              <StatePill state={row.state} />
            </div>
          </div>

          {blurred ? (
            <form onSubmit={submit} className="space-y-3">
              <p className="text-sm text-slate-400">
                Both answers are required. If either answer is “No”, the case is
                dismissed and no notice is sent.
              </p>
              <div className="grid gap-3 sm:grid-cols-2">
                <Answer label="This is me" value={isMe} onChange={setIsMe} />
                <Answer
                  label="Not consensual"
                  value={nonConsensual}
                  onChange={setNonConsensual}
                />
              </div>
              <button
                type="submit"
                disabled={!bothAnswered || busy}
                className={`rounded-lg px-4 py-2 text-sm font-semibold disabled:cursor-not-allowed disabled:opacity-40 ${
                  bothYes
                    ? "bg-teal-500 text-slate-950 hover:bg-teal-400"
                    : "bg-rose-500 text-white hover:bg-rose-400"
                }`}
              >
                {busy
                  ? "Saving…"
                  : bothYes
                    ? "Confirm and continue"
                    : "Submit and dismiss"}
              </button>
              {error ? <p className="text-sm text-rose-300">{error}</p> : null}
            </form>
          ) : null}

          {confirmed ? (
            <div className="space-y-3 rounded-lg border border-teal-400/30 bg-teal-400/10 p-3">
              <p className="text-sm text-teal-100">
                Confirmed. The original is now visible, and this case is ready for
                enforcement.
              </p>
              <button
                type="button"
                onClick={() => goTo("enforce")}
                className="rounded-lg bg-teal-400 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-teal-300"
              >
                Continue to Enforce →
              </button>
            </div>
          ) : null}

          {dismissed ? (
            <p className="text-sm text-slate-400">
              No notice will be drafted from this case.
            </p>
          ) : null}
        </div>
      </div>
    </article>
  );
}

export default function Review({ userId, goTo, cases, refreshCases }) {
  const visible = useMemo(
    () => cases.filter((row) => VISIBLE_STATES.has(row.state)),
    [cases],
  );
  const confirmedCount = visible.filter(
    (row) => row.state === "confirmed",
  ).length;

  return (
    <section className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold">Review</h2>
          <p className="mt-1 text-sm text-slate-400">
            Your confirmation is the decision. Detector scores are never shown.
          </p>
        </div>
        {confirmedCount > 0 ? (
          <button
            type="button"
            onClick={() => goTo("enforce")}
            className="rounded-lg border border-teal-400/50 bg-teal-400/10 px-4 py-2 text-sm font-semibold text-teal-100 hover:bg-teal-400/20"
          >
            Enforce {confirmedCount} confirmed case
            {confirmedCount === 1 ? "" : "s"} →
          </button>
        ) : null}
      </div>

      {!userId ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 text-sm text-slate-400">
          Enroll first, then scan the corpus.
          <button
            type="button"
            onClick={() => goTo("enroll")}
            className="ml-2 font-semibold text-teal-300 underline underline-offset-2"
          >
            Go to Enroll
          </button>
        </div>
      ) : null}

      {userId && visible.length === 0 ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-6 text-sm text-slate-400">
          No cases to review yet.
          <button
            type="button"
            onClick={() => goTo("watch")}
            className="ml-2 font-semibold text-teal-300 underline underline-offset-2"
          >
            Scan in Watch
          </button>
        </div>
      ) : null}

      <div className="space-y-4">
        {visible.map((row) => (
          <CaseCard
            key={row.id}
            row={row}
            goTo={goTo}
            refreshCases={refreshCases}
          />
        ))}
      </div>
    </section>
  );
}
