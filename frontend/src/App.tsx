/**
 * Top-level application shell:
 *   - Instrument switcher (`LIBS` active, `ICP-MS` planned placeholder)
 *   - Page tabs (`Load`, `Inspect`, `Study`, `NIST`, `Settings`)
 *   - Live backend status indicator reading `GET /api/core/status`
 */

import { useCallback, useEffect, useState } from 'react';
import {
  checkForUpdate,
  getCoreStatus,
  getNistStatus,
  type CoreStatusResponse,
  type DatasetResponse,
  type LIBSRecipe,
  type ManifestRow,
  type NISTStatusResponse,
  type StudyResponse,
  type UpdateCheckResponse,
} from './api/client';
import { NistSetupModal } from './components/NistSetupModal';
import { DocsPage } from './pages/DocsPage';
import { InspectPage } from './pages/InspectPage';
import { LoadPage } from './pages/LoadPage';
import { NistTablesPage } from './pages/NistTablesPage';
import { SettingsPage } from './pages/SettingsPage';
import { StudyPage } from './pages/StudyPage';
import { HelpDrawer } from './components/HelpDrawer';

type Tab = 'load' | 'inspect' | 'study' | 'nist' | 'docs' | 'settings';

const DEFAULT_RECIPE: LIBSRecipe = {
  schema_version: 1,
  instrument: 'libs',
  baseline: 'snip',
  baseline_params: { max_half_window: 40 },
  lines: null,
  ref: 300,
  n_lines: 4,
  min_prominence: 0.25,
  interferents: null,
  total_row: 'Total (excl. sat.)',
  scatter: true,
};

const TABS: { id: Tab; label: string }[] = [
  { id: 'load', label: 'Load' },
  { id: 'inspect', label: 'Inspect' },
  { id: 'study', label: 'Study' },
  { id: 'nist', label: 'NIST Tables' },
  { id: 'docs', label: 'Docs' },
  { id: 'settings', label: 'Settings' },
];

const HELP_TOPICS: Record<Tab, string> = {
  load: 'libs/loading_and_manifests',
  inspect: 'libs/spectra_and_saturation',
  study: 'libs/study_recipes_and_provenance',
  nist: 'libs/nist_handbook_and_asd',
  docs: 'libs/math_compendium',
  settings: 'libs/nist_handbook_and_asd', // Reusing this until settings has its own guide
};

export function App() {
  const [activeTab, setActiveTab] = useState<Tab>('load');
  const [activeDataset, setActiveDataset] = useState<DatasetResponse | null>(null);
  const [activeStudy, setActiveStudy] = useState<StudyResponse | null>(null);
  const [recipe, setRecipe] = useState<LIBSRecipe>(DEFAULT_RECIPE);
  const [draftRows, setDraftRows] = useState<ManifestRow[]>([]);
  const [status, setStatus] = useState<CoreStatusResponse | null>(null);
  const [statusError, setStatusError] = useState<string | null>(null);
  const [nistStatus, setNistStatus] = useState<NISTStatusResponse | null>(null);
  const [showSetupModal, setShowSetupModal] = useState<boolean>(false);
  const [setupDismissed, setSetupDismissed] = useState<boolean>(false);
  const [showHelp, setShowHelp] = useState<boolean>(false);
  const [updateInfo, setUpdateInfo] = useState<UpdateCheckResponse | null>(null);
  const [updateDismissed, setUpdateDismissed] = useState<boolean>(false);

  const handleDatasetLoaded = useCallback((dataset: DatasetResponse | null) => {
    setActiveDataset(dataset);
    setDraftRows(
      dataset
        ? dataset.files.map((file) => ({
            file,
            element: null,
            sample: null,
            temperature: null,
            use_columns: null,
          }))
        : [],
    );
  }, []);

  const refreshStatus = useCallback(async () => {
    try {
      const s = await getCoreStatus();
      setStatus(s);
      setStatusError(null);
      try {
        const ns = await getNistStatus();
        setNistStatus(ns);
        if (!ns.handbook.exists && !setupDismissed) {
          setShowSetupModal(true);
        }
      } catch {
        // Non-fatal: Settings page will surface details if needed.
      }
    } catch (err) {
      setStatus(null);
      setStatusError(err instanceof Error ? err.message : 'Backend unreachable');
    }
  }, [setupDismissed]);

  const runUpdateCheck = useCallback(async () => {
    try {
      const u = await checkForUpdate();
      setUpdateInfo(u);
      return u;
    } catch {
      return null;
    }
  }, []);

  useEffect(() => {
    void refreshStatus();
    void runUpdateCheck();
  }, [refreshStatus, runUpdateCheck]);

  return (
    <div className="app-shell">
      <nav className="topbar">
        <div className="topbar-left">
          <span className="brand">ElementBench</span>
          <div className="instrument-switcher" aria-label="Instrument">
            <button type="button" className="pill pill-active">
              LIBS
            </button>
            <button type="button" className="pill pill-disabled" disabled title="Coming in Phase 6">
              ICP-MS (Planned)
            </button>
          </div>
        </div>

        <div className="nav-tabs" role="tablist">
          {TABS.map((tab) => (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={activeTab === tab.id}
              className={`nav-tab ${activeTab === tab.id ? 'nav-tab-active' : ''}`}
              onClick={() => setActiveTab(tab.id)}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div className="topbar-right">
          <button
            type="button"
            className="btn-secondary"
            aria-expanded={showHelp}
            onClick={() => setShowHelp((v) => !v)}
            title={showHelp ? 'Close help' : 'Open help'}
          >
            Help
          </button>
          {status ? (
            <span className="status-badge status-ok" title={`Data dir: ${status.paths.data_dir}`}>
              v{status.version} · {(status.session.total_estimated_bytes / 1e6).toFixed(1)} MB
            </span>
          ) : (
            <span
              className="status-badge status-offline"
              title={statusError ?? 'Start backend with: python scripts/dev_api.py'}
            >
              API offline
            </span>
          )}
        </div>
      </nav>

      {updateInfo?.update_available && !updateDismissed && (
        <div className="update-banner" role="status">
          <span>
            <strong>Update available:</strong> ElementBench v{updateInfo.latest_version} is out
            (current: v{updateInfo.current_version}).
          </span>
          <div className="button-group">
            <a
              href={updateInfo.release_url}
              target="_blank"
              rel="noreferrer"
              className="btn-primary btn-xs update-link"
            >
              Download update ↗
            </a>
            <a
              href={updateInfo.release_notes_url}
              target="_blank"
              rel="noreferrer"
              className="btn-secondary btn-xs update-link"
            >
              Release notes
            </a>
            <button
              type="button"
              className="btn-secondary btn-xs"
              aria-label="Dismiss update notification"
              onClick={() => setUpdateDismissed(true)}
            >
              ×
            </button>
          </div>
        </div>
      )}

      <main className="main-content">
        {activeTab === 'load' && (
          <LoadPage
            activeDataset={activeDataset}
            onDatasetLoaded={handleDatasetLoaded}
            onSessionChanged={() => void refreshStatus()}
            onOpenInspect={() => setActiveTab('inspect')}
          />
        )}
        {activeTab === 'inspect' && (
          <InspectPage
            dataset={activeDataset}
            recipe={recipe}
            onRecipeChange={setRecipe}
            draftRows={draftRows}
            onDraftRowsChange={setDraftRows}
            onNavigateToLoad={() => setActiveTab('load')}
          />
        )}
        {activeTab === 'study' && (
          <StudyPage
            dataset={activeDataset}
            recipe={recipe}
            draftRows={draftRows}
            activeStudy={activeStudy}
            onStudyChange={setActiveStudy}
            onSessionChanged={() => void refreshStatus()}
            onNavigateToLoad={() => setActiveTab('load')}
            onNavigateToInspect={() => setActiveTab('inspect')}
          />
        )}
        {activeTab === 'nist' && (
          <NistTablesPage onNavigateToSettings={() => setActiveTab('settings')} />
        )}
        {activeTab === 'docs' && <DocsPage />}
        {activeTab === 'settings' && (
          <SettingsPage
            coreStatus={status}
            onRefreshStatus={() => void refreshStatus()}
            updateInfo={updateInfo}
            onCheckUpdates={runUpdateCheck}
          />
        )}
      </main>
      {showSetupModal && nistStatus && (
        <NistSetupModal
          nistStatus={nistStatus}
          onBuilt={() => void refreshStatus()}
          onDismiss={() => {
            setShowSetupModal(false);
            setSetupDismissed(true);
          }}
        />
      )}
      {showHelp && <HelpDrawer initialTopic={HELP_TOPICS[activeTab]} onClose={() => setShowHelp(false)} />}
      </div>
  );
}