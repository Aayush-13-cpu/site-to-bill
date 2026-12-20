"""Read a BOQ table from a PDF, photo, Excel or CSV file. Plain Python, no Odoo.

The ruled lines give the cells. A page's own text is used when it has some; a scan is read with Tesseract.
Contract money depends on this, so every row is checked: quantity x rate must equal the printed amount.
"""
import csv
import io
import os
import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from itertools import product

import cv2
import numpy as np

DPI = 300
MAX_PAGES = 300
MAX_ROWS = 20000
NUMERIC = ("quantity", "rate", "amount")
# Checked in this order: "Unit Rate" is a rate and "Item Description" a description.
HEADERS = [
    ("skip", r"words|remark|अक्षर"),
    ("amount", r"amount|total|जम्मा|रकम"),
    ("rate", r"rate|price|दर"),
    ("quantity", r"quantit|qty|परिमाण"),
    ("unit", r"^unit|एकाइ|इकाई"),
    ("name", r"desc|particular|item name|name of|विवरण"),
    ("code", r"^s\W{0,2}n|sl\W*no|serial|item\W*(no|code)|^no|क्र"),
]
TOTAL = re.compile(r"\btotal\b|\bvat\b|\bps amount\b|provisional sum amount|carried|brought|जम्मा", re.I)
DEVANAGARI = str.maketrans("०१२३४५६७८९", "0123456789")


class ReadError(Exception):
    pass


def _run(args, data=None):
    env = {**os.environ, "OMP_THREAD_LIMIT": "1"}
    return subprocess.run(args, input=data, capture_output=True, check=True, timeout=120, env=env).stdout


def is_picture(data):
    return data.startswith((b"%PDF", b"\xff\xd8", b"\x89PNG"))


def page_count(data):
    if not is_picture(data):
        return len(_sheets(data))
    if not data.startswith(b"%PDF"):
        return 1
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(data)
        f.flush()
        try:
            found = re.search(rb"Pages:\s+(\d+)", _run(["pdfinfo", f.name]))
        except subprocess.SubprocessError as e:
            raise ReadError("This PDF cannot be opened. It may be damaged or protected by a password.") from e
    pages = int(found[1]) if found else 0
    if not 0 < pages <= MAX_PAGES:
        raise ReadError(f"The PDF must have 1 to {MAX_PAGES} pages.")
    return pages


def _load(data, page):
    """Grey image of the page, and its own words as (x, y, text) in image pixels (none for a scan)."""
    if not data.startswith(b"%PDF"):
        image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE)
        if image is None:
            raise ReadError("This photo cannot be opened.")
        return image, []
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(data)
        f.flush()
        span = ["-f", str(page), "-l", str(page)]
        try:
            # -scale-to: a huge page size in a bad file must not fill the memory
            png = _run(["pdftoppm", *span, "-scale-to", str(DPI * 14), "-gray", "-png", f.name])
            box = _run(["pdftotext", *span, "-bbox", f.name, "-"]).decode("utf-8", "replace")
        except subprocess.SubprocessError as e:
            raise ReadError(f"Page {page} of the PDF cannot be read.") from e
    image = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_GRAYSCALE)
    size = re.search(r'<page width="([\d.]+)" height="([\d.]+)"', box)
    scale = image.shape[1] / float(size[1]) if size else 1
    words = []
    for x0, y0, x1, y1, text in re.findall(r'<word xMin="([\d.-]+)" yMin="([\d.-]+)" xMax="([\d.-]+)" yMax="([\d.-]+)">(.*?)</word>', box):
        for entity, char in (("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&amp;", "&")):
            text = text.replace(entity, char)
        words.append(((float(x0) + float(x1)) / 2 * scale, (float(y0) + float(y1)) / 2 * scale, text))
    return image, words


def _cells(image):
    """Boxes (x, y, w, h) between the ruled lines."""
    h, w = image.shape
    ink = cv2.adaptiveThreshold(image, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 51, 15)
    across = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((1, w // 40), np.uint8))
    down = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((h // 70, 1), np.uint8))
    lines = cv2.dilate(across | down, np.ones((7, 7), np.uint8))
    _n, _labels, stats, _c = cv2.connectedComponentsWithStats(255 - lines, connectivity=4)
    return [tuple(int(v) for v in s[:4]) for s in stats[1:]
             if w * 0.015 < s[2] < w * 0.97 and h * 0.007 < s[3] < h * 0.8 and s[4] > 0.6 * s[2] * s[3] and s[0] > 0 and s[1] > 0]


def _rows(boxes):
    """Cells joined left to right. Each is matched with its neighbour, so a tilted or bent page still works."""
    boxes = sorted(boxes)
    following, taken = {}, set()
    for a in boxes:
        near = [b for b in boxes if b not in taken and b[0] >= a[0] + a[2]
                and min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]) > 0.6 * max(a[3], b[3])]
        if near:
            following[a] = min(near, key=lambda b: (b[0], abs(b[1] - a[1])))  # the next one; a smudged cell may be missing
            taken.add(following[a])
    rows = []
    for start in (b for b in boxes if b not in taken):
        row = [start]
        while row[-1] in following:
            row.append(following[row[-1]])
        if len(row) >= 3:
            rows.append(row)
    return sorted(rows, key=lambda r: r[0][1])


def _ocr(image, boxes, numeric=False, scale=1.0):
    """Text of each box. All go on one clean sheet, so Tesseract starts once, not once per cell."""
    crops = []
    for x, y, w, h in boxes:
        pad = max(3, h // 30)
        crop = image[y + pad:y + h - pad, x + pad:x + w - pad]
        # lighten the paper, so shadows do not turn into letters
        paper = cv2.medianBlur(cv2.dilate(crop, np.ones((9, 9), np.uint8)), 31)
        crops.append(cv2.resize(cv2.divide(crop, paper, scale=255), None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC))
    gap = 40
    sheet = np.full((sum(c.shape[0] + gap for c in crops) + gap, max(c.shape[1] for c in crops) + 2 * gap), 255, np.uint8)
    tops, y = [], gap
    for c in crops:
        sheet[y:y + c.shape[0], gap:gap + c.shape[1]] = c
        tops.append(y)
        y += c.shape[0] + gap
    args = ["tesseract", "-", "-", "--psm", "6", "--dpi", str(DPI), "-l", "eng"]
    if numeric:
        args += ["-c", "tessedit_char_whitelist=0123456789.,"]
    tsv = _run([*args, "tsv"], cv2.imencode(".png", sheet)[1].tobytes()).decode("utf-8", "replace")
    texts, unsure = [[] for _b in boxes], [[] for _b in boxes]
    for word in csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE):
        if (word["text"] or "").strip():
            middle = int(word["top"]) + int(word["height"]) / 2
            index = max((i for i, top in enumerate(tops) if top <= middle), default=0)
            sure = numeric or (float(word["conf"]) > 35 and (texts[index] or any(c.isalnum() for c in word["text"])))
            (texts if sure else unsure)[index].append(word["text"].strip())
    # specks of dirt are read as words Tesseract is unsure of; keep those only when the cell has nothing better
    return [" ".join(t or u) for t, u in zip(texts, unsure)]


def number(text):
    """1,30,69,800.00 -> 13069800.0. None when it is not a number."""
    text = re.sub(r"[\s,]|(rs|npr)\.?", "", (text or "").translate(DEVANAGARI).lower()).strip(".-|")
    if re.fullmatch(r"\d+(\.\d+)?", text):
        return float(text)
    # a comma read as a dot: 25.000.00
    return float(text.replace(".", "", text.count(".") - 1)) if re.fullmatch(r"\d+(\.\d{2,3})*\.\d{2}", text) else None


def _agree(quantity, rate, amount):
    return abs(quantity * rate - amount) <= max(0.06, 0.006 * rate, 0.006 * quantity)


def settle(reads, exact=False):
    """Pick the readings of quantity, rate and amount that agree. Returns (values, problem).

    ``exact``: the text came from the file itself, so a price that does not fit is the file's own and stays as printed.
    """
    options = {k: [n for n in dict.fromkeys(number(t) for t in reads.get(k, [])) if n is not None] for k in NUMERIC}
    for q, r, a in product(*(options[k] for k in NUMERIC)):
        if _agree(q, r, a):
            return {"quantity": q, "rate": r, "amount": a}, ""
    best = {k: (options[k] or [None])[0] for k in NUMERIC}
    # One number is hidden by a stamp or badly read: the other two give it, if the result is a clean price or quantity.
    for hidden, (x, y) in (("rate", ("amount", "quantity")), ("quantity", ("amount", "rate"))):
        if not exact and best[x] and best[y] and reads.get(hidden):
            value = round(best[x] / best[y], 2)
            if _agree(*({**best, hidden: value}[k] for k in NUMERIC)) and abs(best[x] / best[y] - value) < 1e-6:
                return {**best, hidden: value}, f"The {hidden} was not clear; worked out from the other two"
    missing = [k for k in NUMERIC if best[k] is None]
    if missing in (["rate", "amount"], ["amount"]) and not any(t.strip() for k in missing for t in reads.get(k, [])):
        if missing == ["amount"]:  # the table has no amounts
            best["amount"] = round(best["quantity"] * best["rate"], 2)
        return best, ""  # an unpriced BOQ
    if missing:
        return best, "Could not read: " + ", ".join(missing)
    return best, "Quantity x rate is not the printed amount"


def _column(text):
    text = " ".join(text.lower().split())
    return next((name for name, pattern in HEADERS if re.search(pattern, text)), None)


def _header(texts):
    found = [_column(t) for t in texts]
    if "rate" not in found and "amount" in found and found.index("amount") and found[found.index("amount") - 1] is None:
        found[found.index("amount") - 1] = "rate"  # a stamp over the heading; the rate stands before the amount
    return found if {"name", "quantity"} <= set(found) and len(set(found) - {None}) >= 4 else None


def read_page(data, page=1, columns=None):
    """Rows of one page: dicts with kind (item, heading, total), code, name, unit, quantity, rate, amount, problem.

    ``columns`` is the layout from the page before, for pages that do not repeat the header. Returns (rows, columns).
    """
    if not is_picture(data):
        return _read_sheet(_sheets(data)[page - 1]), None
    image, words = _load(data, page)
    rows = _rows(_cells(image))
    if not rows:
        return [], columns

    def own_text(box):
        x, y, w, h = box
        return " ".join(t for wx, wy, t in words if x <= wx <= x + w and y <= wy <= y + h)

    digital = len(words) > 20 and sum(bool(own_text(b)) for r in rows for b in r) > len(rows)
    width = max(len(r) for r in rows)
    texts = {}
    if digital:
        texts = {b: own_text(b) for r in rows for b in r}

    # the header is in the first rows; later pages may leave it out
    start = 0
    for index, row in enumerate(rows[:6]):
        head = [texts[b] for b in row] if digital else _ocr(image, row)
        found = _header(head)
        if found:
            edges, start = [(b[0], b[0] + b[2]) for b in row], index + 1
            columns = [[name, lo / image.shape[1], hi / image.shape[1]] for name, (lo, hi) in zip(found, edges)]
            break
    if not columns:
        return [], None
    full = next((r for r in rows[start:] if len(r) == len(columns) == width), None)
    if not start and full:  # same table, other position on this page
        columns = [[c[0], b[0] / image.shape[1], (b[0] + b[2]) / image.shape[1]] for c, b in zip(columns, full)]

    named, cells = [], {name: [] for name in ("code", "name", "unit", *NUMERIC)}
    for row in rows[start:]:
        record = {}
        for box in row:
            middle = (box[0] + box[2] / 2) / image.shape[1]
            hit = [c[0] for c in columns if c[1] <= middle <= c[2]]
            if hit and hit[0] in cells and hit[0] not in record:
                record[hit[0]] = box
        # a smudge can hide a cell from the search: take its place between its neighbours
        for name, lo, hi in columns:
            x0, x1 = int(lo * image.shape[1]), int(hi * image.shape[1])
            if name in cells and name not in record and not any(b[0] < (x0 + x1) / 2 < b[0] + b[2] for b in row):
                beside = min(row, key=lambda b: min(abs(b[0] - x1), abs(b[0] + b[2] - x0)))
                record[name] = (x0, beside[1], x1 - x0, beside[3])
                if digital:
                    texts[record[name]] = own_text(record[name])
        # a total's label is one wide cell over the first columns
        if row[0][2] > 1.5 * (columns[0][2] - columns[0][1]) * image.shape[1] and record.get("code") != row[0]:
            record["name"] = row[0]
            record.pop("code", None)
        for name, box in record.items():
            cells[name].append(box)
        named.append(record)

    reads = {}
    if digital:
        reads = {box: [texts[box]] for boxes in cells.values() for box in boxes}
    else:
        jobs = [(boxes, name in NUMERIC, s) for name, boxes in cells.items() if boxes
                for s in ((1.0, 0.7, 1.4) if name in NUMERIC else (1.0,))]
        with ThreadPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
            for (boxes, *_rest), found in zip(jobs, pool.map(lambda j: _ocr(image, *j), jobs)):
                for box, text in zip(boxes, found):
                    reads.setdefault(box, []).append(text)

        for box in (record[name] for record in named for name in ("name", "unit") if name in record and "quantity" in record):
            if not reads[box][0].strip():
                reads[box] = _ocr(image, [box])  # alone, a short word is sometimes found after all
    return _lines([{name: reads[box] for name, box in record.items()} for record in named], exact=digital), columns


def _lines(records, exact):
    """What each table row is. ``records`` hold the readings of each named cell."""
    result = []
    for record in records:
        def text(name):
            return record[name][0].strip() if record.get(name) else ""
        values, problem = settle({k: record[k] for k in NUMERIC if k in record}, exact)
        code = re.sub(r"[^\w./()-]", "", text("code").translate(DEVANAGARI)).strip(".-_")
        name = " ".join(text("name").strip("| ").split())
        if not any(t.strip() for texts in record.values() for t in texts) or re.fullmatch(r"\(?[1-9]\)?", name):
            continue  # an empty row, or the row of column numbers under the heading
        unit = text("unit").strip("|[]. ")
        line = {"code": code, "name": name, "unit": unit, **values, "problem": problem, "kind": "item"}
        after_total = not code and values["quantity"] is None and result and result[-1]["kind"] == "total"
        if after_total or (TOTAL.search(name) and (not code or values["quantity"] is None)):
            line["kind"] = "total"
        elif not unit and all(v is None for v in values.values()):
            line["kind"] = "heading"
        result.append(line)
    return result


def _sheets(data):
    """Visible sheets of an Excel file, or the one table of a CSV, as rows of text."""
    def text(value):
        if isinstance(value, float):
            return f"{value:.6f}".rstrip("0").rstrip(".")
        return "" if value is None else str(value).strip()
    try:
        if data.startswith(b"PK"):
            import openpyxl
            book = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            return [[[text(v) for v in row] for row in sheet.iter_rows(max_row=MAX_ROWS, values_only=True)]
                    for sheet in book.worksheets if sheet.sheet_state == "visible"]
        if data.startswith(b"\xd0\xcf\x11\xe0"):
            import xlrd
            book = xlrd.open_workbook(file_contents=data)
            return [[[text(v) for v in sheet.row_values(i)] for i in range(min(sheet.nrows, MAX_ROWS))]
                    for sheet in book.sheets() if not sheet.visibility]
    except Exception as e:  # both libraries raise many kinds of errors on a damaged file
        raise ReadError("This Excel file cannot be opened. It may be damaged or protected by a password.") from e
    if b"\0" in data[:4096]:
        raise ReadError("This file is not a PDF, photo, Excel or CSV file.")
    try:
        content = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        content = data.decode("cp1252", "replace")
    first = content[:4096]
    delimiter = max(",;\t", key=first.count)
    return [[[text(v) for v in row] for row in list(csv.reader(io.StringIO(content), delimiter=delimiter))[:MAX_ROWS]]]


def _read_sheet(rows):
    for index, row in enumerate(rows[:40]):
        found = _header(row)
        if found:
            break
    else:
        return []
    records = []
    for row in rows[index + 1:]:
        record = {}
        for name, value in zip(found, row):
            if name and name != "skip" and name not in record:
                record[name] = [value]
        records.append(record)
    return _lines(records, exact=True)
