import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import gsap from 'gsap';
import { ArrowDown, ArrowRight, ArrowUpRight, Layers3, Menu, ShieldAlert, Volume2, VolumeX } from 'lucide-react';
import { usePlatformStore } from '../../stores/platformStore';

const ARCHITECTURE_STAGES = [
  { step: '01', name: 'Environmental Datasets', detail: '64×64 local terrain, weather stations, fuel moisture, historical transitions, and multi-source sensor packets.' },
  { step: '02', name: 'Data Validation', detail: 'Deduplication, unit normalization (ft→m, km/h→m/s, pct→[0,1]), sentinel imputation, and artifact filtering.' },
  { step: '03', name: 'Model Integration', detail: 'Physics-informed cellular automata + CAL01 LOCO-calibrated risk estimators with causal available_step gating.' },
  { step: '04', name: 'Intelligence Visualisation', detail: 'High-density 64×64 Canvas heatmaps, WebGL 3D terrain twins, and discrete risk + unknown legends.' },
  { step: '05', name: 'Scenario Evaluation', detail: 'Synchronized baseline vs optimised comparisons, A–D dispatch strategies, and paired outcome metrics.' },
  { step: '06', name: 'Decision Support', detail: 'Resource priority review, evidence trails, uncertainty bounds, and exportable incident reports.' },
];

export default function LandingPage() {
  const { reducedMotion } = usePlatformStore();
  const [sound, setSound] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const copyRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const el = copyRef.current;
    if (!el || reducedMotion || window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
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
  }, [reducedMotion]);

  return (
    <div className="min-h-screen bg-[#0B100D] text-[#F3F1E7] font-sans selection:bg-[#F97316]/30">
      {/* Navigation */}
      <header className="fixed top-0 inset-x-0 z-30 h-20 px-[5%] flex items-center justify-between border-b border-[#F3F1E7]/10 bg-gradient-to-b from-[#0B100D]/90 to-transparent backdrop-blur-sm">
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
            aria-label={sound ? 'Mute background video' : 'Unmute background video'}
            onClick={() => setSound((s) => !s)}
            className="w-9 h-9 border border-[#F3F1E7]/25 bg-[#111914]/70 grid place-items-center text-[#F3F1E7] hover:border-[#F3F1E7]/60"
          >
            {sound ? <Volume2 size={15} /> : <VolumeX size={15} />}
          </button>
          <button
            type="button"
            aria-label="Open menu"
            onClick={() => setMenuOpen((o) => !o)}
            className="w-9 h-9 border border-[#F3F1E7]/25 bg-[#111914]/70 grid place-items-center text-[#F3F1E7] hover:border-[#F3F1E7]/60"
          >
            <Menu size={16} />
          </button>
        </div>

        {menuOpen && (
          <div className="absolute right-[5%] top-[74px] w-60 border border-[#29372D] bg-[#111914]/95 backdrop-blur-md p-4 grid gap-3 font-mono text-[10px] tracking-[0.14em]">
            <Link to="/dashboard" onClick={() => setMenuOpen(false)} className="hover:text-[#F97316]">01 · MISSION OVERVIEW</Link>
            <Link to="/simulation" onClick={() => setMenuOpen(false)} className="hover:text-[#F97316]">02 · SIMULATION LAB</Link>
            <Link to="/intelligence" onClick={() => setMenuOpen(false)} className="hover:text-[#F97316]">03 · AI RISK INTELLIGENCE</Link>
            <Link to="/blackout" onClick={() => setMenuOpen(false)} className="hover:text-[#F97316]">04 · BLACKOUT MISSION</Link>
            <Link to="/scenarios" onClick={() => setMenuOpen(false)} className="hover:text-[#F97316]">06 · SCENARIO COMPARISON</Link>
            <Link to="/data-lab" onClick={() => setMenuOpen(false)} className="hover:text-[#F97316]">08 · DATA &amp; MODEL LAB</Link>
          </div>
        )}
      </header>

      {/* Hero Section */}
      <section className="relative min-h-[100svh] flex items-end pb-16 pt-28 px-[6%] overflow-hidden border-b border-[#29372D]">
        <video
          className="absolute inset-0 w-full h-full object-cover object-center"
          src="/assets/fireguard-home.mp4"
          poster="/assets/mountain-reference.png"
          preload="auto"
          autoPlay={!reducedMotion}
          loop
          muted={!sound}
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

        <div ref={copyRef} className="relative z-10 max-w-2xl space-y-6">
          <div className="inline-flex items-center gap-2 font-mono text-[10px] tracking-[0.2em] uppercase text-[#A8D5BA]">
            <span className="w-2 h-2 bg-[#F97316]" /> MISSION 01 · THE FIRELINE &amp; THE BLACKOUT
          </div>

          <h1 className="font-serif text-[clamp(3.2rem,6.5vw,5.5rem)] leading-[0.96] tracking-tight text-[#F3F1E7]">
            FIRELINE AI
          </h1>
          <p className="font-serif italic text-2xl sm:text-3xl text-[#A8D5BA]/90">
            Autonomous Wildfire Simulation &amp; Containment Intelligence
          </p>
          <p className="text-sm sm:text-base text-[#9CAAA0] max-w-xl leading-relaxed">
            Reconstructing incomplete sensor networks, quantifying spread probability at 30- and 60-minute horizons,
            and coordinating finite firefighting resources across complex 64×64 local terrains.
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
              className="inline-flex items-center gap-2 border border-[#29372D] bg-[#111914]/80 px-5 py-3.5 font-mono text-xs tracking-[0.1em] uppercase text-[#F3F1E7] hover:border-[#A8D5BA]"
            >
              Explore the Technology <ArrowDown size={14} />
            </a>
          </div>
        </div>

        <div className="hidden sm:flex absolute bottom-6 right-[6%] z-10 items-center gap-3 font-mono text-[10px] tracking-[0.16em] text-[#9CAAA0]">
          <span>LOCAL TERRAIN GRID · 64×64 · 100M</span>
          <span className="w-8 border-t border-[#9CAAA0]/40" />
          <a href="#problem" className="text-[#F3F1E7] hover:text-[#F97316]">SCROLL</a>
        </div>
      </section>

      {/* Narrative Sections */}
      <div className="max-w-6xl mx-auto px-6 py-20 space-y-24">
        <section id="problem" className="grid md:grid-cols-12 gap-8 items-start border-b border-[#29372D] pb-16">
          <div className="md:col-span-5">
            <div className="font-mono text-[10px] tracking-[0.18em] text-[#F97316] uppercase">01 · THE PROBLEM</div>
            <h2 className="font-serif text-4xl mt-3 leading-tight">
              Wildfire containment breaks down when observations go dark.
            </h2>
          </div>
          <div className="md:col-span-7 grid sm:grid-cols-2 gap-4 text-sm text-[#9CAAA0]">
            <div className="border border-[#29372D] bg-[#111914] p-5">
              <div className="font-mono text-[10px] text-[#F3F1E7] mb-2">INCOMPLETE &amp; DELAYED PACKETS</div>
              Drone sweeps, ground probes, and orbital thermal passes arrive asynchronously and often fail over active ridges.
            </div>
            <div className="border border-[#29372D] bg-[#111914] p-5">
              <div className="font-mono text-[10px] text-[#F3F1E7] mb-2">CONTRADICTORY READINGS</div>
              Conflicting thermal sensors and shifting wind vectors distort naive point forecasts under finite unit budgets.
            </div>
          </div>
        </section>

        <section className="space-y-8">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <div className="font-mono text-[10px] tracking-[0.18em] text-[#A8D5BA] uppercase">02 · THE INTELLIGENCE</div>
              <h2 className="font-serif text-4xl mt-2">Four coupled analytical engines.</h2>
            </div>
            <Link to="/intelligence" className="font-mono text-[11px] text-[#A8D5BA] inline-flex items-center gap-1.5 hover:underline">
              OPEN AI RISK WORKSPACE <ArrowRight size={13} />
            </Link>
          </div>
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {[
              { title: 'Physics CA Twin', desc: 'Wind-aligned slope, fuel density & moisture propagation across 4,096 cells at 10-minute steps.' },
              { title: 'Calibrated Risk AI', desc: 'LOCO-validated logistic models predicting active burning, cumulative scar, +30m and +60m spread.' },
              { title: 'Uncertainty Quantification', desc: 'Strict separation between direct observations, model inference, sensor conflict, and unknown cells.' },
              { title: 'Multi-Agent Allocation', desc: 'Capacity- and cooldown-constrained routing across finite crews, engines, and air tankers.' },
            ].map((item) => (
              <div key={item.title} className="border border-[#29372D] bg-[#17211A] p-5">
                <Layers3 size={16} className="text-[#477A5C] mb-3" />
                <h3 className="text-sm font-semibold text-[#F3F1E7]">{item.title}</h3>
                <p className="mt-2 text-xs text-[#9CAAA0] leading-relaxed">{item.desc}</p>
              </div>
            ))}
          </div>
        </section>

        <section id="architecture" className="space-y-8 border-t border-[#29372D] pt-16">
          <div>
            <div className="font-mono text-[10px] tracking-[0.18em] text-[#A8D5BA] uppercase">03 · HOW IT WORKS</div>
            <h2 className="font-serif text-4xl mt-2">End-to-end scientific pipeline.</h2>
          </div>
          <div className="grid md:grid-cols-3 lg:grid-cols-6 gap-3">
            {ARCHITECTURE_STAGES.map((st) => (
              <div key={st.step} className="border border-[#29372D] bg-[#111914] p-4 flex flex-col justify-between">
                <div>
                  <div className="font-mono text-[10px] text-[#F97316]">{st.step}</div>
                  <div className="text-xs font-semibold text-[#F3F1E7] mt-1.5">{st.name}</div>
                  <p className="text-[11px] text-[#9CAAA0] mt-2 leading-relaxed">{st.detail}</p>
                </div>
              </div>
            ))}
          </div>
        </section>

        <section className="grid md:grid-cols-12 gap-8 items-center border border-[#29372D] bg-[#111914] p-8">
          <div className="md:col-span-7 space-y-3">
            <div className="inline-flex items-center gap-2 font-mono text-[10px] tracking-[0.16em] text-[#EAB54D] uppercase">
              <ShieldAlert size={13} /> 04 · THE BLACKOUT BONUS MISSION
            </div>
            <h2 className="font-serif text-4xl">Intelligence under partial observability.</h2>
            <p className="text-sm text-[#9CAAA0] leading-relaxed">
              Every checkpoint strictly filters observations by <code>available_step &lt;= cutoff_step</code>. Compare
              observed reality, calibrated posterior estimates, sensor conflicts, and empirical source reliability across
              CAL01, BLIND01, and BLIND02.
            </p>
          </div>
          <div className="md:col-span-5 flex md:justify-end">
            <Link
              to="/blackout"
              className="inline-flex items-center gap-2 border border-[#EAB54D]/60 bg-[#EAB54D]/15 px-5 py-3 font-mono text-xs uppercase text-[#EAB54D] hover:bg-[#EAB54D]/25"
            >
              Inspect Blackout Lab <ArrowUpRight size={14} />
            </Link>
          </div>
        </section>

        <section className="grid md:grid-cols-2 gap-8 border-t border-[#29372D] pt-16">
          <div>
            <div className="font-mono text-[10px] tracking-[0.18em] text-[#A8D5BA] uppercase">05 · SCIENTIFIC FOUNDATION</div>
            <h2 className="font-serif text-4xl mt-2">Reproducible, offline-first design.</h2>
          </div>
          <ul className="space-y-2.5 text-sm text-[#9CAAA0] font-mono text-xs">
            <li>• Spatial Grid: 64 × 64 (4,096 cells · 100 m cell resolution · local Cartesian coordinates)</li>
            <li>• Temporal Interval: 10-minute step horizons (+30 min and +60 min forecasts)</li>
            <li>• Causal Verification: Bit-for-bit identical output when future packets (&gt; cutoff_step) are mutated</li>
            <li>• Honest Transparency: Unknown/unobserved cells never masquerade as zero risk</li>
          </ul>
        </section>

        <section className="border border-[#477A5C]/50 bg-[#17211A] p-8 sm:p-12 flex flex-wrap items-center justify-between gap-6">
          <div>
            <h2 className="font-serif text-4xl text-[#F3F1E7]">Enter the Intelligence Command Centre.</h2>
            <p className="text-sm text-[#9CAAA0] mt-2">
              Run full causal analysis, inspect multi-agent allocations, compare strategies, and export audit reports.
            </p>
          </div>
          <Link
            to="/dashboard"
            className="inline-flex items-center gap-3 bg-[#F97316] text-[#0B100D] px-6 py-3.5 font-mono text-xs uppercase font-semibold hover:bg-[#F3F1E7] transition-colors"
          >
            Enter Command Centre <ArrowUpRight size={15} />
          </Link>
        </section>
      </div>
    </div>
  );
}
