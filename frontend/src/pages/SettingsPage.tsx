/**
 * Settings page (Chunk 3.3 — Tier 3 user-only controls):
 *   - Per-user data paths & SessionStore memory budget
 *   - Local NIST Handbook & ASD database status + row counts
 *   - Tier-3 background NIST Handbook database builder with streamed progress & Cancel
 */

import { useCallback, useEffect, useState } from 'react';
import {
  cancelJob,
  listJobs,
  type CoreStatusResponse,
  type UpdateCheckResponse,
} from '../api/core';
import { ApiError, streamJobEvents, type JobStatusResponse } from '../api/http';
import { parseElementSymbols } from '../api/nistFilter';
import { getNistStatus, startNistBuild, type NISTStatusResponse } from '../api/nist';
import { McpSetupCard } from '../components/McpSetupCard';

interface SettingsPageProps {
  coreStatus: CoreStatusResponse | null;
  onRefreshStatus: () => void;
  updateInfo: UpdateCheckResponse | null;
  onCheckUpdates: () => Promise<UpdateCheckResponse | null>;
}

export function SettingsPage({
  coreStatus,
  onRefreshStatus,
  updateInfo,
  onCheckUpdates,
}: SettingsPageProps) {
  const [nistStatus, setNistStatus] = useState<NISTStatusResponse | null>(null);
  const [elementsText, setElementsText] = useState('');
  const [forceRefresh, setForceRefresh] = useState(false);
  const [useCache, setUseCache] = useState(true);
  const [buildJob, setBuildJob] = useState<JobStatusResponse | null>(null);
  const [startingBuild, setStartingBuild] = useState(false);
  const [refreshingCore, setRefreshingCore] = useState(false);
  const [checkingNist, setCheckingNist] = useState(false);
  const [checkingUpdate, setCheckingUpdate] = useState(false);
  const [lastCheckedAt, setLastCheckedAt] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const refreshNistStatus = useCallback(async (showFeedback = false) => {
    setCheckingNist(true);
    try {
      const s = await getNistStatus();
      setNistStatus(s);
      setError(null);
      if (showFeedback) {
        setLastCheckedAt(new Date().toLocaleTimeString());
      }
    } catch (err) {
      setError(err instanceof ApiError || err instanceof Error ? err.message : String(err));
    } finally {
      setCheckingNist(false);
    }
  }, []);

  const attachToJob = useCallback(
    async (jobId: string) => {
      try {
        const finalJob = await streamJobEvents(jobId, (ev) => setBuildJob(ev));
        setBuildJob(null);
        if (finalJob.state === 'cancelled') {
          setNotice('NIST database build was cancelled.');
        } else if (finalJob.state === 'failed') {
          setError(finalJob.error ?? 'NIST database build failed.');
        } else {
          setNotice('NIST Handbook database build finished.');
          await refreshNistStatus(true);
          onRefreshStatus();
        }
      } catch (err) {
        setBuildJob(null);
        setError(err instanceof ApiError || err instanceof Error ? err.message : String(err));
      }
    },
    [refreshNistStatus, onRefreshStatus],
  );

  useEffect(() => {
    void refreshNistStatus(false);
    // Re-attach if a NIST build job is already active (e.g. started before switching tabs).
    void listJobs()
      .then((res) => {
        const active = res.jobs.find(
          (j) => j.kind === 'nist.build' && (j.state === 'queued' || j.state === 'running'),
        );
        if (active) {
          setBuildJob(active);
          void attachToJob(active.job_id);
        }
      })
      .catch(() => {
        // Ignore if backend is offline
      });
  }, [refreshNistStatus, attachToJob]);

  async function handleRefreshCore() {
    setRefreshingCore(true);
    try {
      await Promise.resolve(onRefreshStatus());
      await refreshNistStatus(true);
    } finally {
      setRefreshingCore(false);
    }
  }

  async function handleCheckUpdates() {
    setCheckingUpdate(true);
    try {
      await onCheckUpdates();
    } finally {
      setCheckingUpdate(false);
    }
  }

  async function handleStartBuild() {
    if (startingBuild || buildJob !== null) return;
    setError(null);
    setNotice(null);
    setStartingBuild(true);

    const parsed = parseElementSymbols(elementsText);
    const parsedElements = parsed.length > 0 ? parsed : null;

    try {
      const submitted = await startNistBuild({
        source: 'handbook',
        elements: parsedElements,
        force_refresh: forceRefresh,
        use_cache: useCache,
      });
      await attachToJob(submitted.job_id);
    } catch (err) {
      setBuildJob(null);
      setError(err instanceof ApiError || err instanceof Error ? err.message : String(err));
    } finally {
      setStartingBuild(false);
    }
  }

  async function handleCancelBuild() {
    if (!buildJob) return;
    try {
      await cancelJob(buildJob.job_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  const pct =
    buildJob && buildJob.total > 0 ? Math.round((buildJob.done / buildJob.total) * 100) : 0;

  return (
    <div className="page page-narrow">
      <header className="page-header">
        <h1>Settings</h1>
        <p className="muted">
          Local paths, in-memory session budget, and user-only (Tier 3) NIST database management.
        </p>
      </header>

      {/* Core status & paths */}
      <section className="card">
        <div className="section-header">
          <div>
            <h2>Local environment &amp; SessionStore</h2>
            {lastCheckedAt && <p className="muted">Last refreshed at {lastCheckedAt}</p>}
          </div>
          <div className="button-group">
            <button
              type="button"
              className="btn-secondary"
              disabled={checkingUpdate}
              onClick={() => void handleCheckUpdates()}
            >
              {checkingUpdate ? 'Checking...' : 'Check for updates'}
            </button>
            <button
              type="button"
              className="btn-secondary"
              disabled={refreshingCore}
              onClick={() => void handleRefreshCore()}
            >
              {refreshingCore ? 'Refreshing...' : 'Refresh'}
            </button>
          </div>
        </div>

        {updateInfo && (
          updateInfo.update_available ? (
            <div className="alert alert-ok update-settings-row">
              <span>
                <strong>Update available:</strong> ElementBench v{updateInfo.latest_version} is
                ready (installed: v{updateInfo.current_version}).
              </span>
              <div className="button-group">
                <a
                  href={updateInfo.release_url}
                  target="_blank"
                  rel="noreferrer"
                  className="btn-primary btn-xs update-link"
                >
                  Download ↗
                </a>
                <a
                  href={updateInfo.release_notes_url}
                  target="_blank"
                  rel="noreferrer"
                  className="btn-secondary btn-xs update-link"
                >
                  Release notes
                </a>
              </div>
            </div>
          ) : updateInfo.error ? (
            <p className="muted">{updateInfo.error}</p>
          ) : (
            <p className="muted">
              <span className="status-badge status-ok">Up to date</span> ElementBench v
              {updateInfo.current_version}
              {updateInfo.latest_version ? ` (latest GitHub release: v${updateInfo.latest_version})` : ''}.
            </p>
          )
        )}

        {coreStatus ? (
          <div className="details-grid">
            <div>
              <strong>elementbench version:</strong> <code>{coreStatus.version}</code>
            </div>
            <div>
              <strong>Data folder:</strong> <code>{coreStatus.paths.data_dir}</code>
            </div>
            <div>
              <strong>NIST DB:</strong> <code>{coreStatus.paths.nist_db}</code>
            </div>
            <div>
              <strong>NIST page cache:</strong> <code>{coreStatus.paths.nist_cache}</code>
            </div>
            <div>
              <strong>Session memory:</strong>{' '}
              {(coreStatus.session.total_estimated_bytes / 1e6).toFixed(1)} MB ·{' '}
              {coreStatus.session.counts_by_bucket.datasets} dataset(s),{' '}
              {coreStatus.session.counts_by_bucket.studies} study(ies)
            </div>
          </div>
        ) : (
          <p className="muted">Backend offline. Start with `python scripts/dev_api.py`.</p>
        )}
      </section>

      {/* NIST database status & Tier 3 builder */}
      <section className="card">
        <div className="section-header">
          <div>
            <h2>NIST line databases (Tier 3 — user only)</h2>
            <p className="muted">
              Building or refreshing downloads Tables 1–7 politely from physics.nist.gov and keeps a
              local raw-page cache for offline rebuilds. Never exposed to LLMs / MCP.
            </p>
          </div>
          <button
            type="button"
            className="btn-secondary"
            disabled={checkingNist}
            onClick={() => void refreshNistStatus(true)}
          >
            {checkingNist ? 'Checking...' : 'Check status'}
          </button>
        </div>

        {nistStatus && (
          <div className="field-row">
            <div className="db-card">
              <h3>NIST Handbook</h3>
              <p className="muted">
                <code>{nistStatus.handbook.path}</code>
              </p>
              {nistStatus.handbook.exists ? (
                nistStatus.handbook.error ? (
                  <p>
                    <span className="status-badge status-offline">Needs rebuild</span>{' '}
                    <span className="muted">{nistStatus.handbook.error}</span>
                  </p>
                ) : (
                <>
                  <p>
                    <span className="status-badge status-ok">Ready</span>{' '}
                    {((nistStatus.handbook.size_bytes ?? 0) / 1e6).toFixed(1)} MB ·{' '}
                    {nistStatus.handbook.elements ?? 0} elements
                  </p>
                  {nistStatus.handbook.rows && (
                    <div className="param-chips">
                      {Object.entries(nistStatus.handbook.rows).map(([tbl, count]) => (
                        <span key={tbl} className="param-chip">
                          <span className="muted">{tbl}:</span> {count.toLocaleString()}
                        </span>
                      ))}
                    </div>
                  )}
                </>
                )
              ) : (
                <p>
                  <span className="status-badge status-offline">Not built yet</span>
                </p>
              )}
            </div>

            <div className="db-card">
              <h3>NIST ASD (Planned)</h3>
              <p className="muted">
                <code>{nistStatus.asd.path}</code>
              </p>
              <p>
                <span className="status-badge status-offline">
                  {nistStatus.asd.exists ? 'Present' : 'Coming in Phase 5.3'}
                </span>
              </p>
            </div>
          </div>
        )}

        <div className="field-row">
          <div className="field">
            <label htmlFor="nist-elements">
              Elements to build / top up (blank = all 99 elements)
            </label>
            <input
              id="nist-elements"
              type="text"
              value={elementsText}
              onChange={(e) => setElementsText(e.target.value)}
              placeholder="e.g. Ce, Gd, U   (or leave blank for all Z=1..99)"
            />
          </div>
        </div>

        <div className="controls-row">
          <label className="checkbox-label">
            <input
              type="checkbox"
              checked={useCache}
              onChange={(e) => setUseCache(e.target.checked)}
            />
            Use / keep raw page cache
          </label>
          <label className="checkbox-label">
            <input
              type="checkbox"
              checked={forceRefresh}
              onChange={(e) => setForceRefresh(e.target.checked)}
            />
            Force re-parse existing elements
          </label>
        </div>

        <div className="form-actions">
          <button
            type="button"
            className="btn-primary"
            disabled={startingBuild || buildJob !== null}
            onClick={() => void handleStartBuild()}
          >
            {startingBuild && !buildJob
              ? 'Starting build...'
              : buildJob
                ? 'Building NIST DB...'
                : 'Build / refresh Handbook DB'}
          </button>
          {buildJob && (
            <button type="button" className="btn-secondary" onClick={() => void handleCancelBuild()}>
              Cancel build
            </button>
          )}
        </div>

        {buildJob && (
          <div className="progress-box">
            <div className="progress-track">
              <div className="progress-fill" style={{ width: `${pct}%` }} />
            </div>
            <p className="muted">
              {buildJob.message || buildJob.state} ({buildJob.done}/{buildJob.total})
            </p>
          </div>
        )}

        {notice && <div className="alert alert-ok">{notice}</div>}
        {error && (
          <div className="alert alert-error" role="alert">
            {error}
          </div>
        )}
      </section>

      {/* Connect an AI Assistant (MCP 2.0) */}
      <McpSetupCard />
    </div>
  );
}
