import { useCallback, useEffect, useState } from "react";
import { listCases } from "./api";
import Home from "./screens/Home";
import Enroll from "./screens/Enroll";
import Watch from "./screens/Watch";
import Review from "./screens/Review";
import Enforce from "./screens/Enforce";
import Walkthrough from "./components/Walkthrough";

const STEPS = [
  { id: "enroll", label: "Enroll", note: "InsightFace" },
  { id: "watch", label: "Watch", note: "ArcFace" },
  { id: "review", label: "Review", note: "You decide" },
  { id: "enforce", label: "Enforce", note: "IT Rules · 1930" },
];

const SCREENS = {
  enroll: Enroll,
  watch: Watch,
  review: Review,
  enforce: Enforce,
};

const STORAGE_KEY = "parchahi.user_id";

function readStoredUserId() {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const value = Number(raw);
    return Number.isInteger(value) && value > 0 ? value : null;
  } catch {
    return null;
  }
}

function StepTimeline({ currentStep, goTo }) {
  const lastIndex = STEPS.length - 1;
  const span = 100 / STEPS.length;
  const lineLeft = span / 2;
  const lineWidth = 100 - span;
  const travelled = lastIndex === 0 ? 0 : (currentStep / lastIndex) * lineWidth;

  return (
    <nav
      aria-label="Progress"
      className="overflow-x-auto border-b border-[#ece8dc] px-6 py-6 sm:px-10 lg:px-12"
    >
      <ol className="relative flex min-w-[560px] items-start">
        <span
          aria-hidden="true"
          className="absolute top-[7px] h-px bg-[#dbd6c7]"
          style={{ left: `${lineLeft}%`, width: `${lineWidth}%` }}
        />
        <span
          aria-hidden="true"
          className="absolute top-[7px] h-px bg-[#15160f] transition-[width] duration-500 ease-out"
          style={{ left: `${lineLeft}%`, width: `${travelled}%` }}
        />
        {STEPS.map((step, index) => {
          const active = index === currentStep;
          const done = index < currentStep;
          return (
            <li key={step.id} className="relative z-10 flex-1">
              <button
                type="button"
                className="step-button group flex w-full flex-col items-center gap-2.5 text-center"
                onClick={() => goTo(step.id)}
                aria-current={active ? "step" : undefined}
              >
                <span
                  aria-hidden="true"
                  className="step-dot"
                  data-state={active ? "active" : done ? "done" : "next"}
                />
                <span
                  className={`step-label text-[13px] leading-none ${
                    active
                      ? "text-[#15160f]"
                      : done
                        ? "text-[#2f312a]"
                        : "text-[#6e7168]"
                  }`}
                >
                  {step.label}
                </span>
                <span className="eyebrow text-[9px] text-[#8b8e83]">{step.note}</span>
              </button>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

export default function App() {
  const [view, setView] = useState("home");
  const [screen, setScreen] = useState("enroll");
  const [tourOpen, setTourOpen] = useState(false);
  const [userId, setUserIdState] = useState(readStoredUserId);
  const [cases, setCases] = useState([]);

  const setUserId = useCallback((value) => {
    const next = value == null ? null : Number(value);
    setUserIdState(next);
    try {
      if (next) {
        window.localStorage.setItem(STORAGE_KEY, String(next));
      } else {
        window.localStorage.removeItem(STORAGE_KEY);
      }
    } catch {
      // Private browsing may block storage; the in-memory id still works.
    }
  }, []);

  const goTo = useCallback((next) => {
    if (SCREENS[next]) {
      setScreen(next);
      setView("app");
    }
  }, []);

  const startApp = useCallback(() => {
    setScreen("enroll");
    setView("app");
  }, []);

  const goHome = useCallback(() => setView("home"), []);

  useEffect(() => {
    window.scrollTo(0, 0);
  }, [view, screen]);

  const refreshCases = useCallback(
    async (id = userId) => {
      if (!id) {
        setCases([]);
        return [];
      }
      const rows = await listCases(id);
      setCases(rows);
      return rows;
    },
    [userId],
  );

  useEffect(() => {
    refreshCases().catch(() => {
      // A missing or deleted user should not block the shell.
    });
  }, [refreshCases]);

  const Screen = SCREENS[screen];
  const currentStep = STEPS.findIndex((step) => step.id === screen);

  return (
    <div className="flex min-h-screen flex-col">
      <header className="mx-auto flex w-full max-w-[1180px] items-center justify-between gap-4 px-5 py-5 sm:px-8">
        <button
          type="button"
          onClick={() => (view === "app" ? goHome() : window.scrollTo(0, 0))}
          className="flex items-baseline gap-3 text-left"
          aria-label={view === "app" ? "Back to Parchahi home" : "Parchahi"}
        >
          <span className="serif text-[24px] leading-none">Parchahi</span>
          <span className="hidden text-[11px] text-[#7d8076] sm:inline">
            deepfake protection
          </span>
        </button>

        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={() => setTourOpen(true)}
            className="hidden text-[11.5px] text-[#5f6258] underline decoration-[#c3bdae] underline-offset-4 transition hover:text-[#15160f] sm:inline"
          >
            How it works
          </button>
          <span className="eyebrow hidden text-[9.5px] text-[#73766c] md:inline">
            Helpline 1930 · IT Rules 2026
          </span>
          <span
            className="chip chip-ice"
            title="Nothing is filed automatically. There is no real submission path."
          >
            DRY RUN
          </span>
          <span className="chip chip-line hidden sm:inline-flex">LOCAL DEMO</span>
        </div>
      </header>

      {view === "home" ? (
        <div className="flex-1">
          <Home
            onStart={startApp}
            onTour={() => setTourOpen(true)}
            hasUser={Boolean(userId)}
          />
        </div>
      ) : (
        <div className="mx-auto w-full max-w-[1180px] flex-1 px-3 pb-10 sm:px-6">
          <main className="sheet overflow-hidden">
            <StepTimeline currentStep={currentStep} goTo={goTo} />

            <div className="px-6 py-8 sm:px-10 sm:py-10 lg:px-12 lg:py-12">
              <div key={screen} className="screen-enter">
                <Screen
                  userId={userId}
                  setUserId={setUserId}
                  goTo={goTo}
                  cases={cases}
                  setCases={setCases}
                  refreshCases={refreshCases}
                />
              </div>
            </div>
          </main>
        </div>
      )}

      <footer className="mx-auto flex w-full max-w-[1100px] flex-wrap items-center justify-between gap-2 px-3 pb-2 pt-5 text-[11px] text-[#7d8076]">
        <span>Parchahi · a local prototype</span>
        <span>Generated drafts — not legal advice. Nothing is filed automatically.</span>
      </footer>

      <Walkthrough open={tourOpen} onClose={() => setTourOpen(false)} />
    </div>
  );
}
