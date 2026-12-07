import { useState } from "react";
import { enrollDemo } from "../api";

/**
 * STUB — owned by engineer A, who will replace this with the real Enroll screen.
 * The shell passes userId, setUserId and goTo, plus the shared case helpers.
 */
export default function Enroll({ userId, setUserId, goTo }) {
  const [name, setName] = useState("Demo user");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function demo() {
    setBusy(true);
    setError("");
    try {
      const result = await enrollDemo(name.trim() || "Demo user");
      setUserId(result.user_id);
      goTo("watch");
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="mx-auto max-w-2xl space-y-5">
      <div>
        <h2 className="text-2xl font-semibold">Enroll</h2>
        <p className="mt-1 text-sm text-slate-400">
          A placeholder for engineer A. Only a face embedding is stored; photos
          never leave the machine.
        </p>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
        <label className="block text-sm font-medium text-slate-300" htmlFor="name">
          Display name
        </label>
        <input
          id="name"
          value={name}
          onChange={(event) => setName(event.target.value)}
          className="mt-2 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm outline-none focus:border-teal-400"
          maxLength={200}
        />
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={demo}
            disabled={busy}
            className="rounded-lg bg-teal-500 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-teal-400 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {busy ? "Enrolling…" : "Use demo identity"}
          </button>
          {userId ? (
            <button
              type="button"
              onClick={() => goTo("watch")}
              className="rounded-lg border border-slate-700 px-4 py-2 text-sm text-slate-200 hover:border-teal-400"
            >
              Continue as user {userId}
            </button>
          ) : null}
          <span className="text-xs text-slate-500">
            {userId ? `Current user: ${userId}` : "No user enrolled yet"}
          </span>
        </div>
        {error ? <p className="mt-3 text-sm text-rose-300">{error}</p> : null}
      </div>
    </section>
  );
}
