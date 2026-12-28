/**
 * Pure parser and classifier for `StudyResponse.line_tables[element]` (TableResponse).
 *
 * `elementbench.libs.lines.select_lines()` returns one row per NIST candidate line with a
 * `status` string explaining whether it was `'picked'` or which screening check rejected it.
 */

import type { TableResponse } from '../api/http';

export type LineStatusCategory =
  | 'picked'
  | 'interference'
  | 'saturated'
  | 'detection'
  | 'spacing'
  | 'backup'
  | 'other';

export interface CandidateLineRow {
  label: string;
  species: string;
  wavelength_nm: number;
  intensity: number | null;
  status: string;
  category: LineStatusCategory;
  n_detected: number;
  detected_in: string[];
}

export function classifyLineStatus(status: string): LineStatusCategory {
  const s = status.trim().toLowerCase();
  if (s === 'picked') return 'picked';
  if (s.startsWith('interference')) return 'interference';
  if (s.includes('saturated')) return 'saturated';
  if (s.includes('no peak') || s.includes('blended')) return 'detection';
  if (s.includes('too close')) return 'spacing';
  if (s === 'not needed') return 'backup';
  return 'other';
}

export function statusBadgeLabel(category: LineStatusCategory): string {
  switch (category) {
    case 'picked':
      return 'Picked';
    case 'interference':
      return 'Interference';
    case 'saturated':
      return 'Saturated';
    case 'detection':
      return 'Peak / Blend';
    case 'spacing':
      return 'Too close';
    case 'backup':
      return 'Passed (backup)';
    default:
      return 'Other';
  }
}

export function parseLineTable(table: TableResponse): CandidateLineRow[] {
  const colIdx = (name: string) => table.columns.indexOf(name);
  const iLabel = colIdx('label');
  const iSpecies = colIdx('species');
  const iWl = colIdx('wavelength_nm');
  const iInt = colIdx('intensity');
  const iStatus = colIdx('status');
  const iNDet = colIdx('n_detected');
  const iDetIn = colIdx('detected_in');

  const rows: CandidateLineRow[] = [];

  for (let r = 0; r < table.data.length; r++) {
    const row = table.data[r];
    const wl = iWl >= 0 ? Number(row[iWl]) : NaN;
    if (!Number.isFinite(wl)) continue;

    const species = iSpecies >= 0 ? String(row[iSpecies] ?? '') : '';
    const label =
      iLabel >= 0 && row[iLabel] != null
        ? String(row[iLabel])
        : `${species} ${wl.toFixed(2)}`.trim();

    const rawInt = iInt >= 0 ? row[iInt] : null;
    const intensity =
      typeof rawInt === 'number' && Number.isFinite(rawInt) ? rawInt : null;

    const status = iStatus >= 0 ? String(row[iStatus] ?? '') : '';
    const n_detected = iNDet >= 0 ? Number(row[iNDet] ?? 0) : 0;

    let detected_in: string[] = [];
    if (iDetIn >= 0) {
      const rawDet = row[iDetIn];
      if (Array.isArray(rawDet)) {
        detected_in = rawDet.map(String).filter(Boolean);
      } else if (typeof rawDet === 'string' && rawDet.trim()) {
        detected_in = rawDet
          .split(';')
          .map((s) => s.trim())
          .filter(Boolean);
      }
    }

    rows.push({
      label,
      species,
      wavelength_nm: wl,
      intensity,
      status,
      category: classifyLineStatus(status),
      n_detected,
      detected_in,
    });
  }

  return rows;
}

export function countByCategory(
  rows: CandidateLineRow[],
): Record<LineStatusCategory, number> {
  const counts: Record<LineStatusCategory, number> = {
    picked: 0,
    interference: 0,
    saturated: 0,
    detection: 0,
    spacing: 0,
    backup: 0,
    other: 0,
  };
  for (const r of rows) {
    counts[r.category]++;
  }
  return counts;
}
