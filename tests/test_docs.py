'''The bundled user guides: index, links, packaging and the /api/core/docs routes.'''

import re
import tomllib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from elementbench.api import SESSION_TOKEN_HEADER, create_app
from elementbench.core.docs import DOCS_DIR, TOPICS, list_docs, read_doc

REPO = Path(__file__).resolve().parents[1]
PROSE = {t: re.sub(r'```.*?```', '', read_doc(t), flags=re.S) for t in TOPICS}


@pytest.fixture
def client():
    app = create_app(session_token='docs-token', port=8765)
    with TestClient(app, base_url='http://127.0.0.1:8765',
                    headers={SESSION_TOKEN_HEADER: 'docs-token'}) as c:
        yield c


def test_index_lists_every_guide_file_exactly_once():
    on_disk = {p.relative_to(DOCS_DIR).with_suffix('').as_posix() for p in DOCS_DIR.rglob('*.md')}
    assert set(TOPICS) == on_disk
    assert len(TOPICS) == len(set(TOPICS))


@pytest.mark.parametrize('topic', TOPICS)
def test_guide_starts_with_title_then_plain_summary(topic):
    blocks = read_doc(topic).split('\n\n')
    assert re.fullmatch(r'# \S.*', blocks[0])
    assert re.match(r'[A-Z]', blocks[1]) and blocks[1].endswith('.')
    assert len(re.findall(r'^# ', PROSE[topic], flags=re.M)) == 1


@pytest.mark.parametrize('topic', TOPICS)
def test_links_between_guides_resolve(topic):
    for target in re.findall(r'\]\(([^)]+)\)', PROSE[topic]):
        if not target.startswith('https://'):
            assert ((DOCS_DIR / topic).parent / target).is_file(), target


@pytest.mark.parametrize('topic', TOPICS)
def test_python_examples_compile(topic):
    for code in re.findall(r'```python\n(.*?)```', read_doc(topic), flags=re.S):
        compile(code, topic, 'exec')


def test_unknown_topic_raises():
    with pytest.raises(KeyError):
        read_doc('libs/nope')


def test_guides_are_packaged():
    '''Without these the guides work from a clone but are missing from a wheel or the .exe.'''
    config = tomllib.loads((REPO / 'pyproject.toml').read_text(encoding='utf-8'))
    globs = config['tool']['setuptools']['package-data']['elementbench']
    packaged = {p for g in globs for p in DOCS_DIR.parent.glob(g)}
    assert {DOCS_DIR / f'{t}.md' for t in TOPICS} <= packaged
    spec = (REPO / 'packaging' / 'elementbench.spec').read_text(encoding='utf-8')
    assert "(str(DOCS_DIR), 'elementbench/docs')" in spec


def test_api_index_and_each_guide(client):
    docs = client.get('/api/core/docs').json()['docs']
    assert [d['id'] for d in docs] == list(TOPICS)
    assert [d['title'] for d in docs] == [d.title for d in list_docs()]
    for d in docs:
        body = client.get(f"/api/core/docs/{d['id']}").json()
        assert body == {**d, 'markdown': read_doc(d['id'])}


@pytest.mark.parametrize('topic', ['nope', 'libs', 'libs/nope', '..%2F..%2Fcli', '..%2f__init__.py',
                                   'libs%2F..%2F..%2Fcore%2Fpaths'])
def test_api_unknown_or_traversing_topic_is_404(client, topic):
    r = client.get(f'/api/core/docs/{topic}')
    assert r.status_code == 404


def test_api_docs_need_the_session_token(client):
    r = client.get('/api/core/docs', headers={SESSION_TOKEN_HEADER: 'wrong'})
    assert r.status_code == 401


def test_icpms_placeholder_package_and_reserved_route(client):
    import elementbench.icpms as icpms

    assert icpms.INSTRUMENT == 'icpms'
    assert icpms.IMPLEMENTED is False

    r = client.get('/api/icpms/status')
    assert r.status_code == 200
    body = r.json()
    assert body['instrument'] == 'icpms'
    assert body['implemented'] is False
    assert body['doc_topic'] in TOPICS

    assert client.get('/api/icpms/status', headers={SESSION_TOKEN_HEADER: 'wrong'}).status_code == 401
