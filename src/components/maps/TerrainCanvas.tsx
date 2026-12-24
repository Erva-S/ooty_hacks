import { memo, useEffect, useRef, useState } from 'react';
import { coordToCellId, formatLocalMetres } from '../../lib/utils';

export type TerrainCanvasMode =
  | 'terrain'
  | 'vegetation'
  | 'moisture'
  | 'observed'
  | 'risk'
  | 'uncertainty'
  | 'state'
  | 'difference';

export interface CanvasMarker {
  id: string;
  row: number;
  col: number;
  color?: string;
}

interface TerrainCanvasProps {
  values: Array<number | null>;
  mode: TerrainCanvasMode;
  selectedCell?: { row: number; col: number } | null;
  onSelectCell?: (coord: { row: number; col: number }) => void;
  conflictIndices?: number[];
  missingMask?: boolean[];
  confidenceLens?: boolean;
  uncertaintyValues?: number[];
  markers?: CanvasMarker[];
  showGridLines?: boolean;
  className?: string;
  ariaLabel?: string;
}

function getCellColor(
  val: number | null,
  mode: TerrainCanvasMode,
  isUnknown: boolean,
  isConflict: boolean,
): string {
  if (isConflict && mode !== 'state') {
    return '#EAB54D';
  }
  if (val === null || !Number.isFinite(val) || isUnknown) {
    return '#2B332E';
  }

  if (mode === 'state') {
    const s = Math.round(val);
    if (s === 1) return '#F97316'; // Active burning
    if (s === 2 || s === 4) return '#A8D5BA'; // Contained / suppressed break
    if (s === 3) return '#6B3426'; // Burned scar
    return '#151E19'; // Unburned
  }

  if (mode === 'difference') {
    if (val > 0.1) return '#DC493A'; // Burned more in baseline
    if (val < -0.1) return '#477A5C'; // Protected / differed
    return '#151E19';
  }

  if (mode === 'terrain') {
    const n = Math.max(0, Math.min(1, (val - 400) / 1800));
    const r = Math.round(22 + n * 78);
    const g = Math.round(38 + n * 86);
    const b = Math.round(32 + n * 58);
    return `rgb(${r},${g},${b})`;
  }

  if (mode === 'vegetation') {
    const v = Math.max(0, Math.min(1, val));
    return `rgb(${Math.round(18 + v * 28)}, ${Math.round(42 + v * 116)}, ${Math.round(26 + v * 58)})`;
  }

  if (mode === 'moisture') {
    const m = Math.max(0, Math.min(1, val > 1 ? val / 100 : val));
    return `rgb(${Math.round(18 + (1 - m) * 70)}, ${Math.round(54 + m * 120)}, ${Math.round(62 + m * 145)})`;
  }

  if (mode === 'uncertainty') {
    const u = Math.max(0, Math.min(1, val));
    return `rgb(${Math.round(25 + u * 210)}, ${Math.round(36 + u * 145)}, ${Math.round(34 + (1 - Math.abs(u - 0.5)) * 65)})`;
  }

  if (mode === 'observed') {
    const v = Math.max(0, Math.min(1, val));
    if (v > 0.6) return '#DC493A';
    if (v > 0.3) return '#F97316';
    if (v > 0.1) return '#EAB54D';
    return '#477A5C';
  }

  // Risk probability [0..1] (or normalize if 0..100)
  const p = Math.max(0, Math.min(1, val > 1 ? val / 100 : val));
  if (p >= 0.75) return '#DC493A';
  if (p >= 0.5) return '#F97316';
  if (p >= 0.25) return '#EAB54D';
  if (p >= 0.08) return '#477A5C';
  return '#17211A';
}

export const TerrainCanvas = memo(function TerrainCanvas({
  values,
  mode,
  selectedCell,
  onSelectCell,
  conflictIndices = [],
  missingMask,
  confidenceLens = false,
  uncertaintyValues,
  markers = [],
  showGridLines = true,
  className = '',
  ariaLabel = '64x64 geospatial grid visualization',
}: TerrainCanvasProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [hoverInfo, setHoverInfo] = useState<{ row: number; col: number; val: number | null } | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const scale = 6;
    canvas.width = 64 * scale;
    canvas.height = 64 * scale;
    const conflictSet = new Set(conflictIndices);

    for (let r = 0; r < 64; r++) {
      for (let c = 0; c < 64; c++) {
        const idx = r * 64 + c;
        const raw = values[idx] ?? null;
        const isUnknown = Boolean(missingMask?.[idx]);
        const isConflict = conflictSet.has(idx);

        if (confidenceLens && uncertaintyValues) {
          const unc = uncertaintyValues[idx] ?? 0;
          if (isConflict) {
            ctx.fillStyle = '#DC493A';
          } else if (isUnknown) {
            ctx.fillStyle = '#66716B';
          } else if (unc >= 0.7) {
            ctx.fillStyle = '#EAB54D';
          } else {
            ctx.fillStyle = `rgb(${Math.round(22 + unc * 185)}, ${Math.round(34 + unc * 120)}, ${Math.round(36 + (1 - unc) * 40)})`;
          }
        } else {
          ctx.fillStyle = getCellColor(raw, mode, isUnknown, isConflict);
        }
        ctx.fillRect(c * scale, r * scale, scale, scale);
      }
    }

    if (showGridLines) {
      ctx.strokeStyle = 'rgba(243, 241, 231, 0.06)';
      ctx.lineWidth = 0.5;
      for (let i = 0; i <= 64; i += 8) {
        ctx.beginPath();
        ctx.moveTo(i * scale, 0);
        ctx.lineTo(i * scale, 64 * scale);
        ctx.stroke();
        ctx.beginPath();
        ctx.moveTo(0, i * scale);
        ctx.lineTo(64 * scale, i * scale);
        ctx.stroke();
      }
    }

    if (selectedCell) {
      ctx.strokeStyle = '#F3F1E7';
      ctx.lineWidth = 1.5;
      ctx.strokeRect(selectedCell.col * scale + 0.5, selectedCell.row * scale + 0.5, scale - 1, scale - 1);
    }

    ctx.font = 'bold 9px monospace';
    markers.forEach((m) => {
      const cx = m.col * scale + scale / 2;
      const cy = m.row * scale + scale / 2;
      ctx.fillStyle = m.color ?? '#A8D5BA';
      ctx.beginPath();
      ctx.arc(cx, cy, 4, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = '#F3F1E7';
      ctx.fillText(m.id, Math.min(358, cx + 5), Math.max(10, cy - 3));
    });
  }, [values, mode, selectedCell, conflictIndices, missingMask, confidenceLens, uncertaintyValues, markers, showGridLines]);

  const coordFromEvent = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    if (!rect.width || !rect.height) return null;
    const col = Math.max(0, Math.min(63, Math.floor(((e.clientX - rect.left) / rect.width) * 64)));
    const row = Math.max(0, Math.min(63, Math.floor(((e.clientY - rect.top) / rect.height) * 64)));
    return { row, col };
  };

  return (
    <div className={`relative select-none ${className}`}>
      <canvas
        ref={canvasRef}
        aria-label={ariaLabel}
        className="w-full max-w-[430px] aspect-square block mx-auto border border-[var(--border-subtle)] bg-[#0B100D] cursor-crosshair"
        style={{ imageRendering: 'pixelated' }}
        onMouseMove={(e) => {
          const coord = coordFromEvent(e);
          if (coord) {
            setHoverInfo({ ...coord, val: values[coord.row * 64 + coord.col] ?? null });
          }
        }}
        onMouseLeave={() => setHoverInfo(null)}
        onClick={(e) => {
          const coord = coordFromEvent(e);
          if (coord && onSelectCell) onSelectCell(coord);
        }}
      />
      {hoverInfo && (
        <div className="mt-2 flex flex-wrap justify-between gap-2 font-mono text-[10px] text-[var(--text-secondary)]">
          <span>
            {coordToCellId(hoverInfo.row, hoverInfo.col)} · R{hoverInfo.row} C{hoverInfo.col} ({formatLocalMetres(hoverInfo.row, hoverInfo.col)})
          </span>
          <span>
            VALUE: {hoverInfo.val === null ? 'UNKNOWN' : Number(hoverInfo.val).toFixed(3)}
          </span>
        </div>
      )}
    </div>
  );
});
