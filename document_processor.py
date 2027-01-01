"""Page-local PDF extraction with offline OCR, layout analysis and table rows."""
import logging
import math
import os
import re
import unicodedata
from pathlib import Path
from threading import Lock

import pymupdf
import pymupdf4llm

LOG = logging.getLogger(__name__)
TESSDATA = Path(__file__).resolve().parent / "tessdata"
_PARSE_LOCK = Lock()
_TABLE_RULE = re.compile(r"^\s*\|(?:\s*:?-+:?\s*\|)+\s*$")


def needs_ocr(text):
    """Detect missing text, replacement glyphs and fragmented OCR layers."""
    letters = re.findall(r"[^\W\d_]+", text)
    singles = sum(len(word) == 1 for word in letters)
    broken = re.search(r"\b(?:[a-zA-Z]\s+){3,}[a-zA-Z]\b", text)
    return (sum(c.isalnum() for c in text) < 24
            or text.count("\ufffd") > max(2, len(text) * 0.01)
            or (broken is not None and singles >= 0.20 * len(letters)))


def _ocr(page):
    # Re-render in RGB to exclude any existing hidden, damaged text layer.
    area = max(1, page.rect.width * page.rect.height)
    dpi = min(220, int(72 * math.sqrt(12_000_000 / area)))
    if dpi < 1:
        raise ValueError("Page too large to rasterize")
    path = os.environ.get("DOCUMIND_TESSDATA", str(TESSDATA))
    lang = os.environ.get("DOCUMIND_OCR_LANG", "eng")
    pixels = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB, alpha=False)
    return pixels.pdfocr_tobytes(language=lang, tessdata=path)


def _clean(text):
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"(?m)^#{1,6}\s+", "", text)
    text = re.sub(r"(?<=\w)-\n(?=[a-z])", "", text)
    text = re.sub(r"<br\s*/?>", " ", text)
    text = text.replace("**", "").replace("\u00ad", "")
    return re.sub(r"[ \t]+", " ", text).strip()


def _year_rows(page):
    """Recover repeated year bands from visual coordinates, including rotated pages."""
    words = []
    for *box, value, _, _, _ in page.get_text("words"):
        rect = pymupdf.Rect(box) * page.rotation_matrix
        words.append((rect.y0, (rect.x0+rect.x1)/2, rect.x0,
                      unicodedata.normalize("NFKC", value)))
    lines = []
    for y, x, left, value in sorted(words):
        if not lines or y-lines[-1][0] > 3:
            lines.append((y, []))
        lines[-1][1].append((x, left, value))
    for _, line in lines:
        line.sort()
    for y, line in lines:
        columns = [(x, v) for x, _, v in line if re.fullmatch(r"(?:19|20)\d\d|Longer", v)]
        if len(columns) < 3:
            continue
        width = sum(1 for _, v in columns if v == columns[0][1])
        size = len(columns)//width
        years = [v for _, v in columns[:size]]
        if size < 3 or [v for _, v in columns] != years*width:
            continue
        groups = []
        for start in range(0, len(columns), size):
            lo, hi = columns[start][0], columns[start+size-1][0]
            name = " ".join(v for top, row in lines if 5 < y-top < 24
                            for x, _, v in row if lo <= x <= hi)
            groups.append(re.sub(r"\d+$", "", name) if width > 1 else "")
        if len(set(groups)) != width or (width > 1 and not all(groups)):
            continue
        gap = min(b[0]-a[0] for a,b in zip(columns, columns[1:]))
        if gap < 10:
            continue
        rows, parent, margin, last = [], "", None, y
        for top, row in lines:
            if top-last > 45:
                break
            if top <= y:
                continue
            label = [v for x, _, v in row if x < columns[0][0]-gap/2 and v != "."]
            cells = [""]*len(columns)
            for x, _, v in row:
                j = min(range(len(columns)), key=lambda i: abs(columns[i][0]-x))
                if abs(columns[j][0]-x) < gap/2 and re.fullmatch(r"[\d.,%+\-\u2013\u2212\u00b1]+", v):
                    cells[j] += v
            if not label or sum(bool(re.search(r"\d", c)) for c in cells) < len(cells)*0.65:
                continue
            last = top
            title = re.sub(r"(?<=[a-zA-Z])\d$", "", " ".join(label))
            if margin is not None and row[0][1] > margin+4:
                title = title + " | " + parent
            else:
                parent, margin = title, row[0][1]
            for i, group in enumerate(groups):
                fields = [f"{year.replace('Longer', 'Longer run')}: {value}"
                          for year, value in zip(years, cells[i*size:(i+1)*size]) if value]
                if fields:
                    rows.append(" | ".join([title] + ([group] if group else []) + fields))
        if len(rows) >= width*2 and len(rows) % width == 0:
            return rows
    return []


def _parts(markdown, page=None):
    """Associate every row with column names so chunks remain intelligible."""
    lines = markdown.splitlines()
    single_grid = page is not None and sum(bool(_TABLE_RULE.match(s)) for s in lines) == 1
    parts, prose = [], []
    count = 0

    def flush():
        text = _clean("\n".join(prose))
        if text:
            parts.append(("text", text))
        prose.clear()

    def cells(line):
        return [_clean(re.sub(r"<br\s*/?>", " ", cell)).replace(r"\|", "|")
                for cell in re.split(r"(?<!\\)\|", line.strip().removeprefix("|").removesuffix("|"))]

    i = 0
    while i < len(lines):
        if (i + 1 < len(lines) and lines[i].lstrip().startswith("|")
                and _TABLE_RULE.match(lines[i+1])):
            flush()
            headers = cells(lines[i])
            count += 1
            i += 2
            rows = []
            section = ""
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                fields = []
                values = cells(lines[i])
                # A standalone heading in a numeric grid scopes subsequent records.
                if (rows and len(values) >= 3 and values[0] and not any(values[1:])
                        and i+1 < len(lines) and lines[i+1].lstrip().startswith("|")
                        and sum(bool(re.search(r"\d", v)) for v in cells(lines[i+1])[1:]) >= 2):
                    section = values[0]
                    i += 1
                    continue
                for j, value in enumerate(values):
                    label = headers[j] if j < len(headers) else ""
                    if j == 0 and section:
                        label = section
                    if value:
                        fields.append(f"{label or 'Column '+str(j+1)}: {value}")
                if fields:
                    rows.append(" | ".join(fields))
                i += 1
            recovered = []
            if (single_grid
                    and len(re.findall(r"\b(?:19|20)\d\d\b", " ".join(headers + rows[:1]))) >= 3):
                recovered = _year_rows(page)
                if recovered and len(recovered) >= len(rows)-1:
                    rows = recovered
                else:
                    recovered = []
            after = next((_clean(line) for line in lines[i:] if line.strip()), "")
            before = parts[-1][1].splitlines()[-5:] if parts and parts[-1][0] == "text" else []
            caption = next((s for s in [after, *reversed(before)]
                            if re.match(r"Table\s+\d+[.:]", s, re.I)), "")
            if caption:
                caption = re.split(r"(?<!\d\.)(?<=\.)\s+(?=[A-Z])", caption, maxsplit=1)[0]
                date = re.search(r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December) (?:19|20)\d\d\b", caption)
                if len(caption) > 95:
                    caption = caption[:55].rsplit(" ", 1)[0] + (" ... " + date[0] if date else " ...")
                if recovered and "Percent" in before:
                    caption += " (percent)"
                def labeled(row):
                    # The publication date does not describe an earlier forecast.
                    if recovered and date and re.match(r"^\w+ projections? \|", row, re.I):
                        return caption.replace(date[0], "prior forecast") + " | " + row
                    return caption + " | " + row
                rows = [labeled(row) for row in rows]
            if recovered:
                parts.extend(("table", row) for row in rows)
            else:
                parts.append(("table", "\n".join(rows) or " | ".join(headers)))
        else:
            prose.append(lines[i])
            i += 1
    flush()
    return parts, count


def _layout(doc):
    try:
        pages = pymupdf4llm.to_markdown(doc, page_chunks=True, use_ocr=False,
                                       show_progress=False)
        if len(pages) == len(doc):
            return [p["text"] for p in pages]
    except Exception:
        LOG.warning("Layout batch failed. Retrying individual pages.", exc_info=True)
    result = []
    for page in doc:
        try:
            result.append(pymupdf4llm.to_markdown(doc, pages=[page.number],
                                                  use_ocr=False, show_progress=False))
        except Exception:
            LOG.warning("Using native text for batch page %d", page.number)
            result.append(page.get_text(sort=True))
    return result


def extract_pages(pdf_path, progress=None):
    """Use small batches to bound memory. Preserve original physical page IDs."""
    pages = []
    # PyMuPDF layout inference uses process-global state.
    with _PARSE_LOCK, pymupdf.open(pdf_path) as doc:
        for start in range(0, len(doc), 12):
            originals = []
            with pymupdf.open() as batch:
                for n in range(start, min(start+12, len(doc))):
                    page = doc[n]
                    native = page.get_text().strip()
                    used = False
                    if needs_ocr(native) and (native or page.get_images() or page.get_drawings()):
                        try:
                            with pymupdf.open(stream=_ocr(page), filetype="pdf") as scan:
                                candidate = scan[0].get_text().strip()
                                if (any(c.isalnum() for c in candidate)
                                        and (not native or not needs_ocr(candidate)
                                             or len(candidate) > len(native))):
                                    batch.insert_pdf(scan)
                                    native, used = candidate, True
                        except Exception:
                            LOG.warning("OCR failed on page %d", n+1, exc_info=True)
                    if not used:
                        batch.insert_pdf(doc, from_page=n, to_page=n)
                    originals.append((n+1, native, used))
                for offset, ((number, native, used), md) in enumerate(zip(originals, _layout(batch))):
                    parts, count = _parts(md, batch[offset])
                    if not parts or not any(c.isalnum() for _, t in parts for c in t):
                        parts = [("text", native)] if native else []
                    if parts:
                        pages.append(dict(page=number, text="\n\n".join(t for _, t in parts),
                                          parts=parts, ocr=used, tables=count))
            if progress:
                progress(start+len(originals), len(doc))
    return pages


def chunk_pages(pages, filename, chunk_size=800, overlap=150):
    """Keep prose and table rows separate. Never drop a short cover or caption."""
    if chunk_size < 1 or overlap < 0:
        raise ValueError("Invalid chunk size or overlap")
    chunks = []
    for page in pages:
        def emit(text):
            if text.strip():
                chunks.append(dict(text=text.strip(), source=filename, page=page["page"],
                                   kind=kind, ocr=page.get("ocr", False)))

        for kind, text in page.get("parts", [("text", page["text"])]):
            table = kind == "table"
            units = text.splitlines() if table else re.split(r"(?<=[.!?])\s+|\n\s*\n", text)
            current = ""
            for unit in units:
                unit = " ".join(unit.split())
                if not unit:
                    continue
                if len(current) + len(unit) + 1 > chunk_size:
                    emit(current)
                    room = min(overlap, chunk_size-len(unit)-1)
                    tail = current[-room:] if room > 0 and not table else ""
                    current = tail.partition(" ")[2]
                while len(unit) > chunk_size:
                    cut = unit.rfind(" ", 0, chunk_size+1)
                    if cut < 1:
                        cut = chunk_size
                    emit(unit[:cut])
                    unit = unit[cut:].lstrip()
                current = (current + ("\n" if table else " ") + unit).strip()
            emit(current)
    return chunks
