import { create } from 'zustand';
import type { SystemSettingsState } from '../types/platform';

export interface NotificationItem {
  id: string;
  type: 'info' | 'warning' | 'success' | 'error';
  message: string;
  timestamp: string;
}

const PREFS_KEY = 'fireline_preferences_v1';

function readStoredPrefs(): Partial<SystemSettingsState> {
  try {
    const raw = localStorage.getItem(PREFS_KEY);
    return raw ? (JSON.parse(raw) as Partial<SystemSettingsState>) : {};
  } catch {
    return {};
  }
}

function applyDomPreferences(theme: 'dark' | 'light', reducedMotion: boolean) {
  if (typeof document !== 'undefined') {
    document.documentElement.setAttribute('data-theme', theme);
    document.documentElement.setAttribute('data-reduced-motion', String(reducedMotion));
  }
}

const stored = readStoredPrefs();
const initialTheme = stored.theme === 'light' ? 'light' : 'dark';
const initialReducedMotion = Boolean(stored.reduced_motion);
applyDomPreferences(initialTheme, initialReducedMotion);

interface PlatformStoreState {
  activeScenarioId: string;
  checkpointStep: number;
  confidenceLens: boolean;
  selectedCell: { row: number; col: number };
  sidebarCollapsed: boolean;
  commandPaletteOpen: boolean;
  judgeDemoStep: number | null;
  wsConnected: boolean;
  theme: 'dark' | 'light';
  reducedMotion: boolean;
  playbackSpeed: number;
  showGridLines: boolean;
  offlineMode: boolean;
  dataDirectory: string;
  notifications: NotificationItem[];
  toasts: NotificationItem[];

  setActiveScenarioId: (scenarioId: string) => void;
  setCheckpointStep: (step: number) => void;
  setConfidenceLens: (enabled: boolean) => void;
  setSelectedCell: (coord: { row: number; col: number }) => void;
  toggleSidebar: () => void;
  setCommandPaletteOpen: (open: boolean) => void;
  setJudgeDemoStep: (step: number | null) => void;
  setWsConnected: (connected: boolean) => void;
  updatePreferences: (patch: Partial<SystemSettingsState>) => void;
  resetPreferences: () => void;
  pushToast: (message: string, type?: NotificationItem['type']) => void;
  dismissToast: (id: string) => void;
}

export const usePlatformStore = create<PlatformStoreState>((set, get) => ({
  activeScenarioId: stored.default_scenario ?? 'BLIND01',
  checkpointStep: 30,
  confidenceLens: false,
  selectedCell: { row: 31, col: 31 },
  sidebarCollapsed: false,
  commandPaletteOpen: false,
  judgeDemoStep: null,
  wsConnected: false,
  theme: initialTheme,
  reducedMotion: initialReducedMotion,
  playbackSpeed: stored.playback_speed ?? 1.0,
  showGridLines: stored.show_grid_lines ?? true,
  offlineMode: stored.offline_mode ?? false,
  dataDirectory: stored.data_directory ?? 'backend/data/raw/official/extracted',
  notifications: [
    {
      id: 'init-1',
      type: 'info',
      message: 'Causal BLACKOUT checkpoints calibrated (available_step <= cutoff_step).',
      timestamp: new Date().toISOString(),
    },
  ],
  toasts: [],

  setActiveScenarioId: (activeScenarioId) => set({ activeScenarioId }),
  setCheckpointStep: (checkpointStep) => set({ checkpointStep }),
  setConfidenceLens: (confidenceLens) => set({ confidenceLens }),
  setSelectedCell: (selectedCell) => set({ selectedCell }),
  toggleSidebar: () => set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),
  setCommandPaletteOpen: (commandPaletteOpen) => set({ commandPaletteOpen }),
  setJudgeDemoStep: (judgeDemoStep) => set({ judgeDemoStep }),
  setWsConnected: (wsConnected) => set({ wsConnected }),

  updatePreferences: (patch) => {
    const nextTheme = patch.theme ?? get().theme;
    const nextReduced = patch.reduced_motion ?? get().reducedMotion;
    const nextState = {
      theme: nextTheme,
      reducedMotion: nextReduced,
      playbackSpeed: patch.playback_speed ?? get().playbackSpeed,
      showGridLines: patch.show_grid_lines ?? get().showGridLines,
      offlineMode: patch.offline_mode ?? get().offlineMode,
      dataDirectory: patch.data_directory ?? get().dataDirectory,
      ...(patch.default_scenario ? { activeScenarioId: patch.default_scenario } : {}),
    };
    applyDomPreferences(nextTheme, nextReduced);
    try {
      localStorage.setItem(
        PREFS_KEY,
        JSON.stringify({
          theme: nextTheme,
          reduced_motion: nextReduced,
          default_scenario: patch.default_scenario ?? get().activeScenarioId,
          playback_speed: nextState.playbackSpeed,
          show_grid_lines: nextState.showGridLines,
          offline_mode: nextState.offlineMode,
          data_directory: nextState.dataDirectory,
        }),
      );
    } catch {
      // Storage disabled
    }
    set(nextState);
  },

  resetPreferences: () => {
    applyDomPreferences('dark', false);
    try {
      localStorage.removeItem(PREFS_KEY);
    } catch {
      // Ignore storage error
    }
    set({
      theme: 'dark',
      reducedMotion: false,
      activeScenarioId: 'BLIND01',
      playbackSpeed: 1.0,
      showGridLines: true,
      offlineMode: false,
      dataDirectory: 'backend/data/raw/official/extracted',
    });
  },

  pushToast: (message, type = 'info') => {
    const item: NotificationItem = {
      id: `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
      type,
      message,
      timestamp: new Date().toISOString(),
    };
    set((s) => ({
      toasts: [...s.toasts.slice(-2), item],
      notifications: [item, ...s.notifications].slice(0, 15),
    }));
  },

  dismissToast: (id) => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })),
}));
