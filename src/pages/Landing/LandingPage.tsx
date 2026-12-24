import { useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import gsap from 'gsap';
import { ArrowDown, ArrowRight, ArrowUpRight, Layers3, Menu, ShieldAlert } from 'lucide-react';
import { usePlatformStore } from '../../stores/platformStore';

const ARCHITECTURE_STAGES = [
  {
    step: '01',
    name: 'Weather & Map Data',
    flow: '64×64 terrain (100m), wind stations & multi-source feeds → Stage 02',
    detail: '64×64 terrain map, weather stations, fuel moisture, past fires, and field sensors.',
  },
  {
    step: '02',
    name: 'Data Cleaning',
    flow: 'Unit normalization (ft→m, km/h→m/s) & -999 sentinel removal → Stage 03',
    detail: 'Fixes missing values, removes duplicate records, aligns units, and filters faulty readings.',
  },
  {
    step: '03',
    name: 'Smart Models',
    flow: 'Causal Bayes-conditional spreads (available_step <= cutoff) → Stage 04',
    detail: 'Combines terrain fire physics with historical test fires while blocking future data leaks.',
  },
  {
    step: '04',
    name: 'Clear Visual Maps',
    flow: 'Observed / Estimated / Epistemic Unknown Confidence Lens → Stage 05',
    detail: 'Fast 64×64 heatmaps, 3D terrain views, and clear labels for unmeasured areas.',
  },
  {
    step: '05',
    name: 'Strategy Testing',
    flow: 'Common-seed paired baseline vs intervention containment runs → Stage 06',
    detail: 'Compares no-action baseline against guided containment plans under identical weather.',
  },
  {
    step: '06',
    name: 'Crew Support',
    flow: 'Constraint-checked dispatch ETAs, cooldowns & auditable exports',
    detail: 'Ranks fire targets, flags low-confidence zones, and exports clear summary reports.',
  },
];

// Deterministic compact 8x8 blackout telemetry schematic cell states
const SCHEMATIC_CELLS = [
  'obs', 'obs', 'dark', 'dark', 'dark', 'obs', 'obs', 'obs',
  'obs', 'obs', 'fire', 'dark', 'dark', 'conf', 'obs', 'obs',
  'obs', 'fire', 'crit', 'fire', 'dark', 'obs', 'obs', 'obs',
  'obs', 'obs', 'fire', 'conf', 'fire', 'obs', 'dark', 'dark',
  'dark', 'obs', 'obs', 'fire', 'fire', 'obs', 'dark', 'dark',
  'dark', 'dark', 'obs', 'obs', 'obs', 'obs', 'obs', 'obs',
  'obs', 'obs', 'obs', 'obs', 'dark', 'dark', 'obs', 'obs',
  'obs', 'obs', 'obs', 'obs', 'dark', 'dark', 'obs', 'obs',
] as const;

export default function LandingPage() {
  const { reducedMotion } = usePlatformStore();
  const [menuOpen, setMenuOpen] = useState(false);
  const [activeStage, setActiveStage] = useState(0);
  const [autoPlayStages, setAutoPlayStages] = useState(true);
  const copyRef = useRef<HTMLDivElement | null>(null);

  const allowMotion = useMemo(() => {
    if (reducedMotion) return false;
    if (typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) {
      return false;
    }
    return true;
  }, [reducedMotion]);

  const canRevealInView = allowMotion && typeof window !== 'undefined' && 'IntersectionObserver' in window;

  useEffect(() => {
    const el = copyRef.current;
    if (!el || !allowMotion) {
      return;
    }
    const ctx = gsap.context(() => {
      gsap.fromTo(
        el,
        { opacity: 0, x: -32 },
        { opacity: 1, x: 0, duration: 1.05, ease: 'power3.out', delay: 0.15 },
      );
    }, copyRef);
    return () => ctx.revert();
  }, [allowMotion]);

  useEffect(() => {
    if (!allowMotion || !autoPlayStages) return;
    const id = window.setInterval(() => {
      setActiveStage((prev) => (prev + 1) % ARCHITECTURE_STAGES.length);
    }, 2600);
    return () => window.clearInterval(id);
  }, [allowMotion, autoPlayStages]);

  const revealProps = (delay = 0) =>
    canRevealInView
      ? {
          initial: { opacity: 0, y: 20 },
          whileInView: { opacity: 1, y: 0 },
          viewport: { once: true, amount: 0.14 },
          transition: { duration: 0.55, ease: 'easeOut' as const, delay },
        }
      : {};

  const stage = ARCHITECTURE_STAGES[activeStage];

  return (
    <div className="min-h-screen bg-[#0B100D] text-[#F3F1E7] font-sans selection:bg-[#F97316]/30 overflow-x-clip">
      {/* Navigation */}
      <header className="fixed top-0 inset-x-0 z-30 h-20 border-b border-[#F3F1E7]/10 bg-gradient-to-b from-[#0B100D]/90 to-transparent backdrop-blur-sm">
        <div className="w-full max-w-[1680px] h-full mx-auto px-[4%] lg:px-[5%] flex items-center justify-between relative">
          <Link to="/" className="flex items-center gap-3">
            <span className="w-8 h-8 border border-[#F3F1E7]/40 grid place-items-center font-serif italic text-lg">F</span>
            <div>
              <div className="font-mono text-xs tracking-[0.18em]">
                FIRELINE <span className="text-[#F97316]">AI</span>
              </div>
              <div className="font-mono text-[9px] tracking-[0.16em] text-[#9CAAA0]">WILDFIRE INTELLIGENCE PLATFORM</div>
            </div>
          </Link>

          <div className="flex items-center gap-2">
            <button
              type="button"
              aria-label="Open menu"
              onClick={() => setMenuOpen((o) => !o)}
              className="w-9 h-9 border border-[#F3F1E7]/25 bg-[#111914]/70 grid place-items-center text-[#F3F1E7] hover:border-[#F3F1E7]/60 transition-colors"
            >
              <Menu size={16} />
            </button>
          </div>

          {menuOpen && (
            <div className="absolute right-[4%] lg:right-[5%] top-[74px] w-60 border border-[#29372D] bg-[#111914]/95 backdrop-blur-md p-4 grid gap-3 font-mono text-[10px] tracking-[0.14em]">
              <Link to="/dashboard" onClick={() => setMenuOpen(false)} className="hover:text-[#F97316]">01 · MISSION OVERVIEW</Link>
              <Link to="/simulation" onClick={() => setMenuOpen(false)} className="hover:text-[#F97316]">02 · SIMULATION LAB</Link>
              <Link to="/intelligence" onClick={() => setMenuOpen(false)} className="hover:text-[#F97316]">03 · AI RISK INTELLIGENCE</Link>
              <Link to="/blackout" onClick={() => setMenuOpen(false)} className="hover:text-[#F97316]">04 · BLACKOUT MISSION</Link>
              <Link to="/scenarios" onClick={() => setMenuOpen(false)} className="hover:text-[#F97316]">06 · SCENARIO COMPARISON</Link>
              <Link to="/data-lab" onClick={() => setMenuOpen(false)} className="hover:text-[#F97316]">08 · DATA &amp; MODEL LAB</Link>
            </div>
          )}
        </div>
      </header>

      {/* Hero Section */}
      <section className="relative min-h-[100svh] flex items-end pb-16 pt-28 overflow-hidden border-b border-[#29372D]">
        <video
          className="absolute inset-0 w-full h-full object-cover object-center"
          src="/assets/fireguard-home.mp4"
          poster="/assets/mountain-reference.png"
          preload="auto"
          autoPlay={!reducedMotion}
          loop
          muted
          playsInline
          aria-label="Wildfire moving through a mountainous forest"
        />
        <div
          className="absolute inset-0 bg-gradient-to-r from-[#0B100D]/90 via-[#0B100D]/55 to-[#0B100D]/25"
          aria-hidden="true"
        />
        <div
          className="absolute inset-0 bg-gradient-to-t from-[#0B100D] via-transparent to-[#0B100D]/60"
          aria-hidden="true"
        />

        <div className="relative z-10 w-full max-w-[1680px] mx-auto px-[4%] lg:px-[5%] flex items-end justify-between gap-6">
          <div ref={copyRef} className="max-w-2xl space-y-6">
            <h1 className="font-serif text-[clamp(3.2rem,6.5vw,5.5rem)] leading-[0.96] tracking-tight text-[#F3F1E7]">
              FIRELINE AI
            </h1>
            <p className="font-serif italic text-2xl sm:text-3xl text-[#A8D5BA]/90">
              Autonomous Wildfire Simulation &amp; Containment Intelligence
            </p>
            <p className="text-sm sm:text-base text-[#9CAAA0] max-w-xl leading-relaxed">
              Find hidden fires even when sensors fail, predict where flames may spread over the next 30 and 60 minutes,
              and guide response crews across rugged 64×64 mountain terrain.
            </p>

            <div className="flex flex-wrap items-center gap-4 pt-2">
              <Link
                to="/dashboard"
                className="inline-flex items-center gap-3 bg-[#F3F1E7] text-[#0B100D] px-6 py-3.5 font-mono text-xs tracking-[0.1em] uppercase font-medium hover:bg-[#A8D5BA] transition-colors"
              >
                Launch Command Centre <ArrowUpRight size={15} />
              </Link>
              <a
                href="#architecture"
                className="inline-flex items-center gap-2 border border-[#29372D] bg-[#111914]/80 px-5 py-3.5 font-mono text-xs tracking-[0.1em] uppercase text-[#F3F1E7] hover:border-[#A8D5BA] transition-colors"
              >
                Explore the Technology <ArrowDown size={14} />
              </a>
            </div>
          </div>

          <a
            href="#problem"
            className="hidden sm:flex items-center gap-3 font-mono text-[10px] tracking-[0.16em] text-[#9CAAA0] hover:text-[#F97316] transition-colors"
          >
            <span className="inline-flex items-center gap-2">
              <span className="relative flex h-2 w-2">
                {allowMotion && <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-[#A8D5BA] opacity-60" />}
                <span className="relative inline-flex rounded-full h-2 w-2 bg-[#A8D5BA]" />
              </span>
              TERRAIN GRID · 64×64 · 100M
            </span>
            <span className="w-8 border-t border-[#9CAAA0]/40" />
            <motion.span
              animate={allowMotion ? { y: [0, 3, 0] } : undefined}
              transition={allowMotion ? { duration: 1.8, repeat: Infinity, ease: 'easeInOut' } : undefined}
              className="text-[#F3F1E7] inline-flex items-center gap-1"
            >
              SCROLL <ArrowDown size={11} />
            </motion.span>
          </a>
        </div>
      </section>

      {/* Full-width Editorial Narrative Sections matching Hero side margins */}
      <div className="w-full max-w-[1680px] mx-auto px-[4%] lg:px-[5%] py-16 lg:py-20 space-y-20 lg:space-y-24">
        <motion.section
          id="problem"
          {...revealProps(0)}
          className="grid md:grid-cols-12 gap-8 items-start border-b border-[#29372D] pb-16"
        >
          <div className="md:col-span-5">
            <div className="font-mono text-[10px] tracking-[0.18em] text-[#F97316] uppercase">01 · THE PROBLEM</div>
            <h2 className="font-serif text-4xl mt-3 leading-tight">
              Fire response breaks down when sensors go dark.
            </h2>
          </div>
          <div className="md:col-span-7 grid sm:grid-cols-2 gap-4 text-sm text-[#9CAAA0]">
            <motion.div
              whileHover={allowMotion ? { y: -3 } : undefined}
              transition={{ duration: 0.2 }}
              className="border border-[#29372D] bg-[#111914] p-6 transition-colors hover:border-[#F97316]/60"
            >
              <div className="font-mono text-[10px] text-[#F3F1E7] mb-2">INCOMPLETE &amp; DELAYED REPORTS</div>
              Drones, satellites, and ground sensors report at different times and can drop offline over heavy smoke.
            </motion.div>
            <motion.div
              whileHover={allowMotion ? { y: -3 } : undefined}
              transition={{ duration: 0.2 }}
              className="border border-[#29372D] bg-[#111914] p-6 transition-colors hover:border-[#EAB54D]/60"
            >
              <div className="font-mono text-[10px] text-[#F3F1E7] mb-2">CONFLICTING SIGNALS</div>
              Shifting winds and disagreeing sensors make simple guesses unreliable when crews and trucks are limited.
            </motion.div>
          </div>
        </motion.section>

        <section className="space-y-8">
          <motion.div {...revealProps(0)} className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <div className="font-mono text-[10px] tracking-[0.18em] text-[#A8D5BA] uppercase">02 · HOW IT HELPS</div>
              <h2 className="font-serif text-4xl mt-2">Four connected tools in one workspace.</h2>
            </div>
            <Link to="/intelligence" className="font-mono text-xs text-[#A8D5BA] inline-flex items-center gap-1.5 hover:underline">
              OPEN AI RISK WORKSPACE <ArrowRight size={13} />
            </Link>
          </motion.div>
          <div className="grid sm:grid-cols-2 xl:grid-cols-4 gap-5">
            {[
              { title: 'Fire Spread Physics', desc: 'Simulates how slope, wind, dry brush, and moisture push flames across 4,096 squares every 10 minutes.' },
              { title: 'Risk & Spread Forecasts', desc: 'Trained on test fires to estimate active flames, burned areas, and 30- to 60-minute growth.' },
              { title: 'Missing-Data Awareness', desc: 'Separates what sensors actually saw from AI estimates, conflicting readings, and unmeasured areas.' },
              { title: 'Crew & Resource Routing', desc: 'Assigns ground crews, engines, and air support within real travel speed, capacity, and rest limits.' },
            ].map((item, idx) => (
              <motion.div
                key={item.title}
                {...revealProps(idx * 0.07)}
                whileHover={allowMotion ? { y: -4 } : undefined}
                transition={{ duration: 0.22 }}
                className="group border border-[#29372D] bg-[#17211A] p-6 transition-colors hover:border-[#477A5C]"
              >
                <div className="flex items-center justify-between mb-3">
                  <Layers3 size={16} className="text-[#477A5C] group-hover:text-[#A8D5BA] transition-colors" />
                  <span className="font-mono text-[10px] text-[#66716B] group-hover:text-[#A8D5BA] transition-colors">
                    0{idx + 1}
                  </span>
                </div>
                <h3 className="text-base font-semibold text-[#F3F1E7]">{item.title}</h3>
                <p className="mt-2.5 text-xs sm:text-sm text-[#9CAAA0] leading-relaxed">{item.desc}</p>
              </motion.div>
            ))}
          </div>
        </section>

        <section id="architecture" className="space-y-8 border-t border-[#29372D] pt-16">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <div className="font-mono text-[10px] tracking-[0.18em] text-[#A8D5BA] uppercase">03 · HOW IT WORKS</div>
              <h2 className="font-serif text-4xl mt-2">Step-by-step system workflow.</h2>
            </div>
            <button
              type="button"
              onClick={() => setAutoPlayStages((p) => !p)}
              className="font-mono text-[10px] tracking-[0.14em] uppercase border border-[#29372D] bg-[#111914] px-3 py-1.5 text-[#9CAAA0] hover:border-[#A8D5BA] hover:text-[#F3F1E7] transition-colors"
            >
              {autoPlayStages ? 'PIPELINE TRACE: AUTO' : 'PIPELINE TRACE: PAUSED'}
            </button>
          </div>

          {/* Animated pipeline progress strip */}
          <div className="h-[2px] w-full bg-[#29372D] overflow-hidden">
            <motion.div
              className="h-full bg-gradient-to-r from-[#477A5C] via-[#A8D5BA] to-[#F97316]"
              animate={{ width: `${((activeStage + 1) / ARCHITECTURE_STAGES.length) * 100}%` }}
              transition={{ duration: allowMotion ? 0.45 : 0, ease: 'easeOut' }}
            />
          </div>

          <div className="grid sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
            {ARCHITECTURE_STAGES.map((st, idx) => {
              const isActive = idx === activeStage;
              return (
                <button
                  key={st.step}
                  type="button"
                  onClick={() => {
                    setAutoPlayStages(false);
                    setActiveStage(idx);
                  }}
                  aria-pressed={isActive}
                  className={`text-left border p-5 flex flex-col justify-between transition-all duration-200 cursor-pointer ${
                    isActive
                      ? 'border-[#F97316] bg-[#17211A] shadow-[0_0_0_1px_rgba(249,115,22,0.25)]'
                      : 'border-[#29372D] bg-[#111914] hover:border-[#477A5C]'
                  }`}
                >
                  <div>
                    <div className="flex items-center justify-between">
                      <span className={`font-mono text-[10px] ${isActive ? 'text-[#F97316]' : 'text-[#9CAAA0]'}`}>
                        {st.step}
                      </span>
                      <span className="relative flex h-2 w-2">
                        {isActive && allowMotion && (
                          <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-[#F97316] opacity-70" />
                        )}
                        <span
                          className={`relative inline-flex rounded-full h-2 w-2 ${
                            isActive ? 'bg-[#F97316]' : idx < activeStage ? 'bg-[#477A5C]' : 'bg-[#29372D]'
                          }`}
                        />
                      </span>
                    </div>
                    <div className="text-sm font-semibold text-[#F3F1E7] mt-2">{st.name}</div>
                    <p className="text-xs text-[#9CAAA0] mt-2 leading-relaxed">{st.detail}</p>
                  </div>
                </button>
              );
            })}
          </div>

          <div className="border border-[#29372D] bg-[#111914] px-5 py-3 flex flex-wrap items-center justify-between gap-3 font-mono text-xs">
            <div className="flex items-center gap-2.5 text-[#F3F1E7]">
              <span className="text-[#F97316]">STAGE {stage.step}</span>
              <span className="text-[#66716B]">/</span>
              <span>{stage.name}</span>
            </div>
            <div className="text-[#A8D5BA] text-[11px]">{stage.flow}</div>
          </div>
        </section>

        <motion.section
          {...revealProps(0.05)}
          className="grid lg:grid-cols-12 gap-8 items-center border border-[#29372D] bg-[#111914] p-7 lg:p-10"
        >
          <div className="lg:col-span-6 space-y-4">
            <div className="inline-flex items-center gap-2 font-mono text-[10px] tracking-[0.16em] text-[#EAB54D] uppercase">
              <ShieldAlert size={13} /> 04 · THE BLACKOUT CHALLENGE
            </div>
            <h2 className="font-serif text-4xl">Clear decisions even with missing data.</h2>
            <p className="text-sm text-[#9CAAA0] leading-relaxed">
              Every checkpoint only reads reports that arrived by that exact time. Compare real sensor readings, AI
              estimates, disagreeing sensors, and sensor trust scores across CAL01, BLIND01, and BLIND02.
            </p>
            <div className="pt-1">
              <Link
                to="/blackout"
                className="inline-flex items-center gap-2 border border-[#EAB54D]/60 bg-[#EAB54D]/15 px-5 py-3 font-mono text-xs uppercase text-[#EAB54D] hover:bg-[#EAB54D]/25 transition-colors"
              >
                Inspect Blackout Lab <ArrowUpRight size={14} />
              </Link>
            </div>
          </div>

          {/* Animated BLACKOUT Partial-Observability Telemetry Schematic */}
          <div className="lg:col-span-6 flex flex-col sm:flex-row items-center lg:justify-end gap-5">
            <div className="relative p-3 border border-[#29372D] bg-[#0B100D] w-48 h-48 shrink-0 overflow-hidden">
              <div className="grid grid-cols-8 gap-1 w-full h-full">
                {SCHEMATIC_CELLS.map((cellType, idx) => {
                  const bg =
                    cellType === 'crit'
                      ? 'bg-[#DC493A]'
                      : cellType === 'fire'
                        ? 'bg-[#F97316]'
                        : cellType === 'conf'
                          ? 'bg-[#EAB54D]'
                          : cellType === 'dark'
                            ? 'bg-[#66716B]/55'
                            : 'bg-[#17211A]';
                  const pulse =
                    allowMotion && (cellType === 'crit' || cellType === 'conf' || cellType === 'fire')
                      ? 'animate-pulse'
                      : '';
                  return <div key={idx} className={`w-full h-full ${bg} ${pulse}`} />;
                })}
              </div>
              {allowMotion && (
                <motion.div
                  aria-hidden="true"
                  className="pointer-events-none absolute inset-x-0 h-[2px] bg-[#A8D5BA]/70 shadow-[0_0_8px_rgba(168,213,186,0.65)]"
                  animate={{ top: ['6%', '94%', '6%'] }}
                  transition={{ duration: 3.6, repeat: Infinity, ease: 'easeInOut' }}
                />
              )}
            </div>
            <div className="space-y-2 font-mono text-[10px] text-[#9CAAA0] max-w-[230px]">
              <div className="text-[#F3F1E7] tracking-[0.14em] uppercase">LIVE TELEMETRY LEGEND</div>
              <div className="flex items-center gap-2"><span className="w-2.5 h-2.5 bg-[#F97316] inline-block" /> Observed Active Flame Front</div>
              <div className="flex items-center gap-2"><span className="w-2.5 h-2.5 bg-[#EAB54D] inline-block" /> Conflicting Sensor Readings</div>
              <div className="flex items-center gap-2"><span className="w-2.5 h-2.5 bg-[#66716B]/70 inline-block" /> Dark Blackout Sector (UNKNOWN)</div>
              <div className="flex items-center gap-2"><span className="w-2.5 h-2.5 bg-[#17211A] border border-[#29372D] inline-block" /> Monitored Burnable Terrain</div>
            </div>
          </div>
        </motion.section>

        <motion.section {...revealProps(0)} className="grid md:grid-cols-2 gap-8 border-t border-[#29372D] pt-16">
          <div>
            <div className="font-mono text-[10px] tracking-[0.18em] text-[#A8D5BA] uppercase">05 · TRUSTED DESIGN</div>
            <h2 className="font-serif text-4xl mt-2">Tested, repeatable, and ready offline.</h2>
          </div>
          <ul className="space-y-2.5 text-sm text-[#9CAAA0] font-mono text-xs">
            <li>• Grid Size: 64 × 64 squares (4,096 terrain cells · 100 m per square)</li>
            <li>• Update Speed: 10-minute intervals with +30 min and +60 min forecasts</li>
            <li>• No Future Leaks: Predictions stay identical even if future logs change</li>
            <li>• Honest Unknowns: Missing areas are clearly marked unknown, never shown as zero risk</li>
          </ul>
        </motion.section>

        <motion.section
          {...revealProps(0)}
          className="border border-[#477A5C]/50 bg-[#17211A] p-8 sm:p-12 flex flex-wrap items-center justify-between gap-6"
        >
          <div>
            <h2 className="font-serif text-4xl text-[#F3F1E7]">Enter the Intelligence Command Centre.</h2>
            <p className="text-sm text-[#9CAAA0] mt-2">
              Run simulations, check crew assignments, compare fire strategies, and download clear reports.
            </p>
          </div>
          <Link
            to="/dashboard"
            className="inline-flex items-center gap-3 bg-[#F97316] text-[#0B100D] px-6 py-3.5 font-mono text-xs uppercase font-semibold hover:bg-[#F3F1E7] transition-colors"
          >
            Enter Command Centre <ArrowUpRight size={15} />
          </Link>
        </motion.section>
      </div>
    </div>
  );
}
