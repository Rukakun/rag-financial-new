"""同页同章节短合，长段递归切分，独立保留表与行。"""

import re
from dataclasses import replace

from langchain_text_splitters import RecursiveCharacterTextSplitter

from .state import Chunk
from .tables import parse_table

SPLITTER = RecursiveCharacterTextSplitter(
    separators=["\n\n", "\n", "。", "；", ". ", " ", ""],
    keep_separator="end",
    chunk_size=1000,
    chunk_overlap=100,
    strip_whitespace=False,
    add_start_index=True,
)


def normalize(block):
    if not block.table and re.search(r"\| (?:19|20)\d{2} \| [+-]?\d[\d,.]*%?$", block.text, re.M):
        return block
    table = block.table or parse_table(block.text)
    if table and table.rows:
        return replace(block, text=table.render(), table=table)
    return block


def table_chunks(doc, block, previous):
    table = block.table
    key = f"{doc}-t{block.paragraph}"
    before = previous.text if previous and not previous.table and previous.page == block.page else ""
    subject = ""
    if before:
        name = re.search(r"^([A-Z][a-zA-Z0-9-]+)(?:\.|®|™|\s+\(|\s+(?:is|was|has|received|had)\b)", before)
        subject = name[1] if name and name[1].lower() not in {"the", "this", "it", "we", "our", "there"} else ""
    context = "\n".join(filter(None, [table.caption, before[:120], before[120:][-240:], " | ".join(table.header)]))[
        :1400
    ]
    common = dict(
        page=block.page,
        section=block.section,
        table_id=key,
        subject=subject,
        row_count=len(table.rows),
        quality=table.quality,
        context=context,
        bbox=block.bbox,
    )
    body = block.text
    yield Chunk(
        key,
        block.paragraph,
        body[:1000],
        block.start_line,
        block.start_line + body[:1000].count("\n"),
        0,
        chunk_type="table",
        source_path=block.source_path,
        **common,
    )
    offset = len(" | ".join(table.header)) + 1 if table.header else 0
    for i, row in enumerate(table.rows, 1):
        value = " | ".join(row)
        path = f"{block.source_path}.rows[{i - 1}]" if block.source_path else ""
        for part in range(0, len(value), 1000):
            line = block.start_line + i - int(not table.header)
            yield Chunk(
                f"{key}-r{i}-{part}",
                block.paragraph,
                value[part : part + 1000],
                line,
                line,
                offset + part,
                parent_chunk_id=key,
                row_index=i,
                chunk_type="table_row",
                source_path=path,
                **common,
            )
        offset += len(value) + 1


def text_parts(doc, block, original):
    offset = len(original.text) - len(original.text.lstrip())
    if original.start_line is None or original.text[offset : offset + len(block.text)] != block.text:
        raise ValueError("切片无法对应原始段落")
    for i, part in enumerate(SPLITTER.create_documents([block.text]), 1):
        pos = offset + part.metadata["start_index"]
        text = part.page_content
        if not text.strip():
            continue
        line = original.start_line + original.text[:pos].count("\n")
        end = line + text.count("\n") - int(text.endswith("\n"))
        meta = block.record_metadata
        yield Chunk(
            f"{doc}-p{block.paragraph}-{i}",
            block.paragraph,
            text,
            line,
            end,
            pos,
            block.page,
            block.section,
            source_path=block.source_path,
            bbox=block.bbox,
            subject=meta.company if meta else "",
            report_year=meta.year if meta else None,
            spans=((block.paragraph, pos, len(text)),),
        )


def mergeable(a, b):
    return (
        a
        and a.chunk_type == b.chunk_type == "text"
        and a.paragraph != b.paragraph
        and (
            not a.source_path
            and not b.source_path
            or ".text_blocks[" in a.source_path
            and ".text_blocks[" in b.source_path
            and a.source_path.split(".text_blocks[")[0] == b.source_path.split(".text_blocks[")[0]
        )
        and a.page == b.page
        and a.section == b.section
        and min(len(a.text), len(b.text)) < 500
        and len(a.text) + len(b.text) < 1000
        and "|" not in a.text + b.text
    )


def split(state):
    originals = {block.paragraph: block for block in state.blocks}
    previous = pending = None
    for block in state.cleaned_blocks:
        parts = (
            table_chunks(state.document_id, block, previous)
            if block.table
            else text_parts(state.document_id, block, originals[block.paragraph])
        )
        for chunk in parts:
            if mergeable(pending, chunk):
                path = pending.source_path.split(" … ")[0] + " … " + chunk.source_path if chunk.source_path else ""
                pending = replace(
                    pending,
                    text=pending.text + "\n" + chunk.text,
                    source_path=path,
                    spans=pending.spans + chunk.spans,
                    end_line=chunk.end_line,
                )
            else:
                if pending:
                    yield pending
                pending = chunk
        previous = block
    if pending:
        yield pending
