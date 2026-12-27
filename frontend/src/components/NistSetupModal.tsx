/**
 * First-launch setup dialog shown when `nist_handbook.sqlite` has not been built yet.
 *
 * Lets a new user download/build the local NIST Handbook database (full Z=1-99 or a
 * quick subset like "Ce, Gd") with live streamed progress and Cancel, or skip and
 * inspect raw `.tdms` spectra offline.
 */

import { useState } from 'react';
import {
  ApiError,
  cancelJob,
  startNistBuild,
  streamJobEvents,
  type JobStatusResponse,
  type NISTStatusResponse,
} from '../api/client';

interface NistSetupModalProps {
  nistStatus: NISTStatusResponse;
  onBuilt: () => void;
  onDismiss: () => void;
}

export function NistSetupModal({ nistStatus, onBuilt, onDismiss }: NistSetupModalProps) {
  const [buildMode, setBuildMode] = useState<'all' | 'subset'>('all');
  const [subsetText, setSubsetText] = useState<string>('Ce, Gd');
  const [job, setJob] = useState<JobStatusResponse | null>(null);
  const [starting, setStarting] = useState<boolean>(false);
  const [doneMessage, setDoneMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const isRunning = starting || (job !== null && (job.state === 'queued' || job.state === 'running'));
  const pct = job && job.total > 0 ? Math.round((job.done / job.total) * 100) : 0;

  /** Kick off `POST /api/nist/build` and stream live progress updates. */
  async function handleStartBuild() {
    if (isRunning) return;
    setError(null);
    setDoneMessage(null);

    const elements =
      buildMode === 'subset'
        ? subsetText
            .split(/[\s,]+/)
            .map((s) => {
              const t = s.trim();
              return t ? t[0].toUpperCase() + t.slice(1).toLowerCase() : '';
            })
            .filter(Boolean)
        : null;

    if (buildMode === 'subset' && elements?.length === 0) {
      setError('Enter at least one element symbol, e.g. Ce, Gd.');
      return;
    }

    setStarting(true);
    try {
      const submitted = await startNistBuild({
        source: 'handbook',
        elements,
        force_refresh: false,
        use_cache: true,
      });
      const finalJob = await streamJobEvents(submitted.job_id, (ev) => setJob(ev));
      setJob(finalJob);

      if (finalJob.state === 'succeeded') {
        setDoneMessage('NIST Handbook database is ready!');
        onBuilt();
      } else if (finalJob.state === 'cancelled') {
        setError('Build cancelled. You can finish building anytime on the Settings page.');
      } else if (finalJob.state === 'failed') {
        setError(finalJob.error ?? 'NIST build failed.');
      }
    } catch (err) {
      setJob(null);
      setError(
        err instanceof ApiError || err instanceof Error
          ? err.message
          : 'Failed to start NIST build. Please try again.',
      );
    } finally {
      setStarting(false);
    }
  }

  /** Cancel an in-progress NIST build job. */
  async function handleCancelBuild() {
    if (!job) return;
    try {
      await cancelJob(job.job_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to cancel NIST build. Please try again.');
    }
  }

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="nist-setup-title">
      <div className="modal-card">
        <div className="modal-header">
          <img src="/favicon.png" alt="" className="modal-icon" />
          <div>
            <h2 id="nist-setup-title">Welcome to LIBS Viewer</h2>
            <p className="muted">One-time setup: local NIST atomic-line database</p>
          </div>
        </div>

        <p className="muted">
          No local NIST Handbook database was found yet. Build it once to enable NIST line overlays,
          the interactive Periodic Table, and automated line selection — all stored locally for
          offline use.
        </p>

        <div className="modal-path-box">
          <span className="muted">Database location: </span>
          <code>{nistStatus.handbook.path}</code>
        </div>

        {!doneMessage && (
          <>
            <div className="segmented segmented-full">
              <button
                type="button"
                className={`seg-btn ${buildMode === 'all' ? 'seg-btn-active' : ''}`}
                disabled={isRunning}
                onClick={() => setBuildMode('all')}
              >
                All elements (Z = 1–99, ~2–4 min)
              </button>
              <button
                type="button"
                className={`seg-btn ${buildMode === 'subset' ? 'seg-btn-active' : ''}`}
                disabled={isRunning}
                onClick={() => setBuildMode('subset')}
              >
                Quick subset (~5 sec)
              </button>
            </div>

            {buildMode === 'subset' && (
              <div className="field">
                <label htmlFor="setup-elements">Element symbols (comma or space separated)</label>
                <input
                  id="setup-elements"
                  type="text"
                  disabled={isRunning}
                  value={subsetText}
                  onChange={(e) => setSubsetText(e.target.value)}
                  placeholder="Ce, Gd, Fe, Ca"
                />
              </div>
            )}
          </>
        )}

        {isRunning && job && (
          <div className="progress-box">
            <div className="progress-track">
              <div className="progress-fill" style={{ width: `${pct}%` }} />
            </div>
            <p className="muted">
              {job.message || 'Downloading NIST Handbook pages...'} ({job.done}/{job.total})
            </p>
          </div>
        )}

        {doneMessage && <div className="alert alert-ok">{doneMessage}</div>}
        {error && (
          <div className="alert alert-error" role="alert">
            {error}
          </div>
        )}

        <div className="modal-actions">
          {doneMessage ? (
            <button type="button" className="btn-primary" onClick={onDismiss}>
              Start using LIBS Viewer
            </button>
          ) : isRunning ? (
            <button type="button" className="btn-secondary" onClick={() => void handleCancelBuild()}>
              Cancel build
            </button>
          ) : (
            <>
              <button type="button" className="btn-secondary" onClick={onDismiss}>
                Skip for now
              </button>
              <button
                type="button"
                className="btn-primary"
                onClick={() => void handleStartBuild()}
              >
                Build NIST database
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
