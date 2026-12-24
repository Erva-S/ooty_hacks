import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function cellIdToCoord(cellId: string): { row: number; col: number } {
  const num = Number.parseInt(cellId.replace(/\D/g, ''), 10);
  if (!Number.isFinite(num)) return { row: 31, col: 31 };
  return { row: Math.floor(num / 64), col: num % 64 };
}

export function coordToCellId(row: number, col: number): string {
  return `C${String(row * 64 + col).padStart(4, '0')}`;
}

export function formatLocalMetres(row: number, col: number): string {
  return `${col * 100}m E, ${row * 100}m N`;
}

export function csvSafeCell(val: unknown): string {
  if (val === null || val === undefined) return '';
  if (typeof val === 'number' || typeof val === 'boolean') return String(val);
  let s = String(val);
  const trimmed = s.replace(/^\u0000+/, '').trimStart();
  if (trimmed.length > 0 && ['=', '+', '-', '@', '\t', '\r'].includes(trimmed[0])) {
    s = `'${s}`;
  }
  if (/[",\n\r]/.test(s)) {
    return `"${s.replace(/"/g, '""')}"`;
  }
  return s;
}

export function downloadTextFile(filename: string, content: string, mime = 'application/json') {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  URL.revokeObjectURL(url);
}
