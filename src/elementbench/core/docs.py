'''
The user guides shipped with the package: short Markdown files in `elementbench/docs/`.

    list_docs()                              # [DocInfo(id='libs/loading_and_manifests', ...), ...]
    read_doc('libs/loading_and_manifests')   # the Markdown text

One copy of each guide serves the UI's Help drawer (`GET /api/core/docs`) and, later, the MCP
server. A guide's title is its first line (`# Title`) and its summary is the paragraph below it,
so the index never drifts from the text.

To add a guide, write the file and add its id to `TOPICS`, in reading order.
'''

from dataclasses import dataclass
from pathlib import Path
import sys


def _resolve_docs_dir() -> Path:
    meipass = getattr(sys, '_MEIPASS', None)
    if meipass is not None:
        frozen = Path(meipass) / 'elementbench' / 'docs'
        if frozen.is_dir():
            return frozen
    return Path(__file__).resolve().parent.parent / 'docs'


DOCS_DIR = _resolve_docs_dir()

# '<section>/<file name without .md>', in reading order. `read_doc` serves only these ids, so a
# topic taken from a URL can never reach any other file.
TOPICS = (
    'libs/loading_and_manifests',
    'libs/spectra_and_saturation',
    'libs/baselines_and_metrics',
    'libs/nist_handbook_and_asd',
    'libs/study_recipes_and_provenance',
    'libs/math_compendium',
    'icpms/overview_roadmap',
)


@dataclass(frozen=True)
class DocInfo:
    '''One entry of the guide index.'''
    id: str           # e.g. 'libs/loading_and_manifests'
    section: str      # the part before the '/', e.g. 'libs'
    title: str
    summary: str


def read_doc(topic: str) -> str:
    '''
    The Markdown text of one guide.

    Raises:
        KeyError: `topic` is not one of `TOPICS`.
    '''
    if topic not in TOPICS:
        raise KeyError(topic)
    return (DOCS_DIR / f'{topic}.md').read_text(encoding='utf-8')


def doc_info(topic: str) -> DocInfo:
    '''Title and summary of one guide, read from its text. Raises KeyError like `read_doc`.'''
    heading, summary, *_ = read_doc(topic).split('\n\n', 2)
    return DocInfo(id=topic, section=topic.split('/')[0],
                   title=heading.removeprefix('# ').strip(), summary=' '.join(summary.split()))


def list_docs() -> list[DocInfo]:
    '''Every guide, in reading order.'''
    return [doc_info(topic) for topic in TOPICS]
