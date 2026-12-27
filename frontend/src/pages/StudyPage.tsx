/**
 * Study page (Chunks 3.3 & 3.5):
 *   - 2-column desktop workspace matching Inspect (left Recipe sidebar + full-width results canvas)
 *   - Exposes key LIBSRecipe knobs (ref temperature, lines/element, min prominence, extra interferents)
 *   - Runs `POST /api/libs/studies` in the background with live streamed NDJSON progress & Cancel
 *   - Displays full-width RatioPlot, single-or-all-temperature spectrum inspector (Raw+Corrected /
 *     Corrected-only), transparent LineSelectionPanel (chosen vs rejected + click-to-zoom),
 *     all data tables, and `.zip` export
 */

import { useEffect, useMemo, useState } from 'react';
import type { Float32Frame } from '../api/binary';
import { cancelJob } from '../api/core';
import { ApiError, streamJobEvents, type JobStatusResponse } from '../api/http';
import {
  downloadStudyZip,
  getStudy,
  getStudySpectrum,
  submitStudy,
  unloadStudy,
  type DatasetResponse,
  type LIBSRecipe,
  type ManifestRow,
  type StudyResponse,
} from '../api/libs';
import type { NISTLineRecord } from '../api/nist';
import { findMissingManifestLabels } from '../api/nistFilter';
import { DataTable } from '../components/DataTable';
import { LineSelectionPanel } from '../components/LineSelectionPanel';
import { RatioPlot } from '../components/RatioPlot';
import { SpectrumPlot } from '../components/SpectrumPlot';

type StudyTab = 'figures' | 'lines' | 'r_rel' | 'r_direct' | 'areas' | 'scatter';

interface StudyPageProps {
  dataset: DatasetResponse | null;
  recipe: LIBSRecipe;
  draftRows: ManifestRow[];
  activeStudy: StudyResponse | null;
  onStudyChange: (study: StudyResponse | null) => void;
  onSessionChanged: () => void;
  onNavigateToLoad: () => void;
  onNavigateToInspect: () => void;
}

export function StudyPage({
  dataset,
  recipe,
  draftRows,
  activeStudy,
  onStudyChange,
  onSessionChanged,
  onNavigateToLoad,
  onNavigateToInspect,
}: StudyPageProps) {
  // Run configuration (wired straight into LIBSRecipe)
  const [useMarkedLines, setUseMarkedLines] = useState<boolean>(false);
  const [refTemp, setRefTemp] = useState<number>(recipe.ref ?? 300);
  const [nLines, setNLines] = useState<number>(recipe.n_lines ?? 4);
  const [minProminence, setMinProminence] = useState<number>(recipe.min_prominence ?? 0.25);
  const [interferentsText, setInterferentsText] = useState<string>(
    (recipe.interferents ?? []).join(', '),
  );
  const [scatter, setScatter] = useState<boolean>(recipe.scatter ?? true);
  const [patternFallback, setPatternFallback] = useState<string>('');
  const [tempsFallback, setTempsFallback] = useState<string>('');

  // Background job progress
  const [runningJob, setRunningJob] = useState<JobStatusResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [exporting, setExporting] = useState<boolean>(false);

  // Results viewer state
  const [tab, setTab] = useState<StudyTab>('figures');
  const [logY, setLogY] = useState<boolean>(true);
  const [selectedSample, setSelectedSample] = useState<string>('');
  /** `'all'` overlays every temperature of the sample in one plot; otherwise a numeric string. */
  const [selectedTempKey, setSelectedTempKey] = useState<string>('all');
  const [showStudyBaseline, setShowStudyBaseline] = useState<boolean>(true);
  const [studyBaselineMode, setStudyBaselineMode] = useState<'split' | 'corrected'>('split');
  const [studyWlMin, setStudyWlMin] = useState<number | null>(null);
  const [studyWlMax, setStudyWlMax] = useState<number | null>(null);
  const [inspectedCandidate, setInspectedCandidate] = useState<{
    label: string;
    wavelength_nm: number;
  } | null>(null);
  const [studyFrame, setStudyFrame] = useState<Float32Frame | null>(null);

  // Keep selected sample/temperature synced when a new study completes
  useEffect(() => {
    if (!activeStudy || activeStudy.samples.length === 0) {
      setSelectedSample('');
      setSelectedTempKey('all');
      setStudyFrame(null);
      setInspectedCandidate(null);
      return;
    }
    const sample = activeStudy.samples.includes(selectedSample)
      ? selectedSample
      : activeStudy.samples[0];
    setSelectedSample(sample);
    const temps = activeStudy.temperatures[sample] ?? [];
    if (selectedTempKey !== 'all' && !temps.some((t) => String(t) === selectedTempKey)) {
      setSelectedTempKey('all');
    }
  }, [activeStudy, selectedSample, selectedTempKey]);

  // Fetch the selected study sample's binary Float32 spectrum (single temp or all temperatures)
  useEffect(() => {
    if (!activeStudy || !selectedSample) {
      setStudyFrame(null);
      return;
    }
    const controller = new AbortController();
    const numericTemp = selectedTempKey === 'all' ? null : Number(selectedTempKey);

    void getStudySpectrum(activeStudy.study_id, {
      sample: selectedSample,
      temperature: numericTemp !== null && Number.isFinite(numericTemp) ? numericTemp : null,
      baseline: showStudyBaseline,
      signal: controller.signal,
    })
      .then((frame) => {
        setStudyFrame(frame);
        if (frame.wl.length > 0) {
          const lo = frame.wl[0];
          const hi = frame.wl[frame.wl.length - 1];
          setStudyWlMin((prev) => (prev !== null && prev >= lo && prev <= hi ? prev : lo));
          setStudyWlMax((prev) => (prev !== null && prev >= lo && prev <= hi ? prev : hi));
        }
      })
      .catch((err) => {
        if (err instanceof DOMException && err.name === 'AbortError') return;
        setError(err instanceof Error ? err.message : String(err));
      });
    return () => controller.abort();
  }, [activeStudy, selectedSample, selectedTempKey, showStudyBaseline]);

  const draftGaps = useMemo(() => findMissingManifestLabels(draftRows), [draftRows]);
  const draftReady = Object.keys(draftGaps).length === 0;
  const markedLines = recipe.lines ?? null;
  const hasMarkedLines = markedLines !== null && Object.keys(markedLines).length > 0;

  // Split studyFrame (supporting both single-temperature and All-temperatures overlay)
  const { rawFrame, baseFrame } = useMemo(() => {
    if (!studyFrame) return { rawFrame: null, baseFrame: null };

    const rawNames = studyFrame.header.series_names.filter(
      (n) => !n.startsWith('baseline:') && !n.startsWith('corrected:'),
    );
    if (rawNames.length === 0) return { rawFrame: null, baseFrame: null };

    const rawSeries: Record<string, Float32Array> = {};
    const baseNames: string[] = [];
    const baseSeries: Record<string, Float32Array> = {};

    for (const name of rawNames) {
      const displayName = `${name} °C`;
      rawSeries[displayName] = studyFrame.series[name];
      const bArr = studyFrame.series[`baseline:${name}`];
      const cArr = studyFrame.series[`corrected:${name}`];
      if (bArr && cArr) {
        baseNames.push(`baseline:${displayName}`, `corrected:${displayName}`);
        baseSeries[`baseline:${displayName}`] = bArr;
        baseSeries[`corrected:${displayName}`] = cArr;
      }
    }

    const displayNames = rawNames.map((n) => `${n} °C`);
    const raw: Float32Frame = {
      header: { ...studyFrame.header, series_names: displayNames },
      wl: studyFrame.wl,
      series: rawSeries,
    };
    const base: Float32Frame | null =
      baseNames.length > 0
        ? {
            header: { ...studyFrame.header, series_names: baseNames },
            wl: studyFrame.wl,
            series: baseSeries,
          }
        : null;

    return { rawFrame: raw, baseFrame: base };
  }, [studyFrame]);

  const measuredLineMarkers = useMemo<Record<string, NISTLineRecord[]>>(() => {
    const out: Record<string, NISTLineRecord[]> = {};
    if (!activeStudy || !selectedSample) return out;
    const sampleLines = activeStudy.lines[selectedSample] ?? {};
    const records: NISTLineRecord[] = Object.entries(sampleLines).map(([label, nm]) => ({
      species: label.split(' ').slice(0, 2).join(' '),
      wavelength_nm: nm,
      intensity: null,
    }));
    if (records.length > 0) out['Measured'] = records;

    if (inspectedCandidate) {
      const alreadyMeasured = records.some(
        (r) => Math.abs(r.wavelength_nm - inspectedCandidate.wavelength_nm) < 0.01,
      );
      if (!alreadyMeasured) {
        out['Inspected candidate'] = [
          {
            species: inspectedCandidate.label.split(' ').slice(0, 2).join(' '),
            wavelength_nm: inspectedCandidate.wavelength_nm,
            intensity: null,
          },
        ];
      }
    }
    return out;
  }, [activeStudy, selectedSample, inspectedCandidate]);

  const totalPickedCount = useMemo(() => {
    if (!activeStudy) return 0;
    const unique = new Set<string>();
    for (const lineMap of Object.values(activeStudy.lines)) {
      for (const lbl of Object.keys(lineMap)) unique.add(lbl);
    }
    return unique.size;
  }, [activeStudy]);

  if (!dataset) {
    return (
      <div className="page page-narrow">
        <div className="card">
          <h1>Study</h1>
          <p className="muted">No LIBS dataset is loaded yet.</p>
          <div>
            <button type="button" className="btn-primary" onClick={onNavigateToLoad}>
              Go to Load page
            </button>
          </div>
        </div>
      </div>
    );
  }

  async function handleRunStudy() {
    if (!dataset) return;
    setError(null);

    let manifest_rows: ManifestRow[] | null = null;
    let pattern: string | null = null;
    let temperatures: number[] | null = null;

    if (!dataset.has_manifest) {
      if (draftReady) {
        manifest_rows = draftRows;
      } else if (patternFallback.trim()) {
        pattern = patternFallback.trim();
        if (tempsFallback.trim()) {
          temperatures = tempsFallback
            .split(/[\s,]+/)
            .filter(Boolean)
            .map(Number);
          if (temperatures.some((t) => !Number.isFinite(t))) {
            setError('Temperatures must be numbers, e.g. 300, 350, 400.');
            return;
          }
        }
      } else {
        setError(
          'Label the files on the Inspect page, enter a file-name pattern below, or load a manifest.',
        );
        return;
      }
    }

    let linesToUse = useMarkedLines && hasMarkedLines ? markedLines : null;
    if (linesToUse && manifest_rows) {
      const studyEls = new Set(
        manifest_rows.map((r) => r.element?.trim()).filter((e): e is string => Boolean(e)),
      );
      const filtered: Record<string, number[] | Record<string, number>> = {};
      for (const [el, vals] of Object.entries(linesToUse)) {
        if (studyEls.has(el)) filtered[el] = vals;
      }
      linesToUse = Object.keys(filtered).length > 0 ? filtered : null;
    }

    const extraInterferents = interferentsText
      .split(/[\s,]+/)
      .map((s) => s.trim())
      .filter(Boolean);

    try {
      const submitted = await submitStudy({
        dataset_id: dataset.dataset_id,
        recipe: {
          ...recipe,
          ref: refTemp,
          n_lines: nLines,
          min_prominence: minProminence,
          interferents: extraInterferents.length > 0 ? extraInterferents : null,
          scatter,
          lines: linesToUse,
        },
        manifest_rows,
        pattern,
        temperatures,
      });

      const finalJob = await streamJobEvents(submitted.job_id, (ev) => setRunningJob(ev));
      setRunningJob(null);

      if (finalJob.state === 'cancelled') {
        setError('Study was cancelled.');
        return;
      }
      if (finalJob.state === 'failed') {
        setError(finalJob.error ?? 'Study failed.');
        return;
      }

      const resultObj = finalJob.result as { study_id?: string } | null;
      if (!resultObj?.study_id) {
        setError('Study finished without returning a study_id.');
        return;
      }

      const fullStudy = await getStudy(resultObj.study_id);
      onStudyChange(fullStudy);
      onSessionChanged();
    } catch (err) {
      setRunningJob(null);
      setError(err instanceof ApiError || err instanceof Error ? err.message : String(err));
    }
  }

  async function handleCancel() {
    if (!runningJob) return;
    try {
      await cancelJob(runningJob.job_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function handleExportZip() {
    if (!activeStudy) return;
    setExporting(true);
    try {
      const blob = await downloadStudyZip(activeStudy.study_id);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `libs_study_${activeStudy.study_id.slice(0, 8)}.zip`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setExporting(false);
    }
  }

  async function handleUnloadStudy() {
    if (!activeStudy) return;
    try {
      await unloadStudy(activeStudy.study_id);
      onStudyChange(null);
      onSessionChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  function handleInspectCandidateLine(
    elementOrSample: string,
    line: { label: string; wavelength_nm: number },
  ) {
    if (!activeStudy) return;
    // Prefer a sample matching that element (or exact sample name) when jumping to Figures.
    const matchingSample =
      activeStudy.samples.find((s) => s === elementOrSample) ??
      activeStudy.samples.find((s) =>
        Object.keys(activeStudy.lines[s] ?? {}).some((lbl) => lbl.startsWith(`${elementOrSample} `)),
      ) ??
      activeStudy.samples.find((s) =>
        s.toLowerCase().includes(elementOrSample.toLowerCase()),
      );

    if (matchingSample) {
      setSelectedSample(matchingSample);
    }
    setInspectedCandidate(line);
    setStudyWlMin(Math.max(0, Number((line.wavelength_nm - 5).toFixed(2))));
    setStudyWlMax(Number((line.wavelength_nm + 5).toFixed(2)));
    setTab('figures');
  }

  const progressPct =
    runningJob && runningJob.total > 0
      ? Math.round((runningJob.done / runningJob.total) * 100)
      : 0;

  const fullStudyRange: [number, number] | null =
    studyFrame && studyFrame.wl.length > 0
      ? [studyFrame.wl[0], studyFrame.wl[studyFrame.wl.length - 1]]
      : null;
  const studyWlBounds: [number, number] | null =
    fullStudyRange &&
    studyWlMin !== null &&
    studyWlMax !== null &&
    studyWlMin < studyWlMax
      ? [studyWlMin, studyWlMax]
      : fullStudyRange;

  return (
    <div className="workspace-grid">
      {/* Left sidebar: Study Recipe & Run Controls */}
      <aside className="workspace-sidebar card">
        <div className="sidebar-section">
          <h3 className="sidebar-title">Study Recipe</h3>
          <p className="muted">
            Dataset: <code>{dataset.label || dataset.source || dataset.dataset_id.slice(0, 8)}</code>
          </p>
          <p className="muted">
            Baseline: <strong>{recipe.baseline ?? 'snip'}</strong> (
            {Object.entries(recipe.baseline_params ?? {})
              .map(([k, v]) => `${k}=${v}`)
              .join(', ')}
            )
          </p>
          <button type="button" className="btn-secondary" onClick={onNavigateToInspect}>
            Edit baseline on Inspect
          </button>
        </div>

        <div className="sidebar-section">
          <h3 className="sidebar-title">Line Selection &amp; Reference</h3>
          <div className="sidebar-grid-2">
            <div className="field">
              <label htmlFor="study-ref">Ref temp (°C)</label>
              <input
                id="study-ref"
                type="number"
                step={10}
                value={refTemp}
                onChange={(e) => setRefTemp(Number(e.target.value))}
              />
            </div>
            <div className="field">
              <label htmlFor="study-nlines">Lines / element</label>
              <input
                id="study-nlines"
                type="number"
                min={1}
                max={20}
                step={1}
                disabled={useMarkedLines && hasMarkedLines}
                value={nLines}
                onChange={(e) => setNLines(Number(e.target.value))}
              />
            </div>
          </div>

          <div className="field">
            <label htmlFor="study-prom">
              Min prominence (× median): <code>{minProminence}</code>
            </label>
            <input
              id="study-prom"
              type="range"
              min={0.05}
              max={3.0}
              step={0.05}
              disabled={useMarkedLines && hasMarkedLines}
              value={minProminence}
              onChange={(e) => setMinProminence(Number(e.target.value))}
            />
          </div>

          <div className="field">
            <label htmlFor="study-interf">Extra interferents (optional)</label>
            <input
              id="study-interf"
              type="text"
              disabled={useMarkedLines && hasMarkedLines}
              value={interferentsText}
              onChange={(e) => setInterferentsText(e.target.value)}
              placeholder="e.g. Fe, Ca (other study elements auto-checked)"
            />
          </div>

          <label className="checkbox-label">
            <input
              type="checkbox"
              checked={useMarkedLines}
              disabled={!hasMarkedLines}
              onChange={(e) => setUseMarkedLines(e.target.checked)}
            />
            Use lines marked on Inspect
            {hasMarkedLines && (
              <span className="muted">
                (
                {Object.entries(markedLines!)
                  .map(([el, w]) => `${el}:${Array.isArray(w) ? w.length : Object.keys(w).length}`)
                  .join(', ')}
                )
              </span>
            )}
          </label>

          <label className="checkbox-label">
            <input
              type="checkbox"
              checked={scatter}
              onChange={(e) => setScatter(e.target.checked)}
            />
            Compute location / shot scatter
          </label>
        </div>

        <div className="sidebar-section">
          <h3 className="sidebar-title">File Labels</h3>
          {dataset.has_manifest ? (
            <p className="muted">Using manifest loaded on the Load page.</p>
          ) : draftReady ? (
            <p className="muted">Using file labels from the Inspect draft manifest.</p>
          ) : (
            <>
              <div className="field">
                <label htmlFor="study-pattern">File-name pattern</label>
                <input
                  id="study-pattern"
                  type="text"
                  value={patternFallback}
                  onChange={(e) => setPatternFallback(e.target.value)}
                  placeholder="{element}/{sample}/*{temperature}*"
                />
              </div>
              <div className="field">
                <label htmlFor="study-temps">Temperatures (optional)</label>
                <input
                  id="study-temps"
                  type="text"
                  value={tempsFallback}
                  onChange={(e) => setTempsFallback(e.target.value)}
                  placeholder="300, 350, 400"
                />
              </div>
            </>
          )}
        </div>

        <div className="sidebar-section">
          <button
            type="button"
            className="btn-primary"
            disabled={runningJob !== null}
            onClick={() => void handleRunStudy()}
          >
            {runningJob ? 'Running study...' : 'Run study'}
          </button>

          {runningJob && (
            <>
              <button type="button" className="btn-secondary" onClick={() => void handleCancel()}>
                Cancel
              </button>
              <div className="progress-box">
                <div className="progress-track">
                  <div className="progress-fill" style={{ width: `${progressPct}%` }} />
                </div>
                <p className="muted">
                  {runningJob.message || runningJob.state} ({runningJob.done}/{runningJob.total})
                </p>
              </div>
            </>
          )}

          {error && (
            <div className="alert alert-error" role="alert">
              {error}
            </div>
          )}
        </div>
      </aside>

      {/* Right full-width results canvas */}
      <div className="workspace-main">
        {!activeStudy ? (
          <section className="card">
            <h2>Ready to run a study</h2>
            <p className="muted">
              Confirm your baseline, reference temperature, and line-selection thresholds in the
              left sidebar, then click <strong>Run study</strong>. You will see ratio trends,
              multi-temperature spectrum overlays, and a transparent breakdown of every chosen and
              rejected NIST line.
            </p>
          </section>
        ) : (
          <section className="card">
            <div className="section-header">
              <div>
                <h2>Study results</h2>
                <p className="muted">
                  {activeStudy.samples.length} sample(s) · {totalPickedCount} measured line(s) · ID{' '}
                  <code>{activeStudy.study_id.slice(0, 8)}</code>
                </p>
              </div>
              <div className="button-group">
                <button
                  type="button"
                  className="btn-primary"
                  disabled={exporting}
                  onClick={() => void handleExportZip()}
                >
                  {exporting ? 'Preparing zip...' : 'Download results (.zip)'}
                </button>
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={() => void handleUnloadStudy()}
                >
                  Unload
                </button>
              </div>
            </div>

            {Object.keys(activeStudy.skipped_lines).length > 0 && (
              <div className="alert alert-warn">
                <strong>Some marked lines had no clear peak at the reference temperature:</strong>
                <ul>
                  {Object.entries(activeStudy.skipped_lines).map(([s, labels]) => (
                    <li key={s}>
                      <strong>{s}</strong>: {labels.join(', ')}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {activeStudy.notes.length > 0 && (
              <div className="notes-box">
                {activeStudy.notes.map((n, i) => (
                  <p key={i} className="muted">
                    • {n}
                  </p>
                ))}
              </div>
            )}

            <div className="segmented" role="tablist">
              {(
                [
                  ['figures', 'Figures'],
                  ['lines', `Line selection (${totalPickedCount})`],
                  ['r_rel', 'R_rel'],
                  ['r_direct', 'R_direct'],
                  ['areas', 'Areas'],
                  ['scatter', 'Scatter'],
                ] as const
              ).map(([id, label]) => (
                <button
                  key={id}
                  type="button"
                  role="tab"
                  aria-selected={tab === id}
                  className={`seg-btn ${tab === id ? 'seg-btn-active' : ''}`}
                  onClick={() => setTab(id)}
                >
                  {label}
                </button>
              ))}
            </div>

            {tab === 'figures' && (
              <div className="page">
                <div className="plot-header-bar">
                  <h3 style={{ margin: 0 }}>Intensity ratios vs. temperature</h3>
                  <label className="checkbox-label">
                    <input
                      type="checkbox"
                      checked={logY}
                      onChange={(e) => setLogY(e.target.checked)}
                    />
                    Log scale
                  </label>
                </div>

                <RatioPlot study={activeStudy} logY={logY} />

                <div className="plot-header-bar">
                  <h3 style={{ margin: 0 }}>
                    Sample spectrum (baseline &amp; measured lines)
                    {inspectedCandidate && (
                      <span className="muted" style={{ fontWeight: 400, marginLeft: '0.6rem' }}>
                        — inspecting {inspectedCandidate.label} (
                        {inspectedCandidate.wavelength_nm.toFixed(2)} nm)
                      </span>
                    )}
                  </h3>
                  {inspectedCandidate && (
                    <button
                      type="button"
                      className="btn-secondary btn-xs"
                      onClick={() => {
                        setInspectedCandidate(null);
                        if (fullStudyRange) {
                          setStudyWlMin(fullStudyRange[0]);
                          setStudyWlMax(fullStudyRange[1]);
                        }
                      }}
                    >
                      Clear peak zoom
                    </button>
                  )}
                </div>

                <div className="controls-row">
                  <div className="field field-compact">
                    <label htmlFor="study-sample">Sample</label>
                    <select
                      id="study-sample"
                      className="select-input"
                      value={selectedSample}
                      onChange={(e) => setSelectedSample(e.target.value)}
                    >
                      {activeStudy.samples.map((s) => (
                        <option key={s} value={s}>
                          {s}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="field field-compact">
                    <label htmlFor="study-temp">Temperature</label>
                    <select
                      id="study-temp"
                      className="select-input"
                      value={selectedTempKey}
                      onChange={(e) => setSelectedTempKey(e.target.value)}
                    >
                      <option value="all">All temperatures (overlay)</option>
                      {(activeStudy.temperatures[selectedSample] ?? []).map((t) => (
                        <option key={t} value={String(t)}>
                          {t} °C
                        </option>
                      ))}
                    </select>
                  </div>

                  <label className="checkbox-label">
                    <input
                      type="checkbox"
                      checked={showStudyBaseline}
                      onChange={(e) => setShowStudyBaseline(e.target.checked)}
                    />
                    Show baseline
                  </label>

                  {showStudyBaseline && (
                    <div className="segmented">
                      <button
                        type="button"
                        className={`seg-btn ${studyBaselineMode === 'split' ? 'seg-btn-active' : ''}`}
                        onClick={() => setStudyBaselineMode('split')}
                      >
                        Raw + Corrected
                      </button>
                      <button
                        type="button"
                        className={`seg-btn ${studyBaselineMode === 'corrected' ? 'seg-btn-active' : ''}`}
                        onClick={() => setStudyBaselineMode('corrected')}
                      >
                        Corrected only
                      </button>
                    </div>
                  )}

                  {fullStudyRange && (
                    <>
                      <div className="field field-compact">
                        <label htmlFor="study-wl-min">λ min (nm)</label>
                        <input
                          id="study-wl-min"
                          type="number"
                          step={1}
                          value={studyWlMin ?? fullStudyRange[0]}
                          onChange={(e) => setStudyWlMin(Number(e.target.value))}
                        />
                      </div>
                      <div className="field field-compact">
                        <label htmlFor="study-wl-max">λ max (nm)</label>
                        <input
                          id="study-wl-max"
                          type="number"
                          step={1}
                          value={studyWlMax ?? fullStudyRange[1]}
                          onChange={(e) => setStudyWlMax(Number(e.target.value))}
                        />
                      </div>
                      <div className="field-action">
                        <button
                          type="button"
                          className="btn-secondary"
                          onClick={() => {
                            setInspectedCandidate(null);
                            setStudyWlMin(fullStudyRange[0]);
                            setStudyWlMax(fullStudyRange[1]);
                          }}
                        >
                          Reset range
                        </button>
                      </div>
                    </>
                  )}
                </div>

                <SpectrumPlot
                  spectrumFrame={rawFrame}
                  baselineFrame={baseFrame}
                  showBaseline={showStudyBaseline}
                  baselineMode={studyBaselineMode}
                  logScale={logY}
                  wlBounds={studyWlBounds}
                  markedLines={measuredLineMarkers}
                  uirevision={`${activeStudy.study_id}|${selectedSample}|${selectedTempKey}|${studyWlBounds?.[0]?.toFixed(1) ?? ''}-${studyWlBounds?.[1]?.toFixed(1) ?? ''}`}
                />
              </div>
            )}

            {tab === 'lines' && (
              <LineSelectionPanel
                study={activeStudy}
                onInspectLine={handleInspectCandidateLine}
              />
            )}

            {tab === 'r_rel' && <DataTable table={activeStudy.tables.r_rel} />}
            {tab === 'r_direct' && <DataTable table={activeStudy.tables.r_direct} />}
            {tab === 'areas' && <DataTable table={activeStudy.tables.areas} />}
            {tab === 'scatter' && (
              <DataTable
                table={activeStudy.tables.scatter}
                emptyMessage="Scatter was disabled or no multi-location / single-shot data was present."
              />
            )}
          </section>
        )}
      </div>
    </div>
  );
}
