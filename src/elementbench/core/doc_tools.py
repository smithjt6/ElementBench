'''Core documentation tools for `core.tools.ToolRegistry` (Chunk 6.1).

Registers read-only (Tier 0) tools for discovering and reading ElementBench's bundled
Markdown guides, so MCP clients that only use tools (not MCP Resources) still get full
access to the spectroscopy and workflow documentation.

Nothing here imports FastAPI, MCP, Streamlit, or matplotlib.
'''

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from .docs import TOPICS, doc_info, list_docs, read_doc
from .tools import ToolRegistry, ToolTier


class EmptyInput(BaseModel):
    model_config = ConfigDict(extra='forbid')


class GuideInfoOut(BaseModel):
    id: str
    section: str
    title: str
    summary: str


class ListGuidesOut(BaseModel):
    guides: list[GuideInfoOut]


class GetGuideIn(BaseModel):
    model_config = ConfigDict(extra='forbid')

    topic: str = Field(
        min_length=1,
        description="Guide topic id, e.g. 'libs/loading_and_manifests' (call core.list_guides first).",
    )


class GetGuideOut(BaseModel):
    id: str
    section: str
    title: str
    content: str


def register_doc_tools(registry: ToolRegistry) -> None:
    '''Bind read-only (Tier 0) bundled guide tools onto `registry`.'''

    @registry.register(
        'core.list_guides',
        tier=ToolTier.LOOK,
        namespace='core',
        description='List all bundled ElementBench user and spectroscopy guides.',
        input_model=EmptyInput,
        output_model=ListGuidesOut,
    )
    def core_list_guides(_inp: EmptyInput) -> ListGuidesOut:
        return ListGuidesOut(
            guides=[
                GuideInfoOut(id=d.id, section=d.section, title=d.title, summary=d.summary)
                for d in list_docs()
            ]
        )

    @registry.register(
        'core.get_guide',
        tier=ToolTier.LOOK,
        namespace='core',
        description='Read one bundled ElementBench Markdown guide by topic id.',
        input_model=GetGuideIn,
        output_model=GetGuideOut,
    )
    def core_get_guide(inp: GetGuideIn) -> GetGuideOut:
        try:
            info = doc_info(inp.topic)
            content = read_doc(inp.topic)
        except KeyError as exc:
            raise ValueError(
                f"Unknown guide topic {inp.topic!r}. Available: {', '.join(TOPICS)}"
            ) from exc
        return GetGuideOut(
            id=info.id,
            section=info.section,
            title=info.title,
            content=content,
        )
