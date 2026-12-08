const BURST_LINES = Array.from({ length: 76 }, (_, index) => {
  const angle = (index / 76) * Math.PI * 2 + (index % 4) * 0.008;
  const inner = 165 + (index % 7) * 17;
  const outer = 455 + (index % 9) * 44;
  return {
    x1: Math.cos(angle) * inner,
    y1: Math.sin(angle) * inner,
    x2: Math.cos(angle) * outer,
    y2: Math.sin(angle) * outer,
    opacity: 0.16 + (index % 5) * 0.07,
  };
});

export default function Home({ onStart, onTour, hasUser }) {
  return (
    <section className="relative flex min-h-[calc(100vh-138px)] items-center justify-center overflow-hidden px-5 pb-16 pt-6 sm:px-8">
      <svg
        viewBox="-800 -800 1600 1600"
        className="pointer-events-none absolute left-1/2 top-1/2 h-[168vmin] w-[168vmin] -translate-x-1/2 -translate-y-1/2 text-[#7e8378]"
        aria-hidden="true"
      >
        <g
          className="burst-group"
          stroke="currentColor"
          strokeWidth="1.15"
          strokeLinecap="round"
        >
          {BURST_LINES.map((line, index) => (
            <line
              key={index}
              x1={line.x1}
              y1={line.y1}
              x2={line.x2}
              y2={line.y2}
              opacity={line.opacity}
            />
          ))}
        </g>
      </svg>

      <div className="pointer-events-none absolute left-1/2 top-1/2 h-[560px] w-[560px] -translate-x-1/2 -translate-y-1/2 rounded-full bg-[radial-gradient(circle,rgba(252,251,247,0.98)_0%,rgba(252,251,247,0.82)_42%,rgba(252,251,247,0.2)_68%,transparent_76%)]" />

      <div className="relative z-10 mx-auto max-w-[780px] text-center">
        <p className="eyebrow hero-rise">Parchahi · deepfake protection</p>

        <h1 className="display hero-rise hero-delay-1 mt-5 text-[clamp(68px,13vw,140px)] leading-[0.84] text-[#15160f]">
          Parchahi
        </h1>

        <p className="hero-rise hero-delay-2 mx-auto mt-8 max-w-[640px] text-[18px] leading-[1.6] text-[#4d5148] sm:text-[20px]">
          An AI agent that watches for deepfakes of you, lets you confirm what is
          real, and drafts the takedown under India&rsquo;s IT Rules &mdash; with the
          enforcement clock in view.
        </p>

        <div className="hero-rise hero-delay-3 mt-9 flex flex-wrap items-center justify-center gap-3">
          <button type="button" className="btn btn-primary px-7 py-3" onClick={onStart}>
            {hasUser ? "Continue demo" : "Get started"}
          </button>
          <button type="button" className="btn btn-ghost px-5 py-3" onClick={onTour}>
            See how it works in 30 seconds
          </button>
        </div>

        <p className="hero-rise hero-delay-4 mt-10 text-[11.5px] leading-relaxed text-[#7d8076]">
          Runs on this machine &middot; 8 seeded posts &middot; nothing is filed
          automatically
        </p>
      </div>

      <div className="absolute inset-x-0 bottom-5 hidden text-center sm:block">
        <span className="eyebrow text-[8.5px] text-[#9a9d91]">
          Helpline 1930 &middot; IT Rules 2026
        </span>
      </div>
    </section>
  );
}
