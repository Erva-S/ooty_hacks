import { useEffect, useState } from 'react';
import { NavLink, Link, useLocation } from 'react-router-dom';
import {
  Activity,
  ChartNoAxesCombined,
  Database,
  Flame,
  Layers3,
  Menu,
  Radio,
  RefreshCw,
  ShieldAlert,
  X,
} from 'lucide-react';
import { useMission } from '../store/mission';

const links = [
  ['/dashboard', 'Command centre', Activity],
  ['/simulation', 'Simulation lab', Flame],
  ['/blackout', 'Blackout mission', ShieldAlert],
  ['/intelligence', 'Intelligence atlas', Layers3],
  ['/resources', 'Resources', Radio],
  ['/analytics', 'Impact & performance', ChartNoAxesCombined],
  ['/datasets', 'Data observatory', Database],
] as const;

export function Shell({ children }: { children: React.ReactNode }) {
  const { apiStatus, apiError, loadMissionData } = useMission();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const location = useLocation();

  useEffect(() => {
    void loadMissionData();
  }, [loadMissionData]);

  useEffect(() => {
    setMobileNavOpen(false);
  }, [location.pathname]);

  const statusLabel =
    apiStatus === 'live'
      ? 'FASTAPI LIVE'
      : apiStatus === 'loading'
        ? 'CONNECTING...'
        : apiStatus === 'error'
          ? 'BACKEND ERROR'
          : 'OFFLINE FIXTURE';

  return (
    <div className="app-shell">
      <header className="topbar">
        <Link to="/" className="brand">
          <span className="brand-icon">
            <Flame size={17} />
          </span>
          <span>
            FIREGUARD<span className="brand-ai"> AI</span>
            <small>MISSION 01 / THE FIRELINE</small>
          </span>
        </Link>

        <nav className={mobileNavOpen ? 'open' : ''} aria-label="Primary navigation">
          {links.map(([to, label, Icon]) => (
            <NavLink
              key={to}
              to={to}
              onClick={() => setMobileNavOpen(false)}
              className={({ isActive }) => (isActive ? 'nav-link active' : 'nav-link')}
            >
              <Icon size={14} />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="header-right-cluster">
          <button
            type="button"
            className="header-status header-status-btn"
            onClick={() => void loadMissionData()}
            title="Refresh backend data"
          >
            <span
              className={`live-dot ${apiStatus === 'error' ? 'red' : apiStatus === 'live' ? '' : 'orange'}`}
            />{' '}
            {statusLabel}
            <span className="header-divider" />
            <span className="demo-tag">
              {apiStatus === 'live' ? '64×64 LIVE' : 'DEMO DATA'}
            </span>
          </button>

          <button
            type="button"
            className="mobile-menu-toggle"
            aria-label={mobileNavOpen ? 'Close navigation menu' : 'Open navigation menu'}
            aria-expanded={mobileNavOpen}
            onClick={() => setMobileNavOpen((v) => !v)}
          >
            {mobileNavOpen ? <X size={18} /> : <Menu size={18} />}
          </button>
        </div>
      </header>

      {apiStatus === 'error' && (
        <div className="api-error-banner" role="alert">
          <span>
            Backend connection failed ({apiError}). Requests do not silently fall back when{' '}
            <code>VITE_API_BASE_URL</code> is configured.
          </span>
          <button type="button" onClick={() => void loadMissionData()}>
            <RefreshCw size={12} /> RETRY
          </button>
        </div>
      )}

      {children}

      <footer className="footer">
        <span>
          FIREGUARD AI <span className="muted">· AUTONOMOUS WILDFIRE INTELLIGENCE</span>
        </span>
        <span>
          MISSION CONTROL <span className="footer-dot">●</span> OFFLINE CAPABLE
        </span>
      </footer>
    </div>
  );
}
