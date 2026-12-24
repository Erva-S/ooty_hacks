import type { ReactNode } from 'react';
import { Info } from 'lucide-react';
import { cn } from '../../lib/utils';

export function PanelCard({
  children,
  className,
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <section
      className={cn(
        'border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-primary)] p-4',
        className,
      )}
    >
      {children}
    </section>
  );
}

export function PanelHeader({
  title,
  meta,
  right,
  className,
}: {
  title: string;
  meta?: string;
  right?: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn('flex flex-wrap items-center justify-between gap-2 pb-3 mb-3 border-b border-[var(--border-subtle)]', className)}>
      <div className="flex items-center gap-2">
        <span className="font-mono text-[10px] tracking-[0.14em] uppercase text-[var(--text-primary)]">{title}</span>
        {meta && <span className="font-mono text-[10px] text-[var(--text-secondary)]">{meta}</span>}
      </div>
      {right}
    </div>
  );
}

const INTEGRITY_STYLES: Record<string, string> = {
  Measured: 'border-[#477A5C]/60 bg-[#477A5C]/15 text-[#A8D5BA]',
  'Model-estimated': 'border-[#EAB54D]/60 bg-[#EAB54D]/12 text-[#EAB54D]',
  'Retrospectively evaluated': 'border-[#A8D5BA]/50 bg-[#A8D5BA]/10 text-[#A8D5BA]',
  'Demonstration-only': 'border-[#F97316]/60 bg-[#F97316]/12 text-[#F97316]',
  Unavailable: 'border-[#66716B]/60 bg-[#66716B]/15 text-[#9CAAA0]',
};

export function IntegrityBadge({
  status,
  className,
}: {
  status: string;
  className?: string;
}) {
  const style = INTEGRITY_STYLES[status] ?? INTEGRITY_STYLES['Model-estimated'];
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 border px-2 py-0.5 font-mono text-[9px] tracking-[0.1em] uppercase whitespace-nowrap',
        style,
        className,
      )}
    >
      <span className="w-1.5 h-1.5 rounded-full bg-current" />
      {status}
    </span>
  );
}

export function SkeletonBlock({ className }: { className?: string }) {
  return <div className={cn('animate-pulse bg-[var(--border-subtle)]/40 h-24 w-full', className)} />;
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="border border-dashed border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-6 text-center">
      <div className="font-mono text-[11px] uppercase tracking-[0.12em] text-[var(--text-primary)]">{title}</div>
      <p className="mt-1.5 text-xs text-[var(--text-secondary)] max-w-md mx-auto">{description}</p>
      {action && <div className="mt-4 flex justify-center">{action}</div>}
    </div>
  );
}

export function InfoTooltip({ text }: { text: string }) {
  return (
    <span className="inline-flex items-center text-[var(--text-secondary)] cursor-help" title={text} aria-label={text}>
      <Info size={13} />
    </span>
  );
}
