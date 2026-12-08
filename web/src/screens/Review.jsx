import { useMemo, useState } from "react";
import { confirm, mediaUrl } from "../api";

const VISIBLE_STATES = new Set(["found", "confirmed", "dismissed"]);

function ClusterBadge({ size }) {
  if (!size || size <= 1) return null;
  return <span className="chip chip-ice">{size} reposts · 1 case</span>;
}

function StatePill({ state }) {
  const map = {
    found: { label: "Found", className: "chip chip-amber" },
    confirmed: { label: "Confirmed", className: "chip chip-teal" },
    dismissed: { label: "Dismissed", className: "chip chip-line" },
  };
  const entry = map[state] || map.dismissed;
  return <span className={entry.className}>{entry.label}</span>;
}

function Answer({ label, hint, value, onChange }) {
  const base =
    "flex-1 rounded-lg border px-3 py-2 text-[13px] font-semibold transition focus:outline-none focus-visible:ring-2 focus-visible:ring-[#cce5ff]";
  const selectedYes = "border-[#15160f] bg-[#15160f] text-[#fbfaf5]";
  const selectedNo = "border-[#d8a49d] bg-[#fbe4e0] text-[#8c2a24]";
  const idle =
    "border-[#ded9cc] bg-white text-[#5f6258] hover:border-[#b9b3a4] hover:text-[#15160f]";

  return (
    <div className="rounded-xl border border-[#ece8dc] bg-[#faf8f1] p-3">
      <p className="text-[13px] font-semibold text-[#2d2f27]">{label}</p>
      {hint ? <p className="mt-0.5 text-[11px] text-[#8b8e83]">{hint}</p> : null}
      <div className="mt-2.5 flex gap-2" role="group" aria-label={label}>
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
      className={`panel overflow-hidden ${dismissed ? "opacity-80" : ""}`}
    >
      <div className="grid gap-0 md:grid-cols-[255px_minmax(0,1fr)]">
        <div className="relative min-h-[210px] border-b border-[#ece8dc] bg-[#f1efe8] md:border-b-0 md:border-r">
          {dismissed ? (
            <div className="grid h-full min-h-[210px] place-items-center p-6 text-center text-[12.5px] leading-relaxed text-[#8b8e83]">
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
                className={`h-full max-h-[320px] w-full object-cover ${
                  blurred ? "blur-preview" : ""
                }`}
              />
              {blurred ? (
                <div className="absolute inset-x-0 bottom-0 flex items-center justify-between gap-2 border-t border-[#ece8dc] bg-[#fcfbf7]/95 px-3 py-2">
                  <span className="mono text-[9px] uppercase tracking-[0.12em] text-[#7d8076]">
                    Server-blurred
                  </span>
                  <span className="chip chip-line">until you confirm</span>
                </div>
              ) : null}
            </>
          )}
        </div>

        <div className="space-y-4 p-4 sm:p-5">
          <div className="flex flex-wrap items-start justify-between gap-2">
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
            <div className="flex flex-wrap items-center gap-1.5">
              <ClusterBadge size={row.cluster_size} />
              <StatePill state={row.state} />
            </div>
          </div>

          {blurred ? (
            <form onSubmit={submit} className="space-y-3">
              <p className="text-[12.5px] leading-[1.65] text-[#5f6258]">
                Both answers are required. If either answer is “No”, the case is
                dismissed and no notice is sent.
              </p>
              <div className="grid gap-3 sm:grid-cols-2">
                <Answer
                  label="This is me"
                  hint="The face in the post is yours."
                  value={isMe}
                  onChange={setIsMe}
                />
                <Answer
                  label="Not consensual"
                  hint="You did not agree to this post."
                  value={nonConsensual}
                  onChange={setNonConsensual}
                />
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <button
                  type="submit"
                  disabled={!bothAnswered || busy}
                  className={`btn ${
                    bothYes
                      ? "btn-primary"
                      : "border-[#e6c2bb] bg-[#fdf1ee] text-[#a1332b] hover:bg-[#fbe4e0]"
                  }`}
                >
                  {busy
                    ? "Saving…"
                    : bothYes
                      ? "Confirm and continue"
                      : "Submit and dismiss"}
                </button>
                <span className="text-[11px] text-[#8b8e83]">
                  1 confirmation covers every copy of this image.
                </span>
              </div>
              {error ? (
                <p className="text-[12.5px] text-[#a1332b]" role="alert">
                  {error}
                </p>
              ) : null}
            </form>
          ) : null}

          {confirmed ? (
            <div className="rounded-xl border border-[#bcd9f4] bg-[#f4f9ff] p-4">
              <p className="eyebrow text-[#516c82]">Confirmed</p>
              <p className="mt-1.5 text-[13px] leading-[1.6] text-[#3f5260]">
                The original is now visible, and this case is ready for enforcement.
              </p>
              <button
                type="button"
                onClick={() => goTo("enforce")}
                className="btn btn-primary mt-3"
              >
                Continue to Enforce →
              </button>
            </div>
          ) : null}

          {dismissed ? (
            <p className="text-[12.5px] text-[#6c6f65]">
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
    <section>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="eyebrow">03 · Review</p>
          <h2 className="display mt-4 text-[46px] text-[#15160f] sm:text-[62px]">
            You decide.
          </h2>
          <p className="mt-5 max-w-[620px] text-[18px] leading-[1.62] text-[#4d5148] sm:text-[20px]">
            Matches stay blurred until you choose to look. Nothing is filed until you
            confirm it is you and it is not consensual.
          </p>
        </div>
        {confirmedCount > 0 ? (
          <button
            type="button"
            onClick={() => goTo("enforce")}
            className="btn btn-ghost"
          >
            Enforce {confirmedCount} confirmed case
            {confirmedCount === 1 ? "" : "s"} →
          </button>
        ) : null}
      </div>

      {!userId ? (
        <div className="panel mt-8 flex flex-wrap items-center gap-2 p-6 text-[13.5px] text-[#5f6258]">
          <span>Enroll first, then scan the corpus.</span>
          <button
            type="button"
            onClick={() => goTo("enroll")}
            className="link font-semibold text-[#15160f]"
          >
            Go to Enroll
          </button>
        </div>
      ) : null}

      {userId && visible.length === 0 ? (
        <div className="panel mt-8 flex flex-wrap items-center gap-2 p-6 text-[13.5px] text-[#5f6258]">
          <span>No cases to review yet.</span>
          <button
            type="button"
            onClick={() => goTo("watch")}
            className="link font-semibold text-[#15160f]"
          >
            Scan in Watch
          </button>
        </div>
      ) : null}

      {visible.length > 0 ? (
        <div className="mt-8 flex flex-wrap items-center justify-between gap-3">
          <p className="eyebrow">Your review queue</p>
          <p className="text-[11.5px] text-[#7d8076]">
            {visible.length} case{visible.length === 1 ? "" : "s"} shown · detector
            scores are hidden on purpose
          </p>
        </div>
      ) : null}

      <div className="mt-4 space-y-4">
        {visible.map((row) => (
          <CaseCard
            key={row.id}
            row={row}
            goTo={goTo}
            refreshCases={refreshCases}
          />
        ))}
      </div>

      {visible.length > 0 ? (
        <div className="mt-6 rounded-xl border-l-2 border-[#8fb6d6] bg-[#f4f9ff] px-4 py-3.5">
          <p className="eyebrow text-[#516c82]">Your confirmation is the decision</p>
          <p className="mt-1.5 max-w-[720px] text-[12.5px] leading-[1.65] text-[#3f5260]">
            A face match is one signal, not proof. Confirm only what you recognise as
            you. Nothing is filed automatically, and a human reviews every draft.
          </p>
        </div>
      ) : null}
    </section>
  );
}
