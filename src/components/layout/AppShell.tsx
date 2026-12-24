import { useEffect, useState, type ReactNode } from 'react';
import { Link, NavLink, useNavigate } from 'react-router-dom';
import {
  Activity,
  Bell,
  Brain,
  ChartNoAxesCombined,
  Command,
  Database,
  FileText,
  Flame,
  GitCompareArrows,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Presentation,
  Radio,
  Settings,
  ShieldAlert,
  User,
  WifiOff,
  X,
} from 'lucide-react';
import { cn } from '../../lib/utils';
import { demoMode } from '../../services/api';
import { useMission } from '../../store/mission';
import { usePlatformStore } from '../../stores/platformStore';
import { useSimulationSocket } from '../../hooks/useSimulationSocket';
import { CommandPalette } from './CommandPalette';
import { JudgeDemoBar } from './JudgeDemoBar';

const SIDEBAR_ITEMS = [
  { to: '/dashboard', code: '01', label: 'Mission Overview', icon: Activity },
  { to: '/simulation', code: '02', label: 'Wildfire Digital Twin', icon: Flame },
  { to: '/intelligence', code: '03', label: 'AI Risk Intelligence', icon: Brain },
  { to: '/blackout', code: '04', label: 'Blackout Intelligence', icon: ShieldAlert },
  { to: '/resources', code: '05', label: 'Resource Management', icon: Radio },
  { to: '/scenarios', code: '06', label: 'Scenario Comparison', icon: GitCompareArrows },
  { to: '/analytics', code: '07', label: 'Performance Analytics', icon: ChartNoAxesCombined },
  { to: '/data-lab', code: '08', label: 'Dataset & Model Lab', icon: Database },
  { to: '/reports', code: '09', label: 'Incident Reports', icon: FileText },
  { to: '/settings', code: '10', label: 'Settings', icon: Settings },
] as const;

export function AppShell({ children }: { children: ReactNode }) {
  const navigate = useNavigate();
  const { apiStatus, apiError, loadMissionData } = useMission();
  const {
    activeScenarioId,
    setActiveScenarioId,
    checkpointStep,
    setCheckpointStep,
    sidebarCollapsed,
    toggleSidebar,
    setCommandPaletteOpen,
    judgeDemoStep,
    setJudgeDemoStep,
    offlineMode,
    notifications,
    toasts,
    dismissToast,
  } = usePlatformStore();

  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);

  useEffect(() => {
    void loadMissionData();
  }, [loadMissionData]);

  useSimulationSocket();

  const handleScenarioSwitch = (nextId: string) => {
    setActiveScenarioId(nextId);
    if (nextId === 'steady' && checkpointStep > 18) {
      setCheckpointStep(12);
    } else if (nextId !== 'steady' && checkpointStep < 18) {
      setCheckpointStep(30);
    }
  };

  const topbarSteps = activeScenarioId === 'steady' ? [0, 3, 6, 9, 12, 15, 18] : [18, 30, 42, 54, 66];

  const isOffline = offlineMode || demoMode || apiStatus === 'demo';
  const statusText =
    apiStatus === 'live' && !offlineMode
      ? 'BACKEND LIVE'
      : apiStatus === 'error'
        ? 'BACKEND ERROR'
        : apiStatus === 'loading'
          ? 'SYNCING'
          : 'OFFLINE DEMO';

  return (
    <div className="min-h-screen flex bg-[var(--bg-primary)] text-[var(--text-primary)] font-sans overflow-x-clip">
      <CommandPalette />

      {/* Desktop Collapsible Sidebar */}
      <aside
        className={cn(
          'hidden lg:flex flex-col shrink-0 border-r border-[var(--border-subtle)] bg-[var(--bg-secondary)] transition-all duration-200',
          sidebarCollapsed ? 'w-16' : 'w-60',
        )}
        aria-label="Global workspace sidebar"
      >
        <div className="h-16 px-4 flex items-center justify-between border-b border-[var(--border-subtle)]">
          <Link to="/" className="flex items-center gap-2.5 overflow-hidden">
            <span className="w-7 h-7 shrink-0 grid place-items-center bg-[#F97316] text-[#0B100D]">
              <Flame size={15} />
            </span>
            {!sidebarCollapsed && (
              <span className="font-mono text-xs tracking-[0.14em] uppercase truncate">
                FIRELINE <span className="text-[#F97316]">AI</span>
              </span>
            )}
          </Link>
          <button
            type="button"
            onClick={toggleSidebar}
            aria-label={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            className="p-1.5 text-[var(--text-secondary)] hover:text-[var(--text-primary)] border border-transparent hover:border-[var(--border-subtle)]"
          >
            {sidebarCollapsed ? <PanelLeftOpen size={15} /> : <PanelLeftClose size={15} />}
          </button>
        </div>

        <nav className="flex-1 py-3 px-2 space-y-1 overflow-y-auto" aria-label="Primary pages">
          {SIDEBAR_ITEMS.map(({ to, code, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              title={label}
              className={({ isActive }) =>
                cn(
                  'flex items-center gap-2.5 px-2.5 py-2 text-xs transition-colors border-l-2',
                  isActive
                    ? 'border-[#F97316] bg-[var(--bg-surface)] text-[var(--text-primary)] font-medium'
                    : 'border-transparent text-[var(--text-secondary)] hover:bg-[var(--bg-surface)]/60 hover:text-[var(--text-primary)]',
                )
              }
            >
              <Icon size={15} className="shrink-0" />
              {!sidebarCollapsed && (
                <span className="truncate flex-1">
                  <span className="font-mono text-[10px] opacity-60 mr-1.5">{code}</span>
                  {label}
                </span>
              )}
            </NavLink>
          ))}
        </nav>

        {!sidebarCollapsed && (
          <div className="p-3 border-t border-[var(--border-subtle)] text-[10px] font-mono text-[var(--text-secondary)] space-y-1">
            <div className="text-[var(--intelligence-accent)]">64×64 GRID · 100M/CELL</div>
            <div>10 MIN STEP · OFFLINE CAPABLE</div>
          </div>
        )}
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="sticky top-0 z-30 h-16 px-4 lg:px-6 border-b border-[var(--border-subtle)] bg-[var(--bg-secondary)]/95 backdrop-blur flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <button
              type="button"
              onClick={() => setMobileMenuOpen((v) => !v)}
              aria-label={mobileMenuOpen ? 'Close navigation menu' : 'Open navigation menu'}
              aria-expanded={mobileMenuOpen}
              className="lg:hidden p-2 border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-primary)]"
            >
              {mobileMenuOpen ? <X size={16} /> : <Menu size={16} />}
            </button>

            <label className="hidden sm:flex items-center gap-1.5 border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 font-mono text-[10px]">
              <span className="text-[var(--text-secondary)]">SCENARIO</span>
              <select
                aria-label="Global scenario selector"
                value={activeScenarioId}
                onChange={(e) => handleScenarioSwitch(e.target.value)}
                className="bg-transparent text-[var(--text-primary)] outline-none"
              >
                <option value="BLIND01" className="bg-[#111914]">BLIND01 (Blackout)</option>
                <option value="BLIND02" className="bg-[#111914]">BLIND02 (Wind Shift)</option>
                <option value="CAL01" className="bg-[#111914]">CAL01 (Calibration)</option>
                <option value="steady" className="bg-[#111914]">steady (Synthetic)</option>
              </select>
            </label>

            <label className="hidden md:flex items-center gap-1.5 border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 font-mono text-[10px]">
              <span className="text-[var(--text-secondary)]">T+</span>
              <select
                aria-label="Global simulation timestamp"
                value={topbarSteps.includes(checkpointStep) ? checkpointStep : topbarSteps[0]}
                onChange={(e) => setCheckpointStep(Number(e.target.value))}
                className="bg-transparent text-[var(--text-primary)] outline-none"
              >
                {topbarSteps.map((cp) => (
                  <option key={cp} value={cp} className="bg-[#111914]">
                    STEP {cp} ({cp * 10}m)
                  </option>
                ))}
              </select>
            </label>

            <span className="hidden xl:inline-flex border border-[var(--border-subtle)] px-2 py-1 font-mono text-[10px] text-[var(--text-secondary)]">
              DATA v1.0.0
            </span>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => {
                setJudgeDemoStep(judgeDemoStep === null ? 0 : null);
                if (judgeDemoStep === null) navigate('/dashboard');
              }}
              className="hidden sm:inline-flex items-center gap-1.5 border border-[#477A5C]/60 bg-[#477A5C]/15 px-2.5 py-1.5 font-mono text-[10px] text-[#A8D5BA] hover:bg-[#477A5C]/25"
            >
              <Presentation size={13} />
              <span>{judgeDemoStep === null ? 'JUDGE DEMO' : 'DEMO ACTIVE'}</span>
            </button>

            <button
              type="button"
              onClick={() => setCommandPaletteOpen(true)}
              aria-label="Open command palette"
              className="inline-flex items-center gap-1.5 border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 font-mono text-[10px] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
            >
              <Command size={12} />
              <span className="hidden sm:inline">SEARCH</span>
              <kbd className="text-[9px] opacity-75">Ctrl+K</kbd>
            </button>

            {isOffline && (
              <span className="hidden md:inline-flex items-center gap-1 border border-[#EAB54D]/50 bg-[#EAB54D]/10 px-2 py-1 font-mono text-[9px] text-[#EAB54D]">
                <WifiOff size={11} /> OFFLINE CAPABLE
              </span>
            )}

            <button
              type="button"
              onClick={() => void loadMissionData()}
              title="Refresh connectivity and backend status"
              className="inline-flex items-center gap-1.5 border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2.5 py-1.5 font-mono text-[10px]"
            >
              <span
                className={cn(
                  'w-2 h-2 rounded-full',
                  apiStatus === 'error'
                    ? 'bg-[#DC493A]'
                    : apiStatus === 'live'
                      ? 'bg-[#A8D5BA]'
                      : 'bg-[#EAB54D]',
                )}
              />
              <span>{statusText}</span>
            </button>

            <div className="relative">
              <button
                type="button"
                aria-label="Toggle notification centre"
                onClick={() => setNotifOpen((v) => !v)}
                className="p-2 border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] relative"
              >
                <Bell size={14} />
                {notifications.length > 0 && (
                  <span className="absolute -top-1 -right-1 w-3.5 h-3.5 bg-[#F97316] text-[#0B100D] text-[9px] font-mono grid place-items-center">
                    {Math.min(9, notifications.length)}
                  </span>
                )}
              </button>
              {notifOpen && (
                <div className="absolute right-0 mt-2 w-72 border border-[var(--border-subtle)] bg-[var(--bg-secondary)] shadow-xl p-3 z-40 space-y-2">
                  <div className="flex justify-between items-center font-mono text-[10px] text-[var(--text-secondary)] pb-1 border-b border-[var(--border-subtle)]">
                    <span>NOTIFICATION CENTRE</span>
                    <button type="button" onClick={() => setNotifOpen(false)}>
                      <X size={12} />
                    </button>
                  </div>
                  <div className="max-h-56 overflow-y-auto space-y-2">
                    {notifications.map((n) => (
                      <div key={n.id} className="text-xs border-b border-[var(--border-subtle)]/40 pb-1.5">
                        <div className="font-mono text-[9px] text-[var(--intelligence-accent)] uppercase">{n.type}</div>
                        <div className="text-[var(--text-primary)]">{n.message}</div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>

            <Link
              to="/settings"
              aria-label="Operator profile and settings"
              className="hidden sm:grid w-8 h-8 place-items-center border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              title="Analyst Session · Settings"
            >
              <User size={14} />
            </Link>
          </div>
        </header>

        {/* Mobile Drawer */}
        {mobileMenuOpen && (
          <nav
            className="lg:hidden border-b border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-4 py-3 grid grid-cols-2 sm:grid-cols-3 gap-2"
            aria-label="Mobile navigation drawer"
          >
            {SIDEBAR_ITEMS.map(({ to, code, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                onClick={() => setMobileMenuOpen(false)}
                className={({ isActive }) =>
                  cn(
                    'flex items-center gap-2 px-2.5 py-2 border text-xs',
                    isActive
                      ? 'border-[#F97316] bg-[var(--bg-surface)] text-[var(--text-primary)]'
                      : 'border-[var(--border-subtle)] text-[var(--text-secondary)]',
                  )
                }
              >
                <Icon size={13} />
                <span className="truncate font-mono text-[10px]">
                  {code} {label}
                </span>
              </NavLink>
            ))}
          </nav>
        )}

        <JudgeDemoBar />

        {apiStatus === 'error' && apiError && (
          <div className="border-b border-[#DC493A]/50 bg-[#DC493A]/15 px-4 py-2 flex items-center justify-between text-xs text-[#F3F1E7]" role="alert">
            <span>Backend error: {apiError}</span>
            <button
              type="button"
              onClick={() => void loadMissionData()}
              className="border border-[#DC493A] px-2.5 py-1 font-mono text-[10px]"
            >
              RETRY
            </button>
          </div>
        )}

        <main className="flex-1 p-4 lg:p-6 max-w-[1680px] w-full mx-auto">{children}</main>

        {/* Toasts */}
        {toasts.length > 0 && (
          <div className="fixed bottom-4 right-4 z-50 space-y-2 max-w-sm">
            {toasts.map((t) => (
              <div
                key={t.id}
                role="status"
                className="flex items-center justify-between gap-3 border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3.5 py-2.5 text-xs shadow-xl"
              >
                <span>{t.message}</span>
                <button type="button" onClick={() => dismissToast(t.id)} aria-label="Dismiss toast">
                  <X size={13} />
                </button>
              </div>
            ))}
          </div>
        )}

        <footer className="border-t border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-4 lg:px-6 py-3 flex flex-wrap items-center justify-between gap-2 font-mono text-[10px] text-[var(--text-secondary)]">
          <span>FIRELINE AI · 64×64 GRID · LOCAL TERRAIN COORDINATES (100M)</span>
          <span>EXPERIMENTAL DECISION-SUPPORT MODEL — NOT AN AUTONOMOUS EMERGENCY DIRECTIVE</span>
        </footer>
      </div>
    </div>
  );
}
