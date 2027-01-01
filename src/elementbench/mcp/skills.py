'''Bundled Agent Skills served over MCP (`skill://<name>/SKILL.md` + MCP Prompts).

Skills live as standard `SKILL.md` files with YAML frontmatter (`name`, `description`) under
`src/elementbench/mcp/skills/<name>/SKILL.md`. Serving them right alongside the MCP server
means any MCP client automatically gets version-matched lab SOPs without copy-pasting
instructions into separate repos.
'''

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path


def _resolve_skills_dir() -> Path:
    meipass = getattr(sys, '_MEIPASS', None)
    if meipass is not None:
        frozen = Path(meipass) / 'elementbench' / 'mcp' / 'skills'
        if frozen.is_dir():
            return frozen
    return Path(__file__).resolve().parent / 'skills'


SKILLS_DIR = _resolve_skills_dir()

# Ordered catalog of shipped skill directory names (fail-closed whitelist).
SKILL_NAMES: tuple[str, ...] = (
    'libs-inspect-spectrum',
    'libs-run-study',
    'nist-line-lookup',
)


@dataclass(frozen=True)
class SkillInfo:
    '''Metadata and raw Markdown content of one bundled ElementBench Agent Skill.'''

    name: str
    description: str
    uri: str
    raw_markdown: str
    body: str


def _parse_frontmatter(raw: str, fallback_name: str) -> tuple[str, str, str]:
    '''Extract `(name, description, body)` from a `--- ... ---` YAML frontmatter block.'''
    lines = raw.splitlines()
    if not lines or lines[0].strip() != '---':
        return fallback_name, '', raw.strip()

    meta: dict[str, str] = {}
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == '---':
            end_idx = idx
            break
        key, sep, value = lines[idx].partition(':')
        if sep:
            meta[key.strip().lower()] = value.strip().strip('"').strip("'")

    if end_idx is None:
        return fallback_name, '', raw.strip()

    body = '\n'.join(lines[end_idx + 1 :]).strip()
    return meta.get('name', fallback_name), meta.get('description', ''), body


def read_skill(name: str) -> SkillInfo:
    '''Load one bundled skill by name. Raises `KeyError` if not in `SKILL_NAMES`.'''
    if name not in SKILL_NAMES:
        raise KeyError(name)
    path = SKILLS_DIR / name / 'SKILL.md'
    raw = path.read_text(encoding='utf-8')
    parsed_name, description, body = _parse_frontmatter(raw, fallback_name=name)
    return SkillInfo(
        name=parsed_name,
        description=description,
        uri=f'skill://{parsed_name}/SKILL.md',
        raw_markdown=raw,
        body=body,
    )


def list_skills() -> list[SkillInfo]:
    '''Return all bundled skills in catalog order.'''
    return [read_skill(name) for name in SKILL_NAMES]
