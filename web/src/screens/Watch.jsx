import { useState } from "react";
import { listCases, scan } from "../api";

/**
 * STUB — owned by engineer A, who will replace this with the real Watch screen.
 * The shell passes userId, setUserId and goTo, plus cases/setCases.
 */
export default function Watch({ userId, setUserId, goTo, cases, setCases }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [lastScan, setLastScan] = useState(null);

  async function runScan() {
    if (!userId) {
      setError("Enroll first, then run the scan.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const result = await scan(userId);
      setLastScan(result);
      setCases(await listCases(userId));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="mx-auto max-w-2xl space-y-5">
      <div>
        <h2 className="text-2xl font-semibold">Watch</h2>
        <p className="mt-1 text-sm text-slate-400">
          A placeholder for engineer A. The scan reads only the offline corpus.
        </p>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={runScan}
            disabled={busy || !userId}
            className="rounded-lg bg-teal-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-teal-400 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {busy ? "Scanning…" : "Scan the offline corpus"}
          </button>
          <span className="text-xs text-slate-500">
            {cases.length} case{cases.length === 1 ? "" : "s"} in this account
          </span>
        </div>
        {lastScan ? (
          <p className="mt-3 text-sm text-slate-300">
            Scanned {lastScan.scanned} post{lastScan.scanned === 1 ? "" : "s"};
            found {lastScan.new_cases} new case
            {lastScan.new_cases === 1 ? "" : "s"}.
          </p>
        ) : null}
        {error ? <p className="mt-3 text-sm text-rose-300">{error}</p> : null}
        <div className="mt-4 flex gap-3">
          <button
            type="button"
            onClick={() => goTo("review")}
            disabled={!userId}
            className="rounded-lg border border-slate-700 px-4 py-2 text-sm text-slate-200 hover:border-teal-400 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Go to Review
          </button>
          <button
            type="button"
            onClick={() => setUserId(null)}
            className="rounded-lg px-3 py-2 text-sm text-slate-500 hover:text-slate-300"
          >
            Clear local user
          </button>
        </div>
      </div>
    </section>
  );
}
