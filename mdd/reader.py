"""Read a filled-in Model Documentation Template from a Word file."""

import re
from dataclasses import dataclass, replace
from functools import cache
from pathlib import Path

from docx import Document
from docx.table import Table

TEMPLATE = Path(__file__).parent.parent / "docs" / "Model Documentation Template.docx"
FIELD_ID = r"(?:\d+\.\d+|[A-D]\.\d+)"
TABLE_TITLE = re.compile(rf"({FIELD_ID}) (.+)")  # such as "6.1 Assumptions"
PROSE_FIELD = re.compile(rf"({FIELD_ID}) ([^.]+)\. (.+)", re.DOTALL)  # such as "4.1 Method summary. A LightGBM ..."
OPTIONAL_TABLES = {"6.3"}  # the template marks only these titled tables as optional


@dataclass(frozen=True)
class MddField:
    id: str
    name: str
    rule: str  # "Required", or "Conditional: ..."
    text: str  # empty when the developer left it blank or left the placeholder in


def _entry(text: str) -> str:
    """A cell that still holds its [placeholder] counts as blank."""
    text = text.strip()
    return "" if re.fullmatch(r"\[.*\]", text, re.DOTALL) else text


def _register(rows: list[list[str]]) -> str:
    """Turn a table with its own columns into text, one line per filled-in row."""
    header, *body = rows
    lines = []
    for row in body:
        filled = [f"{name}: {_entry(cell)}" for name, cell in zip(header, row) if _entry(cell)]
        if len(filled) > 1:  # a row holding only its ID or role is still blank
            lines.append("; ".join(filled))
    return "\n".join(lines)


def _is_field_table(header: list[str]) -> bool:
    """ID | Field | Rule | Entry, or the same without the Rule column."""
    return header in (["ID", "Field", "Rule", "Entry"], ["ID", "Field", "Entry"])


def _read(source) -> list[MddField]:
    """Every field the file holds, in document order, as the developer wrote it."""
    fields = []
    title = None
    prose = None  # a field written as a paragraph collects the paragraphs under it
    for block in Document(source).iter_inner_content():
        if isinstance(block, Table):
            prose = None
            rows = [[cell.text.strip() for cell in row.cells] for row in block.rows]
            if _is_field_table(rows[0]):
                for row in rows[1:]:
                    rule = row[2] if len(rows[0]) == 4 else "Required"
                    fields.append(MddField(row[0], row[1], rule, _entry(row[-1])))
            elif title:
                rule = "Conditional" if title[1] in OPTIONAL_TABLES else "Required"
                fields.append(MddField(title[1], title[2].rstrip("."), rule, _register(rows)))
            title = None
            continue
        text = block.text.strip()
        if not text:
            continue
        if block.style.name.startswith(("Heading", "Title")):
            title = prose = None
        elif match := PROSE_FIELD.fullmatch(text):
            title = None
            prose = len(fields)
            fields.append(MddField(match[1], match[2], "Required", _entry(match[3])))
        elif match := TABLE_TITLE.fullmatch(text):
            title, prose = match, None
        elif prose is not None:
            field = fields[prose]
            fields[prose] = replace(field, text=f"{field.text}\n{text}")
    return fields


@cache
def _template() -> tuple[MddField, ...]:
    return tuple(_read(TEMPLATE))


def read_mdd(source) -> list[MddField]:
    """Return every template field, in template order. `source` is a path or an open file.

    Names and rules come from the template, so a developer can't loosen a rule by editing it.
    A field the developer deleted comes back blank, so the Required check still sees it.
    Returns an empty list if the file holds no template fields at all.
    """
    given = {field.id: field for field in _read(source)}
    template = _template()
    if not given.keys() & {field.id for field in template}:
        return []
    fields = [replace(field, text=given[field.id].text if field.id in given else "") for field in template]
    known = {field.id for field in template}
    return fields + [field for field in given.values() if field.id not in known]
