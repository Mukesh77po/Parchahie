import { useEffect, useRef, useState } from "react";

const STEPS = [
  {
    key: "enroll",
    label: "Enroll",
    note: "InsightFace",
    eyebrow: "1 · Enroll",
    title: "Enroll once.",
    body: "Three to five selfies become a 512-number face print. The model runs here; the photos are deleted as soon as the print exists.",
    pill: "0 photos kept",
    tech: "InsightFace · ArcFace",
  },
  {
    key: "watch",
    label: "Watch",
    note: "ArcFace",
    eyebrow: "2 · Watch",
    title: "Watch the corpus.",
    body: "One local scan compares every seeded post with the face print. Below 0.30 the match is dropped, so only close matches become cases.",
    pill: "8 posts → 2 matches",
    tech: "Cosine similarity · 0.30 cutoff",
  },
  {
    key: "review",
    label: "Review",
    note: "You decide",
    eyebrow: "3 · Review",
    title: "You decide.",
    body: "Matches stay blurred until you choose to look. Nothing moves until you confirm it is you and that it is not consensual.",
    pill: "1 confirm covers every copy",
    tech: "Human-in-the-loop review",
  },
  {
    key: "enforce",
    label: "Enforce",
    note: "IT Rules · 1930",
    eyebrow: "4 · Enforce",
    title: "On the clock.",
    body: "Parchahi drafts the notice and starts the claimed removal deadline. At the end it checks again: resolved if the post is down, escalated if it is still up.",
    pill: "2 hours · claimed deadline",
    tech: "IT Rules 2026 · Helpline 1930 · VERIFY",
  },
];

const STEP_MS = 7500;
const TOTAL_MS = STEPS.length * STEP_MS;

const PRINT_BARS = [
  38, 64, 22, 74, 48, 88, 30, 58, 92, 44, 68, 26, 80, 54, 34, 72, 46, 96, 28,
  62, 40, 84, 52, 24, 76, 36, 90, 42, 66, 32, 78, 50, 20, 70, 56, 86, 30, 60,
];

function PersonIcon() {
  return (
    <svg
      width="20"
      height="20"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.3"
      strokeLinecap="round"
      aria-hidden="true"
    >
      <circle cx="12" cy="8.5" r="3.2" />
      <path d="M5.5 20c.7-3.5 3.3-5.4 6.5-5.4s5.8 1.9 6.5 5.4" />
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

function SearchIcon() {
  return (
    <svg
      width="15"
      height="15"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      aria-hidden="true"
    >
      <circle cx="11" cy="11" r="6.5" />
      <path d="m16 16 4.5 4.5" />
    </svg>
  );
}

function CheckIcon() {
  return (
    <svg
      width="11"
      height="11"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="3"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="m5 12 4.5 4.5L19 7" />
    </svg>
  );
}

function EnrollVisual() {
  return (
    <div className="w-full">
      <div className="flex flex-wrap items-center gap-3 sm:gap-4">
        <div className="grid grid-cols-2 gap-2">
          {[0, 1, 2, 3].map((index) => (
            <div
              key={index}
              className="tour-tile grid h-14 w-14 place-items-center rounded-md border border-[#d7d1c2] bg-white text-[#6c6f65] sm:h-16 sm:w-16"
              style={{ animationDelay: `${index * 0.26}s` }}
            >
              <PersonIcon />
            </div>
          ))}
        </div>

        <span className="text-[#9a9d91]" aria-hidden="true">
          <ArrowIcon />
        </span>

        <div className="min-w-[150px] flex-1 rounded-lg border border-[#ded9cc] bg-white p-3">
          <div className="flex h-20 items-end gap-[3px]">
            {PRINT_BARS.map((height, index) => (
              <span
                key={index}
                className="tour-bar w-[3px] flex-1 rounded-[1px] bg-[#15160f]"
                style={{
                  height: `${height}%`,
                  animationDelay: `${index * 0.045}s`,
                }}
              />
            ))}
          </div>
          <p className="mono mt-2 text-[9px] uppercase tracking-[0.14em] text-[#7d8076]">
            Face print · 512 numbers
          </p>
        </div>
      </div>

      <div className="mt-5 flex flex-wrap gap-2">
        <span className="chip chip-ice">PHOTOS DELETED IMMEDIATELY</span>
        <span className="chip chip-line">0 photos kept</span>
      </div>
    </div>
  );
}

function WatchVisual() {
  return (
    <div className="w-full">
      <div className="flex items-center gap-2 rounded-lg border border-[#ded9cc] bg-white px-3 py-2.5 text-[#5f6258]">
        <SearchIcon />
        <span className="mono text-[10.5px]">8 seeded posts · one local scan</span>
      </div>

      <div className="relative mt-3 overflow-hidden rounded-lg border border-[#ded9cc] bg-white p-2">
        <div className="scan-line pointer-events-none absolute inset-x-0 top-0 h-9 bg-gradient-to-b from-transparent via-[#cce5ff]/80 to-transparent" />
        <div className="grid grid-cols-4 gap-2">
          {Array.from({ length: 8 }, (_, index) => {
            const matched = index === 0 || index === 2;
            return (
              <div
                key={index}
                className={`tour-hatch relative aspect-square rounded border ${
                  matched ? "border-[#8fb6d6]" : "border-[#e5e0d3]"
                }`}
              >
                {matched ? (
                  <span className="pop-in absolute left-1 top-1 rounded bg-[#cce5ff] px-1 py-0.5 text-[#082f49]">
                    <span className="mono text-[8px]">
                      {index === 0 ? "0.986" : "0.955"} · you
                    </span>
                  </span>
                ) : null}
              </div>
            );
          })}
        </div>
      </div>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        <span className="mono text-[10px] text-[#7d8076]">8 checked · 2 matches</span>
        <span className="chip chip-line">One signal only</span>
      </div>
    </div>
  );
}

function ReviewVisual() {
  return (
    <div className="w-full">
      <div className="grid gap-4 sm:grid-cols-[150px_minmax(0,1fr)] sm:items-center">
        <div className="relative h-[180px] overflow-hidden rounded-lg border border-[#ded9cc] bg-[#ece9df]">
          <div className="tour-hatch absolute inset-0 opacity-70 blur-[5px]" />
          <div className="absolute inset-0 bg-[#fcfbf7]/25" />
          <span className="chip chip-line absolute left-2 top-2">Blurred</span>
        </div>

        <div className="space-y-2">
          <div className="check-in flex items-center justify-between rounded-lg border border-[#ded9cc] bg-white px-3 py-2.5">
            <span className="text-[12.5px] text-[#34372e]">This is me</span>
            <span className="grid h-5 w-5 place-items-center rounded-full bg-[#15160f] text-[#fbfaf5]">
              <CheckIcon />
            </span>
          </div>
          <div className="check-in check-delay-1 flex items-center justify-between rounded-lg border border-[#ded9cc] bg-white px-3 py-2.5">
            <span className="text-[12.5px] text-[#34372e]">Not consensual</span>
            <span className="grid h-5 w-5 place-items-center rounded-full bg-[#15160f] text-[#fbfaf5]">
              <CheckIcon />
            </span>
          </div>
          <div className="pop-in pop-delay-2 inline-block">
            <span className="chip chip-teal">CONFIRMED · 2 COPIES</span>
          </div>
        </div>
      </div>

      <div className="mt-4 rounded-lg border border-[#bcd9f4] bg-[#f4f9ff] px-3 py-2.5 text-[11px] leading-relaxed text-[#3f5260]">
        One confirmation covers every copy of this image.
      </div>
    </div>
  );
}

function EnforceVisual() {
  return (
    <div className="w-full">
      <div className="flex flex-wrap items-center gap-4">
        <div className="min-w-[170px] flex-1 rounded-lg border border-[#ded9cc] bg-white p-4">
          <p className="eyebrow text-[8.5px]">TAKE IT DOWN NOTICE</p>
          <p className="serif mt-1.5 text-[26px] leading-none text-[#15160f]">
            Rule 3(2)(b)
          </p>
          <p className="mt-2 text-[11px] text-[#6c6f65]">
            e-signed · IT Rules 2026
          </p>
          <div className="mt-3">
            <span className="chip chip-ice">Checks again at the deadline</span>
          </div>
        </div>

        <div className="clock-ring grid h-[108px] w-[108px] place-items-center rounded-full border border-[#15160f] bg-white">
          <div className="text-center">
            <p className="mono text-[28px] leading-none text-[#15160f]">02h</p>
            <p className="eyebrow mt-1 text-[7.5px]">NCII clock</p>
          </div>
        </div>
      </div>

      <div className="mt-4 flex flex-wrap gap-2">
        <span className="pop-in chip chip-teal">Removed: resolved</span>
        <span className="pop-in pop-delay-2 chip chip-amber">
          Still up: 1930 report
        </span>
      </div>
    </div>
  );
}

const VISUALS = {
  enroll: EnrollVisual,
  watch: WatchVisual,
  review: ReviewVisual,
  enforce: EnforceVisual,
};

function formatTime(elapsed) {
  const seconds = Math.min(30, Math.floor(elapsed / 1000));
  return `0:${String(seconds).padStart(2, "0")}`;
}

export default function Walkthrough({ open, onClose }) {
  const [step, setStep] = useState(0);
  const [elapsed, setElapsed] = useState(0);
  const [playing, setPlaying] = useState(false);
  const closeRef = useRef(null);

  // Start from the top every time the dialog opens.
  useEffect(() => {
    if (!open) return;
    setStep(0);
    setElapsed(0);
    setPlaying(true);
  }, [open]);

  // One 100 ms ticker drives both the scrubber and the step changes.
  useEffect(() => {
    if (!open || !playing) return undefined;
    const timer = window.setInterval(() => {
      setElapsed((current) => Math.min(TOTAL_MS, current + 100));
    }, 100);
    return () => window.clearInterval(timer);
  }, [open, playing]);

  useEffect(() => {
    setStep(Math.min(STEPS.length - 1, Math.floor(elapsed / STEP_MS)));
    if (elapsed >= TOTAL_MS) setPlaying(false);
  }, [elapsed]);

  // Lock the page behind the dialog.
  useEffect(() => {
    if (!open) return undefined;
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previous;
    };
  }, [open]);

  useEffect(() => {
    if (!open) return undefined;
    const timer = window.setTimeout(() => closeRef.current?.focus(), 60);
    return () => window.clearTimeout(timer);
  }, [open]);

  function togglePlay() {
    if (playing) {
      setPlaying(false);
      return;
    }
    if (elapsed >= TOTAL_MS) {
      setElapsed(0);
      setStep(0);
    }
    setPlaying(true);
  }

  function restart() {
    setElapsed(0);
    setStep(0);
    setPlaying(true);
  }

  function jumpTo(index) {
    setPlaying(false);
    setStep(index);
    setElapsed(index * STEP_MS);
  }

  function seek(value) {
    setPlaying(false);
    setElapsed(value);
  }

  useEffect(() => {
    if (!open) return undefined;

    function onKey(event) {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
      } else if (event.code === "Space" || event.key === " ") {
        event.preventDefault();
        togglePlay();
      } else if (event.key === "ArrowRight") {
        event.preventDefault();
        jumpTo(Math.min(STEPS.length - 1, step + 1));
      } else if (event.key === "ArrowLeft") {
        event.preventDefault();
        jumpTo(Math.max(0, step - 1));
      }
    }

    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  if (!open) return null;

  const active = STEPS[step];
  const Visual = VISUALS[active.key];
  const progress = Math.min(100, (elapsed / TOTAL_MS) * 100);
  const lineWidth = 100 - 100 / STEPS.length;
  const lineLeft = 50 / STEPS.length;
  const travelled = STEPS.length === 1 ? 0 : (step / (STEPS.length - 1)) * lineWidth;

  return (
    <div
      className="fixed inset-0 z-50 overflow-y-auto bg-[#f1eee4]/95 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label="How Parchahi works in 30 seconds"
    >
      <div className="flex min-h-full items-center justify-center p-3 sm:p-6">
        <div className="w-full max-w-[1120px] overflow-hidden rounded-2xl border border-[#e1dccd] bg-[#fcfbf7] shadow-[0_30px_100px_-40px_rgba(21,22,15,0.6)]">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#ece8dc] px-5 py-3.5 sm:px-8">
            <div className="flex items-center gap-3">
              <span className="serif text-[19px] leading-none">Parchahi</span>
              <span className="chip chip-ice">30-second walkthrough</span>
            </div>
            <button
              ref={closeRef}
              type="button"
              onClick={onClose}
              className="btn btn-quiet px-3 py-1.5 text-[12px]"
            >
              Close ×
            </button>
          </div>

          <nav
            aria-label="Walkthrough steps"
            className="border-b border-[#ece8dc] px-5 py-5 sm:px-8"
          >
            <div className="relative flex min-w-[460px] items-start overflow-x-auto">
              <span
                aria-hidden="true"
                className="absolute top-[5px] h-px bg-[#dcd7c8]"
                style={{ left: `${lineLeft}%`, width: `${lineWidth}%` }}
              />
              <span
                aria-hidden="true"
                className="absolute top-[5px] h-px bg-[#15160f] transition-[width] duration-500 ease-out"
                style={{ left: `${lineLeft}%`, width: `${travelled}%` }}
              />
              {STEPS.map((item, index) => {
                const isActive = index === step;
                const done = index <= step;
                return (
                  <button
                    key={item.key}
                    type="button"
                    onClick={() => jumpTo(index)}
                    aria-current={isActive ? "step" : undefined}
                    className="group relative z-10 flex flex-1 flex-col items-center gap-2 text-center"
                  >
                    <span
                      aria-hidden="true"
                      className={`h-2.5 w-2.5 rounded-full ring-4 ring-[#fcfbf7] transition-colors ${
                        done
                          ? "bg-[#15160f]"
                          : "border border-[#c3bdae] bg-white"
                      }`}
                    />
                    <span
                      className={`text-[12px] leading-none ${
                        isActive
                          ? "font-semibold text-[#15160f]"
                          : "text-[#6c6f65] group-hover:text-[#15160f]"
                      }`}
                    >
                      {item.label}
                    </span>
                    <span className="eyebrow text-[8px] text-[#9a9d91]">
                      {item.note}
                    </span>
                  </button>
                );
              })}
            </div>
          </nav>

          <div className="grid gap-8 px-5 py-8 sm:px-8 lg:grid-cols-12 lg:gap-10 lg:py-10">
            <div className="flex min-h-[290px] items-center justify-center rounded-xl border border-[#e1dccd] bg-[#f7f5ee] p-4 sm:p-6 lg:col-span-7">
              <div key={active.key} className="tour-enter w-full">
                <Visual />
              </div>
            </div>

            <div className="flex flex-col justify-center lg:col-span-5">
              <div key={active.key} className="tour-stagger">
                <p className="eyebrow">{active.eyebrow}</p>
                <h3 className="display mt-3 text-[34px] leading-[0.98] text-[#15160f] sm:text-[42px]">
                  {active.title}
                </h3>
                <p className="mt-4 text-[14px] leading-[1.65] text-[#4d5148]">
                  {active.body}
                </p>
                <p className="mt-4 inline-block bg-[#cce5ff] px-2 py-1 text-[15px] font-medium text-[#082f49]">
                  {active.pill}
                </p>
                <p className="mt-4">
                  <span className="chip chip-line">{active.tech}</span>
                </p>
              </div>
            </div>
          </div>

          <div className="border-t border-[#ece8dc] px-5 py-4 sm:px-8">
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={togglePlay}
                className="btn btn-primary min-w-[92px] px-4 py-2 text-[13px]"
              >
                {playing ? "Pause" : "Play 30s"}
              </button>
              <button
                type="button"
                onClick={restart}
                className="btn btn-ghost px-4 py-2 text-[13px]"
              >
                Restart
              </button>

              <input
                type="range"
                min={0}
                max={TOTAL_MS}
                step={100}
                value={elapsed}
                onChange={(event) => seek(Number(event.target.value))}
                aria-label="Walkthrough position"
                className="tour-range min-w-[140px] flex-1"
                style={{
                  background: `linear-gradient(to right, #15160f ${progress}%, #dcd7c8 ${progress}%)`,
                }}
              />

              <span className="mono text-[10.5px] text-[#6c6f65]">
                {formatTime(elapsed)} / 0:30
              </span>
              <span className="chip chip-line">
                {step + 1} / {STEPS.length}
              </span>
            </div>
            <p className="mt-2 text-[10px] text-[#9a9d91]">
              Space plays · ← → steps · Esc exits
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
