/**
 * Transparent line-selection inspector for Study results:
 *   - Explains the 3-stage screening pipeline (Saturation -> Interference -> Peak/Blend -> Ranking)
 *   - Shows clickable status-summary pills (Picked, Interference, Saturated, Peak/Blend, Backup)
 *   - Lists every candidate NIST line with color-coded badges, exact rejection reason, and
 *     an "Inspect peak" button that jumps straight to that wavelength on the Figures tab
 */

import { useMemo, useState } from 'react';
import type { StudyResponse } from '../api/libs';
import {
  countByCategory,
  parseLineTable,
  statusBadgeLabel,
  type CandidateLineRow,
  type LineStatusCategory,
} from './lineSelection';

type FilterMode = 'all' | 'picked' | 'rejected' | LineStatusCategory;

interface LineSelectionPanelProps {
  study: StudyResponse;
  onInspectLine: (element: string, line: { label: string; wavelength_nm: number }) => void;
}

const FILTER_OPTIONS: { id: FilterMode; label: string }[] = [
  { id: 'all', label: 'All candidates' },
  { id: 'picked', label: 'Picked' },
  { id: 'rejected', label: 'Rejected' },
  { id: 'interference', label: 'Interference' },
  { id: 'saturated', label: 'Saturated' },
  { id: 'detection', label: 'No peak / Blended' },
  { id: 'backup', label: 'Passed (backup)' },
];

function matchesFilter(row: CandidateLineRow, filter: FilterMode): boolean {
  if (filter === 'all') return true;
  if (filter === 'rejected') {
    return row.category !== 'picked' && row.category !== 'backup';
  }
  return row.category === filter;
}

export function LineSelectionPanel({ study, onInspectLine }: LineSelectionPanelProps) {
  const elements = Object.keys(study.line_tables);
  const [filter, setFilter] = useState<FilterMode>('all');

  const parsedByElement = useMemo(() => {
    const out: Record<string, CandidateLineRow[]> = {};
    for (const el of elements) {
      out[el] = parseLineTable(study.line_tables[el]);
    }
    return out;
  }, [study.line_tables, elements]);

  const refTemp = study.settings['ref'] ?? 300;
  const minProm = study.settings['min_prominence'] ?? 0.25;
  const nLines = study.settings['n_lines'] ?? 4;

  // When a study ran exclusively with manually marked lines from Inspect, `line_tables` may be empty.
  if (elements.length === 0) {
    return (
      <div className="page">
        <div className="notes-box">
          <p className="muted">
            This study measured the custom lines marked on Inspect (auto-selection was bypassed).
          </p>
        </div>
        {Object.entries(study.lines).map(([sample, lineMap]) => (
          <div key={sample} className="page">
            <h3>{sample}</h3>
            <div className="chip-row">
              {Object.entries(lineMap).map(([label, nm]) => (
                <button
                  key={label}
                  type="button"
                  className="pill pill-active"
                  onClick={() => onInspectLine(sample, { label, wavelength_nm: nm })}
                  title="Jump to this peak on the Figures tab"
                >
                  {label} ({nm.toFixed(2)} nm) →
                </button>
              ))}
            </div>
          </div>
        ))}
      </div>
    );
  }

  return (
    <div className="page">
      <div className="notes-box">
        <p className="muted">
          <strong>How lines are chosen</strong> (top NIST Handbook candidates screened at{' '}
          <code>{String(refTemp)} °C</code>, <code>min_prominence = {String(minProm)}</code>, target{' '}
          <code>{String(nLines)}</code> lines/element):
        </p>
        <p className="muted">
          1. <strong>Saturation</strong> (no saturated pixels nearby) → 2.{' '}
          <strong>Interference</strong> (no strong line from other elements within tolerance) → 3.{' '}
          <strong>Peak &amp; blend check</strong> (clear unblended peak in at least one sample) → 4.{' '}
          <strong>Ranked</strong> by number of samples detected, then NIST intensity.
        </p>
      </div>

      {/* Global filter bar */}
      <div className="chip-row">
        {FILTER_OPTIONS.map((opt) => (
          <button
            key={opt.id}
            type="button"
            className={`pill ${filter === opt.id ? 'pill-active' : ''}`}
            onClick={() => setFilter(opt.id)}
          >
            {opt.label}
          </button>
        ))}
      </div>

      {elements.map((el) => {
        const allRows = parsedByElement[el] ?? [];
        const counts = countByCategory(allRows);
        const visibleRows = allRows.filter((r) => matchesFilter(r, filter));

        return (
          <div key={el} className="page">
            <div className="section-header">
              <div>
                <h3 style={{ margin: 0 }}>{el}</h3>
                <div className="chip-row" style={{ marginTop: '0.35rem' }}>
                  <span className="status-tag status-tag-picked">{counts.picked} picked</span>
                  {counts.interference > 0 && (
                    <span className="status-tag status-tag-interference">
                      {counts.interference} interference
                    </span>
                  )}
                  {counts.saturated > 0 && (
                    <span className="status-tag status-tag-saturated">
                      {counts.saturated} saturated
                    </span>
                  )}
                  {counts.detection > 0 && (
                    <span className="status-tag status-tag-detection">
                      {counts.detection} no peak / blended
                    </span>
                  )}
                  {counts.spacing > 0 && (
                    <span className="status-tag status-tag-spacing">
                      {counts.spacing} too close
                    </span>
                  )}
                  {counts.backup > 0 && (
                    <span className="status-tag status-tag-backup">
                      {counts.backup} passed backup
                    </span>
                  )}
                </div>
              </div>
              <span className="muted">
                Showing {visibleRows.length} of {allRows.length} candidates
              </span>
            </div>

            {visibleRows.length === 0 ? (
              <p className="muted">No {el} candidates match the current filter.</p>
            ) : (
              <div className="table-wrap table-scroll">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Line</th>
                      <th>λ (nm)</th>
                      <th>NIST int.</th>
                      <th>Decision</th>
                      <th>Reason / details</th>
                      <th>Detected in</th>
                      <th></th>
                    </tr>
                  </thead>
                  <tbody>
                    {visibleRows.map((row, idx) => (
                      <tr
                        key={`${row.label}-${idx}`}
                        className={row.category === 'picked' ? 'line-row-picked' : undefined}
                      >
                        <td className="index-col">{row.label}</td>
                        <td>{row.wavelength_nm.toFixed(3)}</td>
                        <td>{row.intensity !== null ? row.intensity.toLocaleString() : '—'}</td>
                        <td>
                          <span className={`status-tag status-tag-${row.category}`}>
                            {statusBadgeLabel(row.category)}
                          </span>
                        </td>
                        <td className="line-reason-cell">
                          {row.category === 'picked'
                            ? 'Passed all checks (selected)'
                            : row.category === 'backup'
                              ? 'Passed all checks (ranked below top N)'
                              : row.status}
                        </td>
                        <td>
                          {row.detected_in.length > 0 ? (
                            row.detected_in.join(', ')
                          ) : (
                            <span className="muted">—</span>
                          )}
                        </td>
                        <td>
                          <button
                            type="button"
                            className="btn-secondary btn-xs"
                            onClick={() =>
                              onInspectLine(el, {
                                label: row.label,
                                wavelength_nm: row.wavelength_nm,
                              })
                            }
                            title={`Zoom spectrum to ${row.wavelength_nm.toFixed(2)} ± 5 nm`}
                          >
                            Inspect peak →
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
