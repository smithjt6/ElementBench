'''LIBS tool bindings for `core.tools.ToolRegistry` (Chunk 2.5).

Registers compact, JSON-safe tools shared by the future MCP server (Tiers 0-2) and local
tooling. Raw 12,288-point spectrum/baseline arrays stay on the FastAPI binary UI endpoints;
LLM tools work with session handles (`dataset_id`, `study_id`), summaries, peaks, and tables.

Tiers:
  * 0 (LOOK)    libs.load_dataset, libs.list_datasets, libs.unload_dataset, libs.file_summary,
                libs.list_baselines, libs.fill_draft_manifest, libs.list_studies,
                libs.get_study, libs.unload_study
  * 1 (ANALYSE) libs.detect_peaks, libs.run_study
  * 2 (REPORT)  libs.save_study

Nothing here imports FastAPI, MCP, Streamlit, or matplotlib.
'''

from __future__ import annotations

import threading
import warnings
from pathlib import Path
from typing import Annotated, Any

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..core.paths import resolve_inside
from ..core.manifest import draft_manifest, labelled_rows, missing_labels
from ..core.session import SessionStore
from ..core.session import store as default_store
from ..core.tables import Cell, TableResponse, cell_value, dataframe_to_table
from ..core.tools import ToolRegistry, ToolTier
from . import (
    LIBSFile,
    LIBSRecipe,
    LoadLIBSData,
    StudyResult,
    baseline_methods_info,
    describe_file,
    detect_peaks,
    guess_labels,
    per_shot_spectrum,
    run_study,
    saturated_pixels,
)
from .plan import MANIFEST_SUFFIXES, read_manifest


# --------------------------------------------------------------------------- #
# Pydantic I/O models
# --------------------------------------------------------------------------- #
class EmptyInput(BaseModel):
    model_config = ConfigDict(extra='forbid')


class SessionEntryOut(BaseModel):
    id: str
    kind: str
    label: str | None
    source: str | None
    nbytes: int
    created: float


# Reused input fields: the model sees only the schema, so each ID says which tool supplies it.
DatasetId = Annotated[str, Field(
    min_length=1, description='dataset_id returned by libs_load_dataset (or libs_list_datasets)')]
FileKey = Annotated[str, Field(
    min_length=1, description="One entry of `files` from libs_load_dataset, e.g. 'Ce/Ce_300.tdms'")]
StudyId = Annotated[str, Field(
    min_length=1, description='study_id returned by libs_run_study (or libs_list_studies)')]


class LoadDatasetIn(BaseModel):
    model_config = ConfigDict(extra='forbid')

    path: str = Field(min_length=1, description=(
        'A .tdms file, a folder of them, or a .csv/.xlsx/.xlsm manifest, on the computer running '
        'ElementBench. Relative paths start from the configured data folder; absolute paths must '
        'be inside it.'))
    folder: str | None = Field(default=None, description='Manifests only: data folder for relative paths')
    recursive: bool = Field(default=False, description='Folders only: also search subfolders')
    label: str | None = None


class LoadDatasetOut(BaseModel):
    dataset_id: str
    label: str | None
    source: str | None
    files: list[str]
    overview: TableResponse
    warnings: list[str]
    has_manifest: bool


class ListDatasetsOut(BaseModel):
    datasets: list[SessionEntryOut]


class DatasetIdIn(BaseModel):
    model_config = ConfigDict(extra='forbid')

    dataset_id: DatasetId


class UnloadOut(BaseModel):
    id: str
    unloaded: bool


class FileSummaryIn(BaseModel):
    model_config = ConfigDict(extra='forbid')

    dataset_id: DatasetId
    file_key: FileKey


class FileSummaryOut(BaseModel):
    key: str | None
    path: str | None
    summary: str
    storage: str
    n_locations: int
    n_spectra: int
    n_pixels: int
    wavelength_range_nm: list[float]
    shots_per_location: dict[str, float]
    params: dict[str, Cell]
    varying_params: list[str]
    saturated_ranges_nm: list[list[float]]
    n_saturated_spectra: int
    max_peak_counts: float | None


class BaselineMethodsOut(BaseModel):
    methods: list[dict[str, Any]]


class ManifestRowIn(BaseModel):
    model_config = ConfigDict(extra='forbid')

    file: str
    element: str | None = None
    sample: str | None = None
    temperature: int | float | None = None
    use_columns: list[str] | None = None


class FillDraftManifestIn(BaseModel):
    model_config = ConfigDict(extra='forbid')

    dataset_id: DatasetId
    pattern: str = Field(min_length=1, description="e.g. '{element}/{sample}/*{temperature}*'")
    temperatures: list[float] | None = None


class FillDraftManifestOut(BaseModel):
    rows: list[ManifestRowIn]
    missing: dict[str, list[str]]
    warnings: list[str] = Field(
        default_factory=list,
        description='Hints when files did not match the pattern (e.g. glued temperature digits).',
    )


class DetectPeaksIn(BaseModel):
    model_config = ConfigDict(extra='forbid')

    dataset_id: DatasetId
    file_key: FileKey
    min_prominence: float = Field(default=1.0, gt=0, description='Threshold as multiple of spectrum median')
    limit: int | None = Field(default=50, ge=1, description='Return at most N strongest peaks')


class PeakOut(BaseModel):
    wavelength_nm: float = Field(description=(
        'Peak position (nm). If `excluded`, the middle of the clipped flat top: approximate.'))
    intensity: float
    prominence: float
    pixel: int = Field(description=(
        'Measured apex pixel index in the spectrum (may differ from the midpoint wavelength_nm '
        'when `excluded` is True).'))
    excluded: bool = Field(description='True if the peak is saturated (clipped by the detector)')


class DetectPeaksOut(BaseModel):
    file_key: str
    n_peaks_total: int
    peaks: list[PeakOut]


class RunStudyIn(BaseModel):
    model_config = ConfigDict(extra='forbid')

    dataset_id: DatasetId
    recipe: LIBSRecipe = Field(default_factory=LIBSRecipe)
    manifest_rows: list[ManifestRowIn] | None = None
    pattern: str | None = None
    temperatures: list[float] | None = Field(default=None, description=(
        'Only with pattern: the temperatures in the file names, e.g. [300, 350, 400]. '
        'Not allowed with a manifest or manifest_rows, which already give them.'))
    elements: list[str] | None = None
    label: str | None = None
    include_tables: bool = Field(
        default=False,
        description=(
            'If True, include full plan, overview, areas, r_direct, scatter, and candidate '
            'line_tables (large). Default False returns a compact summary plus r_rel.'
        ),
    )

    @model_validator(mode='after')
    def _one_label_source(self) -> 'RunStudyIn':
        if self.manifest_rows is not None and self.pattern is not None:
            raise ValueError('give manifest_rows or pattern, not both')
        if self.manifest_rows is not None and self.temperatures:
            raise ValueError('temperatures only works with pattern, not manifest_rows')
        return self


class StudyTablesOut(BaseModel):
    r_rel: TableResponse
    plan: TableResponse | None = None
    overview: TableResponse | None = None
    areas: TableResponse | None = None
    r_direct: TableResponse | None = None
    scatter: TableResponse | None = None


class StudyOut(BaseModel):
    study_id: str
    summary: str
    settings: dict[str, Any]
    notes: list[str]
    samples: list[str]
    temperatures: dict[str, list[float]]
    lines: dict[str, dict[str, float]]
    skipped_lines: dict[str, list[str]]
    tables_included: bool = False
    line_tables: dict[str, TableResponse] = Field(default_factory=dict)
    tables: StudyTablesOut


class ListStudiesOut(BaseModel):
    studies: list[SessionEntryOut]


class StudyIdIn(BaseModel):
    model_config = ConfigDict(extra='forbid')

    study_id: StudyId


class GetStudyIn(BaseModel):
    model_config = ConfigDict(extra='forbid')

    study_id: StudyId
    include_tables: bool = Field(
        default=False,
        description=(
            'If True, include full plan, overview, areas, r_direct, scatter, and candidate '
            'line_tables (large). Default False returns a compact summary plus r_rel.'
        ),
    )


class SaveStudyIn(BaseModel):
    model_config = ConfigDict(extra='forbid')

    study_id: StudyId
    out_dir: str = Field(min_length=1, description='Output folder (must not be inside raw data folder)')
    overwrite: bool = Field(
        default=False,
        description='Set True to allow overwriting files inside an existing non-empty folder.',
    )


class SaveStudyOut(BaseModel):
    study_id: str
    out_dir: str
    files: list[str]


# warnings.catch_warnings mutates process-global warning filters; serialize concurrent loads.
_LOAD_LOCK = threading.Lock()


# --------------------------------------------------------------------------- #
# Small lookup helpers (shared by the handlers below)
# --------------------------------------------------------------------------- #
def _format_available(items: list[str], *, empty_hint: str, max_show: int = 12) -> str:
    if not items:
        return empty_hint
    shown = items[:max_show]
    extra = f' (+{len(items) - max_show} more)' if len(items) > max_show else ''
    return f'{shown}{extra}'


def _get_libs_dataset(store: SessionStore, dataset_id: str) -> LoadLIBSData:
    available = [e['id'] for e in store.list_datasets() if e['kind'] == 'libs']
    try:
        data = store.get_dataset(dataset_id)
    except KeyError:
        hint = _format_available(available, empty_hint='none — call libs_load_dataset first')
        raise KeyError(f'Unknown dataset_id {dataset_id!r}. Loaded LIBS datasets: {hint}') from None
    if not isinstance(data, LoadLIBSData):
        hint = _format_available(available, empty_hint='none — call libs_load_dataset first')
        raise KeyError(f'Dataset {dataset_id!r} is not a LIBS dataset. Loaded LIBS datasets: {hint}')
    return data


def _get_libs_file(store: SessionStore, dataset_id: str, file_key: str) -> LIBSFile:
    data = _get_libs_dataset(store, dataset_id)
    try:
        return data[file_key]
    except KeyError:
        hint = _format_available(list(data), empty_hint='none')
        raise KeyError(
            f'Unknown file_key {file_key!r} in dataset {dataset_id!r}. Available files ({len(data)}): {hint}'
        ) from None


def _get_libs_study(store: SessionStore, study_id: str) -> StudyResult:
    available = [e['id'] for e in store.list_studies() if e['kind'] == 'libs']
    try:
        result = store.get_study(study_id)
    except KeyError:
        hint = _format_available(available, empty_hint='none — call libs_run_study first')
        raise KeyError(f'Unknown study_id {study_id!r}. Available LIBS studies: {hint}') from None
    if not isinstance(result, StudyResult):
        hint = _format_available(available, empty_hint='none — call libs_run_study first')
        raise KeyError(f'Study {study_id!r} is not a LIBS study. Available LIBS studies: {hint}')
    return result


def _check_listed_files(files, folder: Path, data_root: Path) -> None:
    '''Raise PermissionError if any listed file (relative to `folder`, or absolute) is outside `data_root`.'''
    for name in files:
        resolve_inside(folder / str(name).strip(), data_root, 'data')


def _check_folder_files(folder: Path, data_root: Path, recursive: bool = True) -> None:
    '''Raise PermissionError if a .tdms file under `folder` is a link to somewhere outside `data_root`.'''
    found = folder.rglob('*') if recursive else folder.glob('*')
    _check_listed_files((f for f in found if f.suffix.lower() == '.tdms'), folder, data_root)


def _study_to_out(study_id: str, result: StudyResult, *, include_tables: bool = False) -> StudyOut:
    tables = StudyTablesOut(
        r_rel=dataframe_to_table(result.r_rel),
        plan=dataframe_to_table(result.plan) if include_tables else None,
        overview=dataframe_to_table(result.overview) if include_tables else None,
        areas=dataframe_to_table(result.areas) if include_tables else None,
        r_direct=dataframe_to_table(result.r_direct) if include_tables else None,
        scatter=dataframe_to_table(result.scatter) if include_tables else None,
    )
    return StudyOut(
        study_id=study_id,
        summary=result.summary(),
        settings=result.settings,
        notes=result.notes,
        samples=result.samples,
        temperatures={sample: sorted(spectra) for sample, spectra in result.spectra.items()},
        lines=result.lines,
        skipped_lines=result.skipped_lines,
        tables_included=include_tables,
        line_tables=(
            {el: dataframe_to_table(tbl) for el, tbl in result.line_tables.items()}
            if include_tables else {}
        ),
        tables=tables,
    )


# --------------------------------------------------------------------------- #
# Registration
# --------------------------------------------------------------------------- #
def register_libs_tools(
    registry: ToolRegistry,
    *,
    store: SessionStore | None = None,
    db_path: str | Path | None = None,
    data_root: str | Path | None = None,
    output_root: str | Path | None = None,
) -> None:
    '''
    Bind all LIBS tools onto `registry`, using `store` and `db_path` (or defaults).

    With `data_root`, files are only read from inside that folder; with `output_root`, studies
    are only saved inside that one. Relative paths are then taken from those folders. None means
    no limit (the desktop app, where the user picks the paths). The MCP server always sets both.
    '''
    read_root = None if data_root is None else Path(data_root).expanduser().resolve()
    write_root = None if output_root is None else Path(output_root).expanduser().resolve()
    active_store = default_store if store is None else store
    nist_path = Path(db_path) if db_path is not None else None

    # ---- Worked example 1: stateless Tier 0 tool -------------------------- #
    @registry.register(
        'libs.list_baselines',
        tier=ToolTier.LOOK,
        namespace='libs',
        description='List registered continuum-removal methods, defaults, and parameter ranges.',
        input_model=EmptyInput,
        output_model=BaselineMethodsOut,
    )
    def libs_list_baselines(_inp: EmptyInput) -> BaselineMethodsOut:
        return BaselineMethodsOut(methods=baseline_methods_info())

    # ---- Worked example 2: stateful SessionStore Tier 0 tool -------------- #
    @registry.register(
        'libs.list_datasets',
        tier=ToolTier.LOOK,
        namespace='libs',
        description='List LIBS datasets currently loaded in the session store (oldest first).',
        input_model=EmptyInput,
        output_model=ListDatasetsOut,
    )
    def libs_list_datasets(_inp: EmptyInput) -> ListDatasetsOut:
        entries = [
            SessionEntryOut(**entry)
            for entry in active_store.list_datasets()
            if entry['kind'] == 'libs'
        ]
        return ListDatasetsOut(datasets=entries)

    # ---- Dataset, inspection, analysis, and export tools ------------------ #
    @registry.register(
        'libs.load_dataset',
        tier=ToolTier.LOOK,
        namespace='libs',
        description='Load a .tdms file, folder, or manifest into the session store; returns dataset_id.',
        input_model=LoadDatasetIn,
        output_model=LoadDatasetOut,
    )
    def libs_load_dataset(inp: LoadDatasetIn) -> LoadDatasetOut:
        '''Load a LIBS dataset from a .tdms file, folder, or manifest into the session store.'''
        path, folder = Path(inp.path), inp.folder
        is_manifest = path.suffix.lower() in MANIFEST_SUFFIXES
        if read_root is not None:
            path = resolve_inside(path, read_root, 'data')
            if is_manifest:
                folder = path.parent if folder is None else resolve_inside(folder, read_root, 'data')
                _check_listed_files(read_manifest(path, folder)['file'], folder, read_root)
            elif path.is_dir():
                _check_folder_files(path, read_root, inp.recursive)

        with _LOAD_LOCK, warnings.catch_warnings(record=True) as caught_warnings:
            warnings.simplefilter('always')
            if is_manifest:
                data = LoadLIBSData(folder, manifest=path)
            else:
                data = LoadLIBSData(path, recursive=inp.recursive)

        if not data:
            if (
                not is_manifest
                and path.is_dir()
                and not inp.recursive
                and any(f.is_file() and f.suffix.lower() == '.tdms' for f in path.rglob('*'))
            ):
                raise ValueError(
                    f'No .tdms files found directly in {inp.path!r}, but subfolders contain .tdms '
                    'files — retry with recursive=True'
                )
            raise ValueError(f'No .tdms files found in {inp.path!r}')

        dataset_id = active_store.put_dataset(data, kind='libs', label=inp.label, source=inp.path)

        return LoadDatasetOut(
            dataset_id=dataset_id,
            label=inp.label,
            source=inp.path,
            files=list(data),
            overview=dataframe_to_table(data.overview()),
            warnings=[str(w.message) for w in caught_warnings],
            has_manifest=data.manifest is not None,
        )

    @registry.register(
        'libs.unload_dataset',
        tier=ToolTier.LOOK,
        namespace='libs',
        description='Free a loaded LIBS dataset from the session store (idempotent).',
        input_model=DatasetIdIn,
        output_model=UnloadOut,
    )
    def libs_unload_dataset(inp: DatasetIdIn) -> UnloadOut:
        '''Unload a loaded LIBS dataset from the session store (idempotent).'''
        dataset_id = inp.dataset_id
        store = active_store
        is_libs = any(
                entry['id'] == dataset_id and entry['kind'] == 'libs'
                for entry in store.list_datasets()
            )
        unloaded = store.unload_dataset(dataset_id) if is_libs else False
        return UnloadOut(id=dataset_id, unloaded=unloaded)

    @registry.register(
        'libs.file_summary',
        tier=ToolTier.LOOK,
        namespace='libs',
        description='Inspect one loaded file: layout, acquisition settings, and saturated wavelength ranges.',
        input_model=FileSummaryIn,
        output_model=FileSummaryOut,
    )
    def libs_file_summary(inp: FileSummaryIn) -> FileSummaryOut:
        '''Return a summary of one loaded LIBS file (layout, acquisition settings, saturated ranges).'''
        dataset_id, file_key = inp.dataset_id, inp.file_key
        f = _get_libs_file(active_store, dataset_id, file_key)
        summary = describe_file(f, key=file_key)
        return FileSummaryOut(**summary)
    
    @registry.register(
        'libs.fill_draft_manifest',
        tier=ToolTier.LOOK,
        namespace='libs',
        description='Suggest element, sample, and temperature labels from loaded file names using a pattern.',
        input_model=FillDraftManifestIn,
        output_model=FillDraftManifestOut,
    )
    def libs_fill_draft_manifest(inp: FillDraftManifestIn) -> FillDraftManifestOut:
        '''Suggest element, sample, and temperature labels from loaded file names using a pattern.'''
        data = _get_libs_dataset(active_store, inp.dataset_id)
        guess = guess_labels(data, inp.pattern, inp.temperatures)
        draft = draft_manifest(data, prefill=guess)
        rows = [
            ManifestRowIn.model_validate({str(name): cell_value(value) for name, value in row.items()})
            for row in draft.to_dict('records')
        ]
        missing = missing_labels(draft)
        unmatched = [
            r.file for r in rows
            if r.element is None and r.sample is None and r.temperature is None
        ]
        fill_warnings: list[str] = []
        if unmatched:
            preview = ', '.join(unmatched[:5]) + (f' (+{len(unmatched) - 5} more)' if len(unmatched) > 5 else '')
            hint = (
                " If temperatures are glued to other digits (e.g. 'Ce1400.tdms'), pass "
                'temperatures=[...] explicitly.'
                if inp.temperatures is None else ''
            )
            fill_warnings.append(
                f'{len(unmatched)} file(s) did not match pattern {inp.pattern!r} ({preview}).{hint}'
            )
        return FillDraftManifestOut(rows=rows, missing=missing, warnings=fill_warnings)

    @registry.register(
        'libs.detect_peaks',
        tier=ToolTier.ANALYSE,
        namespace='libs',
        description='Detect emission peaks in a loaded file per-shot mean spectrum (marking saturated pixels).',
        input_model=DetectPeaksIn,
        output_model=DetectPeaksOut,
    )
    def libs_detect_peaks(inp: DetectPeaksIn) -> DetectPeaksOut:
        '''Detect emission peaks in a loaded file per-shot mean spectrum (marking saturated pixels).'''
        f = _get_libs_file(active_store, inp.dataset_id, inp.file_key)
        y = per_shot_spectrum(f)
        sat = saturated_pixels(f).to_numpy().any(axis=1)
        df = detect_peaks(f.wavelengths, y, min_prominence=inp.min_prominence, saturated=sat)
        n_peaks_total = len(df)
        if inp.limit is not None:
            df = df.sort_values('prominence', ascending=False).head(inp.limit).sort_values('wavelength_nm')
        peaks = [PeakOut.model_validate(row) for row in df.to_dict('records')]
        return DetectPeaksOut(file_key=inp.file_key, n_peaks_total=n_peaks_total, peaks=peaks)

    @registry.register(
        'libs.run_study',
        tier=ToolTier.ANALYSE,
        namespace='libs',
        description='Run a LIBS temperature study with a LIBSRecipe, store StudyResult, and return tables.',
        input_model=RunStudyIn,
        output_model=StudyOut,
    )
    def libs_run_study(inp: RunStudyIn) -> StudyOut:
        '''Run a LIBS temperature study with a LIBSRecipe, store StudyResult, and return tables.'''
        data = _get_libs_dataset(active_store, inp.dataset_id)

        manifest: pd.DataFrame | None = None
        manifest_name: str | None = None
        if inp.manifest_rows is not None:
            manifest = pd.DataFrame(
                [row.model_dump() for row in inp.manifest_rows],
                columns=list(ManifestRowIn.model_fields),
            )
        elif inp.pattern is None:
            if data.labels is None:
                raise ValueError('No labels: give manifest_rows or a pattern, or load a manifest')
            manifest = data.labels.reset_index()
            if isinstance(data.manifest, (str, Path)):
                manifest_name = Path(data.manifest).name

        if manifest is not None:
            gaps = missing_labels(manifest)
            if gaps:
                raise ValueError(f'Labels missing (column: files): {gaps}')
            manifest = labelled_rows(manifest)

        if read_root is not None:                       # a study reads its files again from disk
            if manifest is not None:
                _check_listed_files(manifest['file'], data.root, read_root)
            else:
                _check_folder_files(data.root, read_root)

        result = run_study(
            data.root,
            elements=inp.elements,
            pattern=inp.pattern,
            manifest=manifest,
            temperatures=inp.temperatures,
            recipe=inp.recipe,
            db_path=nist_path,
            manifest_name=manifest_name,
        )
        study_id = active_store.put_study(result, kind='libs', label=inp.label, source=data.root)
        return _study_to_out(study_id, result, include_tables=inp.include_tables)

    @registry.register(
        'libs.list_studies',
        tier=ToolTier.LOOK,
        namespace='libs',
        description='List finished LIBS studies stored in the session store (oldest first).',
        input_model=EmptyInput,
        output_model=ListStudiesOut,
    )
    def libs_list_studies(_inp: EmptyInput) -> ListStudiesOut:
        entries = [
            SessionEntryOut(**entry)
            for entry in active_store.list_studies()
            if entry['kind'] == 'libs'
        ]
        return ListStudiesOut(studies=entries)

    @registry.register(
        'libs.get_study',
        tier=ToolTier.LOOK,
        namespace='libs',
        description=(
            'Return summary, settings, notes, selected lines, and r_rel for a finished study '
            '(pass include_tables=True for full areas, scatter, and candidate line tables).'
        ),
        input_model=GetStudyIn,
        output_model=StudyOut,
    )
    def libs_get_study(inp: GetStudyIn) -> StudyOut:
        result = _get_libs_study(active_store, inp.study_id)
        return _study_to_out(inp.study_id, result, include_tables=inp.include_tables)

    @registry.register(
        'libs.unload_study',
        tier=ToolTier.LOOK,
        namespace='libs',
        description='Free a finished LIBS study from the session store (idempotent).',
        input_model=StudyIdIn,
        output_model=UnloadOut,
    )
    def libs_unload_study(inp: StudyIdIn) -> UnloadOut:
        study_id = inp.study_id
        is_libs = any(
            entry['id'] == study_id and entry['kind'] == 'libs'
            for entry in active_store.list_studies()
        )
        unloaded = active_store.unload_study(study_id) if is_libs else False
        return UnloadOut(id=study_id, unloaded=unloaded)

    @registry.register(
        'libs.save_study',
        tier=ToolTier.REPORT,
        namespace='libs',
        description='Write a finished study (CSV tables, settings.json, summary.txt) into an output folder.',
        input_model=SaveStudyIn,
        output_model=SaveStudyOut,
    )
    def libs_save_study(inp: SaveStudyIn) -> SaveStudyOut:
        result = _get_libs_study(active_store, inp.study_id)
        out_dir = Path(inp.out_dir) if write_root is None else resolve_inside(inp.out_dir, write_root, 'output')
        if not inp.overwrite and out_dir.exists() and any(out_dir.iterdir()):
            raise FileExistsError(
                f'Output folder {out_dir} is not empty. Pick a new folder or pass overwrite=True '
                'to replace existing files.'
            )
        written = result.save(out_dir)
        return SaveStudyOut(
            study_id=inp.study_id,
            out_dir=str(written[0].parent),
            files=[path.name for path in written],
        )
