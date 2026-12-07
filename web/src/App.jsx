import { useCallback, useEffect, useState } from "react";
import { listCases } from "./api";
import Enroll from "./screens/Enroll";
import Watch from "./screens/Watch";
import Review from "./screens/Review";
import Enforce from "./screens/Enforce";

const STEPS = [
  { id: "enroll", label: "Enroll" },
  { id: "watch", label: "Watch" },
  { id: "review", label: "Review" },
  { id: "enforce", label: "Enforce" },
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

export default function App() {
  const [screen, setScreen] = useState("enroll");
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
    }
  }, []);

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
    <div className="flex min-h-screen flex-col bg-slate-950 text-slate-100">
      <header className="sticky top-0 z-10 border-b border-slate-800 bg-slate-900/85 backdrop-blur">
        <div className="mx-auto flex w-full max-w-5xl flex-col gap-3 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-3">
            <div className="grid h-9 w-9 place-items-center rounded-lg bg-teal-500 font-black text-slate-950">
              P
            </div>
            <div>
              <h1 className="text-base font-semibold tracking-tight">Parchahi</h1>
              <p className="text-xs text-slate-400">The enforcement clock</p>
            </div>
            <span
              className="ml-1 rounded-full border border-amber-400/60 bg-amber-400/10 px-2.5 py-1 text-[11px] font-bold uppercase tracking-widest text-amber-300"
              title="Nothing is filed automatically. There is no real submission path."
            >
              DRY RUN
            </span>
          </div>

          <nav aria-label="Progress" className="flex flex-wrap items-center gap-1.5">
            {STEPS.map((step, index) => {
              const active = index === currentStep;
              const done = index < currentStep;
              return (
                <button
                  key={step.id}
                  type="button"
                  onClick={() => goTo(step.id)}
                  aria-current={active ? "step" : undefined}
                  className={[
                    "flex items-center gap-1.5 rounded-md px-2 py-1 text-xs transition hover:bg-slate-800",
                    active
                      ? "bg-teal-400/15 text-teal-200 ring-1 ring-teal-400/40"
                      : done
                        ? "text-slate-300"
                        : "text-slate-500",
                  ].join(" ")}
                >
                  <span
                    className={[
                      "grid h-5 w-5 place-items-center rounded-full text-[10px] font-bold",
                      active
                        ? "bg-teal-400 text-slate-950"
                        : done
                          ? "bg-slate-600 text-slate-100"
                          : "bg-slate-800 text-slate-400",
                    ].join(" ")}
                  >
                    {index + 1}
                  </span>
                  {step.label}
                  {index < STEPS.length - 1 ? (
                    <span aria-hidden="true" className="pl-1 text-slate-700">
                      →
                    </span>
                  ) : null}
                </button>
              );
            })}
          </nav>
        </div>
      </header>

      <main className="mx-auto w-full max-w-5xl flex-1 px-4 py-6">
        <Screen
          userId={userId}
          setUserId={setUserId}
          goTo={goTo}
          cases={cases}
          setCases={setCases}
          refreshCases={refreshCases}
        />
      </main>

      <footer className="border-t border-slate-900 px-4 py-4 text-center text-xs text-slate-500">
        Generated drafts — not legal advice. Nothing is filed automatically.
      </footer>
    </div>
  );
}
