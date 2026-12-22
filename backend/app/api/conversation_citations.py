"""按保存的编号恢复本地和网页引用。"""

from typing import Literal

from app.repositories.conversations import Source, Turn, WebSource, source_key
from app.repositories.query_sources import Hit
from app.security.conversation_access import Pair


class CitationLocation(Source):
    n: int


class Citation(CitationLocation):
    available: bool = True


class WebCitation(WebSource):
    n: int
    kind: Literal["web"] = "web"
    locator: None = None
    available: bool = True


def store_citations(answer) -> tuple[list[str], list[dict]]:
    """本地引用保存定位键，网页引用只保存显示所需的元数据。"""
    keys, web_sources = [], []
    for item in answer.citations if answer else ():
        if isinstance(item, Hit):
            source = WebSource(url=item.url, title=item.title, published_at=item.published_at)
            keys.append(source.url)
            web_sources.append(source.model_dump())
        else:
            keys.append(source_key(item))
    return keys, web_sources


def turn_citations(turn: Turn, removed: frozenset[Pair]) -> list[Citation | WebCitation]:
    """本地删除标记随读取更新，网页沿用检索时提供的地址。"""
    local = {source_key(item): item for item in turn.sources}
    web = {item.url: item for item in turn.web_sources}
    result: list[Citation | WebCitation] = []
    for number, key in enumerate(turn.cited, 1):
        if source := local.get(key):
            available = (source.knowledge_base_id, source.document_id) not in removed
            result.append(Citation(n=number, available=available, **source.model_dump()))
        elif page := web.get(key):
            result.append(WebCitation(n=number, **page.model_dump()))
    return result
