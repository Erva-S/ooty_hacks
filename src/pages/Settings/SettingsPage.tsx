import { useQuery } from '@tanstack/react-query';
import { MonitorCog, RotateCcw, Save, Wifi, WifiOff } from 'lucide-react';
import { IntegrityBadge, PanelCard, PanelHeader } from '../../components/ui/Primitives';
import { platformApi } from '../../services/platformApi';
import { usePlatformStore } from '../../stores/platformStore';

export default function SettingsPage() {
  const {
    theme,
    reducedMotion,
    activeScenarioId,
    setActiveScenarioId,
    playbackSpeed,
    showGridLines,
    offlineMode,
    dataDirectory,
    wsConnected,
    updatePreferences,
    resetPreferences,
    pushToast,
  } = usePlatformStore();

  const modelsQ = useQuery({
    queryKey: ['models'],
    queryFn: () => platformApi.models(),
  });

  async function persistToBackend() {
    await platformApi.saveSettings({
      theme,
      reduced_motion: reducedMotion,
      default_scenario: activeScenarioId,
      playback_speed: playbackSpeed,
      show_grid_lines: showGridLines,
      offline_mode: offlineMode,
      data_directory: dataDirectory,
    });
    pushToast('System preferences saved locally & synced', 'success');
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[var(--border-subtle)] pb-4">
        <div>
          <span className="font-mono text-[10px] tracking-[0.16em] uppercase text-[#477A5C]">
            10 / SYSTEM SETTINGS &amp; RUNTIME CONFIG
          </span>
          <h1 className="mt-1 font-serif text-3xl text-[var(--text-primary)]">
            Workspace Preferences &amp; Offline Runtime
          </h1>
          <p className="mt-1 text-xs text-[var(--text-secondary)] max-w-3xl">
            Configure theme polarity, reduced-motion accessibility, map gridlines, default scenario selection, playback
            cadence, and offline dataset paths. Changes persist in `localStorage` and SQLite.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => void persistToBackend()}
            className="inline-flex items-center gap-1.5 border border-[#477A5C] bg-[#477A5C]/25 px-3 py-1.5 font-mono text-xs text-[#F3F1E7]"
          >
            <Save className="w-3.5 h-3.5" /> Save Settings
          </button>
          <button
            type="button"
            onClick={() => {
              resetPreferences();
              pushToast('Preferences restored to defaults', 'info');
            }}
            className="inline-flex items-center gap-1.5 border border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-3 py-1.5 font-mono text-xs text-[var(--text-primary)]"
          >
            <RotateCcw className="w-3.5 h-3.5" /> Reset Defaults
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Appearance & Accessibility */}
        <PanelCard className="space-y-4">
          <PanelHeader title="Appearance &amp; Map Visualisation" meta="Local + Backend Sync" />

          <div className="flex items-center justify-between border-b border-[var(--border-subtle)]/50 pb-3">
            <div>
              <div className="font-mono text-xs">Surface Theme</div>
              <div className="text-[11px] text-[var(--text-secondary)]">Switch between tactical dark and light paper mode</div>
            </div>
            <div className="flex gap-1.5 font-mono text-xs">
              {(['dark', 'light'] as const).map((mode) => (
                <button
                  key={mode}
                  type="button"
                  onClick={() => updatePreferences({ theme: mode })}
                  className={`border px-3 py-1 uppercase ${
                    theme === mode
                      ? 'border-[#A8D5BA] bg-[#477A5C]/25 text-[#A8D5BA]'
                      : 'border-[var(--border-subtle)] text-[var(--text-secondary)]'
                  }`}
                >
                  {mode}
                </button>
              ))}
            </div>
          </div>

          <label className="flex items-center justify-between border-b border-[var(--border-subtle)]/50 pb-3 cursor-pointer">
            <div>
              <div className="font-mono text-xs">Reduced Motion Preference</div>
              <div className="text-[11px] text-[var(--text-secondary)]">Disable cinematic video autoplay &amp; GSAP transitions</div>
            </div>
            <input
              type="checkbox"
              checked={reducedMotion}
              onChange={(e) => updatePreferences({ reduced_motion: e.target.checked })}
            />
          </label>

          <label className="flex items-center justify-between border-b border-[var(--border-subtle)]/50 pb-3 cursor-pointer">
            <div>
              <div className="font-mono text-xs">Terrain 64×64 Grid Overlay</div>
              <div className="text-[11px] text-[var(--text-secondary)]">Show 100m map square lines over terrain heatmaps</div>
            </div>
            <input
              type="checkbox"
              checked={showGridLines}
              onChange={(e) => updatePreferences({ show_grid_lines: e.target.checked })}
            />
          </label>

          <div className="flex items-center justify-between">
            <div>
              <div className="font-mono text-xs">Playback Cadence</div>
              <div className="text-[11px] text-[var(--text-secondary)]">Simulation step multiplier (10m per frame)</div>
            </div>
            <select
              value={String(playbackSpeed)}
              onChange={(e) => updatePreferences({ playback_speed: Number(e.target.value) })}
              className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-2.5 py-1 font-mono text-xs"
            >
              <option value="0.5">0.5x</option>
              <option value="1">1.0x</option>
              <option value="2">2.0x</option>
            </select>
          </div>
        </PanelCard>

        {/* Scenario, Data Directory & System Status */}
        <PanelCard className="space-y-4">
          <PanelHeader
            title="Offline Execution &amp; Runtime Status"
            meta="Version 0.3.0"
            right={<MonitorCog className="w-4 h-4 text-[#A8D5BA]" />}
          />

          <div className="flex items-center justify-between border-b border-[var(--border-subtle)]/50 pb-3">
            <div>
              <div className="font-mono text-xs">Default Active Scenario</div>
              <div className="text-[11px] text-[var(--text-secondary)]">Synced across Mission, Digital Twin, and Blackout Lab</div>
            </div>
            <select
              value={activeScenarioId}
              onChange={(e) => {
                setActiveScenarioId(e.target.value);
                updatePreferences({ default_scenario: e.target.value });
              }}
              className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-2.5 py-1 font-mono text-xs"
            >
              <option value="BLIND01">BLIND01</option>
              <option value="BLIND02">BLIND02</option>
              <option value="CAL01">CAL01</option>
              <option value="steady">steady</option>
            </select>
          </div>

          <label className="flex items-center justify-between border-b border-[var(--border-subtle)]/50 pb-3 cursor-pointer">
            <div>
              <div className="font-mono text-xs">Force Offline Demonstration Mode</div>
              <div className="text-[11px] text-[var(--text-secondary)]">Use only local map data saved on this computer (no internet needed)</div>
            </div>
            <input
              type="checkbox"
              checked={offlineMode}
              onChange={(e) => updatePreferences({ offline_mode: e.target.checked })}
            />
          </label>

          <div>
            <label className="block font-mono text-[10px] text-[var(--text-secondary)] uppercase mb-1">
              Official Local Dataset Root (Read-Only Pinned for Security)
            </label>
            <input
              type="text"
              readOnly
              value={dataDirectory}
              className="w-full border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2 font-mono text-xs text-[var(--text-secondary)] cursor-not-allowed"
            />
          </div>

          <div className="grid grid-cols-2 gap-2 pt-2 font-mono text-xs">
            <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2.5 flex items-center justify-between">
              <span className="text-[var(--text-secondary)]">WEBSOCKET</span>
              {wsConnected ? (
                <span className="inline-flex items-center gap-1 text-[#A8D5BA]">
                  <Wifi className="w-3.5 h-3.5" /> Connected
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 text-[#EAB54D]">
                  <WifiOff className="w-3.5 h-3.5" /> Standby
                </span>
              )}
            </div>
            <div className="border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-2.5 flex items-center justify-between">
              <span className="text-[var(--text-secondary)]">MODELS LOADED</span>
              <IntegrityBadge status={`${modelsQ.data?.length ?? 0} Active`} />
            </div>
          </div>
        </PanelCard>
      </div>
    </div>
  );
}
