import { useEffect, useRef, useState } from 'react';

interface DifferenceSliderCanvasProps {
  baselineGrid: number[];
  alternativeGrid: number[];
  baselineLabel: string;
  alternativeLabel: string;
}

function drawStateGrid(ctx: CanvasRenderingContext2D, grid: number[], scale: number) {
  for (let r = 0; r < 64; r++) {
    for (let c = 0; c < 64; c++) {
      const s = Math.round(grid[r * 64 + c] ?? 0);
      if (s === 1) ctx.fillStyle = '#F97316';
      else if (s === 2 || s === 4) ctx.fillStyle = '#A8D5BA';
      else if (s === 3) ctx.fillStyle = '#753B2D';
      else ctx.fillStyle = '#151E19';
      ctx.fillRect(c * scale, r * scale, scale, scale);
    }
  }
}

export function DifferenceSliderCanvas({
  baselineGrid,
  alternativeGrid,
  baselineLabel,
  alternativeLabel,
}: DifferenceSliderCanvasProps) {
  const [splitPct, setSplitPct] = useState(50);
  const leftRef = useRef<HTMLCanvasElement | null>(null);
  const rightRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const scale = 6;
    if (leftRef.current) {
      leftRef.current.width = 64 * scale;
      leftRef.current.height = 64 * scale;
      const ctx = leftRef.current.getContext('2d');
      if (ctx) drawStateGrid(ctx, baselineGrid, scale);
    }
    if (rightRef.current) {
      rightRef.current.width = 64 * scale;
      rightRef.current.height = 64 * scale;
      const ctx = rightRef.current.getContext('2d');
      if (ctx) drawStateGrid(ctx, alternativeGrid, scale);
    }
  }, [baselineGrid, alternativeGrid]);

  return (
    <div className="space-y-3">
      <div className="relative w-full max-w-[420px] aspect-square mx-auto border border-[var(--border-subtle)] overflow-hidden bg-[#0B100D]">
        <canvas
          ref={rightRef}
          aria-label="Alternative scenario footprint"
          className="absolute inset-0 w-full h-full"
          style={{ imageRendering: 'pixelated' }}
        />
        <div
          className="absolute inset-y-0 left-0 overflow-hidden border-r-2 border-[#F3F1E7]"
          style={{ width: `${splitPct}%` }}
        >
          <canvas
            ref={leftRef}
            aria-label="Baseline scenario footprint"
            className="h-full max-w-none"
            style={{ width: '420px', maxWidth: 'none', imageRendering: 'pixelated' }}
          />
        </div>
        <span className="absolute top-2 left-2 bg-[#0B100D]/85 border border-[var(--border-subtle)] px-2 py-0.5 font-mono text-[9px] text-[#F3F1E7]">
          {baselineLabel}
        </span>
        <span className="absolute top-2 right-2 bg-[#0B100D]/85 border border-[var(--border-subtle)] px-2 py-0.5 font-mono text-[9px] text-[#A8D5BA]">
          {alternativeLabel}
        </span>
      </div>
      <div className="max-w-[420px] mx-auto">
        <label className="flex items-center justify-between font-mono text-[10px] text-[var(--text-secondary)] mb-1">
          <span>DIFFERENCE LENS SLIDER</span>
          <span>{splitPct}% SPLIT</span>
        </label>
        <input
          type="range"
          min={0}
          max={100}
          value={splitPct}
          onChange={(e) => setSplitPct(Number(e.target.value))}
          aria-label="Difference lens slider"
          className="w-full accent-[#F97316]"
        />
      </div>
    </div>
  );
}
