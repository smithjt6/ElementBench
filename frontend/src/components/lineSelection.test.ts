import { describe, expect, it } from 'vitest';
import type { TableResponse } from '../api/http';
import { classifyLineStatus, countByCategory, parseLineTable } from './lineSelection';

describe('lineSelection parser & classifier', () => {
  it('classifies every select_lines() status reason into clear UI categories', () => {
    expect(classifyLineStatus('picked')).toBe('picked');
    expect(classifyLineStatus('interference: Gd II 418.43')).toBe('interference');
    expect(classifyLineStatus('near saturated region')).toBe('saturated');
    expect(classifyLineStatus('no peak in spectrum')).toBe('detection');
    expect(classifyLineStatus('blended (neighbour line too close)')).toBe('detection');
    expect(classifyLineStatus('blended (neighbour line too close) / no peak in spectrum')).toBe(
      'detection',
    );
    expect(classifyLineStatus('too close to a picked line')).toBe('spacing');
    expect(classifyLineStatus('not needed')).toBe('backup');
  });

  it('parses a StudyResponse line_table and tallies category counts', () => {
    const tbl: TableResponse = {
      index_names: [null],
      index: [[0], [1], [2], [3]],
      columns: ['species', 'intensity', 'wavelength_nm', 'status', 'n_detected', 'detected_in', 'label'],
      data: [
        ['Ce II', 1000, 418.66, 'picked', 2, 'Ce 1 wt%; Ce 2 wt%', 'Ce II 418.66'],
        ['Ce II', 800, 413.76, 'interference: Gd II 413.71', 0, '', 'Ce II 413.76'],
        ['Ce II', 600, 394.28, 'near saturated region', 0, '', 'Ce II 394.28'],
        ['Ce II', 500, 401.24, 'not needed', 2, 'Ce 1 wt%; Ce 2 wt%', 'Ce II 401.24'],
      ],
    };

    const rows = parseLineTable(tbl);
    expect(rows).toHaveLength(4);
    expect(rows[0].category).toBe('picked');
    expect(rows[0].detected_in).toEqual(['Ce 1 wt%', 'Ce 2 wt%']);
    expect(rows[3].detected_in).toEqual(['Ce 1 wt%', 'Ce 2 wt%']);

    const counts = countByCategory(rows);
    expect(counts.picked).toBe(1);
    expect(counts.interference).toBe(1);
    expect(counts.saturated).toBe(1);
    expect(counts.backup).toBe(1);
    expect(counts.detection).toBe(0);
  });
});
