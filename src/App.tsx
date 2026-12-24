import { Suspense, lazy } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { AppShell } from './components/layout/AppShell';
import { SkeletonBlock } from './components/ui/Primitives';

const LandingPage = lazy(() => import('./pages/Landing/LandingPage'));
const DashboardPage = lazy(() => import('./pages/Dashboard/DashboardPage'));
const SimulationPage = lazy(() => import('./pages/Simulation/SimulationPage'));
const IntelligencePage = lazy(() => import('./pages/Intelligence/IntelligencePage'));
const BlackoutPage = lazy(() => import('./pages/Blackout/BlackoutPage'));
const ResourcesPage = lazy(() => import('./pages/Resources/ResourcesPage'));
const ScenariosPage = lazy(() => import('./pages/Scenarios/ScenariosPage'));
const AnalyticsPage = lazy(() => import('./pages/Analytics/AnalyticsPage'));
const DataLabPage = lazy(() => import('./pages/DataLab/DataLabPage'));
const ReportsPage = lazy(() => import('./pages/Reports/ReportsPage'));
const SettingsPage = lazy(() => import('./pages/Settings/SettingsPage'));

function PageFallback() {
  return (
    <div className="p-6 space-y-4">
      <SkeletonBlock className="h-12" />
      <SkeletonBlock className="h-96" />
    </div>
  );
}

export default function App() {
  return (
    <Suspense fallback={<PageFallback />}>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route
          path="/dashboard"
          element={
            <AppShell>
              <DashboardPage />
            </AppShell>
          }
        />
        <Route
          path="/simulation"
          element={
            <AppShell>
              <SimulationPage />
            </AppShell>
          }
        />
        <Route
          path="/intelligence"
          element={
            <AppShell>
              <IntelligencePage />
            </AppShell>
          }
        />
        <Route
          path="/blackout"
          element={
            <AppShell>
              <BlackoutPage />
            </AppShell>
          }
        />
        <Route
          path="/resources"
          element={
            <AppShell>
              <ResourcesPage />
            </AppShell>
          }
        />
        <Route
          path="/scenarios"
          element={
            <AppShell>
              <ScenariosPage />
            </AppShell>
          }
        />
        <Route
          path="/analytics"
          element={
            <AppShell>
              <AnalyticsPage />
            </AppShell>
          }
        />
        <Route
          path="/data-lab"
          element={
            <AppShell>
              <DataLabPage />
            </AppShell>
          }
        />
        <Route
          path="/datasets"
          element={
            <AppShell>
              <DataLabPage />
            </AppShell>
          }
        />
        <Route
          path="/reports"
          element={
            <AppShell>
              <ReportsPage />
            </AppShell>
          }
        />
        <Route
          path="/settings"
          element={
            <AppShell>
              <SettingsPage />
            </AppShell>
          }
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  );
}
