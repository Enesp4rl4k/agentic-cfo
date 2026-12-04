"""Tables and CSV in a text: which column an identity or amount header names, and which rows of the text are records of that table.

A header row is a line whose cells name columns (an identity label such as VKN / Vergi No / TCKN / IBAN / Telefon / Kart No, or an
amount word such as Tutar / KDV / Vergi / Bakiye). A row is a record of the table only when it LINES UP with the header (the same
number of cells); anything else ends the table. The identity columns feed `detectors._column_spans`; the amount columns are protected
data (`amount_column_spans`): a value under "Tutar" is never an identity, whatever its digits pass.
"""
from __future__ import annotations

import re

IBAN, PAN, TCKN, VKN, PHONE = "IBAN", "CARD", "TCKN", "VKN", "TEL"  # the type names of `detectors` (it imports this module)

# ── header-row columns: a table / CSV whose header cell is an identity label ─────────────────────────────

# A header cell counts only when the WHOLE cell is an identity label (a few leading words allowed: "Alıcı IBAN", "Müşteri
# VKN"), in the folded spelling. "Vergi", "KDV", "Tutar", "Vergi Tutarı" are not here: they head amounts, and an amount column
# is never touched. A value in such a column is taken only when it passes that identity's checksum / shape.
_FOLD = str.maketrans("ıİIğĞşŞöÖüÜçÇâÂîÎûÛ", "iiiggssoouuccaaiiuu")
_NO = r"(?:\s*(?:no|nr|numarasi|numara))?"
_COLUMN_WORDS = (
    (TCKN, r"(?:t\.?c\.?(?:\s?k\.?n\.?)?|kimlik|vatandaslik|t\.?c\.?\s*kimlik|national\s*id|identity)" + _NO),
    (VKN, r"(?:vkn|v\.k\.n\.?|vkno|vergi\s*kimlik|vergi|tax|vat)" + _NO + r"(?:\s*(?:id|number))?"),
    (IBAN, r"(?:iban|hesap\s*iban)" + _NO),
    (PHONE, r"(?:tel|telefon|gsm|cep|cep\s*tel|cep\s*telefonu|mobil|mobile|phone|whatsapp|faks|fax)" + _NO + r"(?:\s*number)?"),
    (PAN, r"(?:kart|kredi\s*karti|card|pan)" + _NO + r"(?:\s*number)?"),
)
_COLUMN_LABELS = tuple(
    (t, re.compile(r"(?:[a-z]+\s+){0,3}" + w + r"\.?")) for t, w in _COLUMN_WORDS
)
# "vergi" / "tax" / "vat" alone head amount columns: they are in the pattern above only to be followed by a number word.
_BARE_AMBIGUOUS = re.compile(r"(?:[a-z]+\s+){0,3}(?:vergi|tax|vat)\.?")


def _header_types(cell: str) -> set[str]:
    """The identity types a header cell names: "VKN" -> {VKN}, "VKN/TCKN" -> both, "Vergi" / "Tutar" -> none."""
    folded = re.sub(r"[_*`\s]+", " ", cell.translate(_FOLD).lower().replace('"', " ")).strip(" :")
    types: set[str] = set()
    for part in re.split(r"\s*[/&+]\s*|\s+(?:ve|veya|or)\s+", folded):
        part = part.strip()
        if not part or _BARE_AMBIGUOUS.fullmatch(part):
            return set()
        hit = {t for t, rx in _COLUMN_LABELS if rx.fullmatch(part)}
        if not hit:
            return set()
        types |= hit
    return types


def _split_cells(line: str, delimiter: str) -> list[tuple[int, int]]:
    """(start, end) of each cell of `line`; a double-quoted cell may hold the delimiter. Outer pipes are no cells."""
    cells: list[tuple[int, int]] = []
    start, quoted = 0, False
    for i, ch in enumerate(line):
        if ch == '"':
            quoted = not quoted
        elif ch == delimiter and not quoted:
            cells.append((start, i))
            start = i + 1
    cells.append((start, len(line)))
    stripped = line.strip()
    # outer pipes are no cells, but only when BOTH are there (markdown): "|a|b" is three cells, the first one empty
    both = len(stripped) > 1 and stripped.startswith("|") and stripped.endswith("|") and len(cells) > 2
    if delimiter == "|" and both and not line[cells[0][0]:cells[0][1]].strip() and not line[cells[-1][0]:cells[-1][1]].strip():
        cells = cells[1:-1]
    return cells


def _cell_value(line: str, cell: tuple[int, int]) -> tuple[int, int]:
    """The cell without its padding, its quotes and one leading sign."""
    a, b = cell
    while a < b and (line[a].isspace() or line[a] in "\"'*`"):
        a += 1
    while b > a and (line[b - 1].isspace() or line[b - 1] in "\"'*`"):
        b -= 1
    if a < b and line[a] in "+-−":
        a += 1
    return a, b


_COLUMN_DELIMITERS = ("|", "\t", ";", ",")
# A header cell of an AMOUNT column ("Tutar", "KDV", "Vergi", "Borç", "Bakiye", "Toplam" ...), folded. Its data cells are protected from
# every identifier detector (a "Tutar" column value is never an identity, whatever its checksum says), and a row that does not
# line up with its header never gets the identity-column rule.
_AMOUNT_HEADER = re.compile(
    r"(?:[a-z]+\s+){0,2}(?:tutar|tutari|toplam|toplami|net|brut|bakiye|bakiyesi|borc|borcu|alacak|alacagi|kdv|vergi|matrah|stopaj|"
    r"fiyat|bedel|ucret|maas|kira|amount|total|subtotal|balance|debit|credit|price|fee|cost|gelir|gider|ciro|odeme|tahsilat|kar|"
    r"zarar|limit|tl|try|usd|eur|adet|miktar|qty|quantity|masraf|harcama|fatura|faturasi)(?:\s+(?:tutari|toplami|tl|try|usd|eur|\(.*\)))?\.?"
)
# A cell that labels a TOTAL line ("Toplam, 3744112455"): that row is running text or a sum line, not a record of the table.
_TOTAL_WORDS = re.compile(
    r"\b(?:toplam|net|tutar|total|subtotal|bakiye|balance|kar|zarar|borc|alacak|odeme|odenen|odendi|yatan|tahsilat|iade|gelir|gider|"
    r"ciro|kdv|vergi|vergisi|fatura|masraf|harcama|kalan|genel|ara|bugun|bu ay|hesaba)\w*"
)
_NUMERIC_CELL = re.compile(r"[\d.,\s'+\-−%]*\d[\d.,\s'+\-−%]*")


def _fold_cell(cell: str) -> str:
    return re.sub(r"[_*`\s]+", " ", cell.translate(_FOLD).lower().replace('"', " ")).strip(" :")


class _Table:
    """The shape of the table a header row opens: its delimiter, its number of cells, and which cells head identities / amounts."""

    def __init__(self, delimiter: str, cells: int, identity: dict[int, set[str]], amount: set[int]) -> None:
        self.delimiter, self.cells, self.identity, self.amount = delimiter, cells, identity, amount


def _header_row(line: str) -> _Table | None:
    """A line whose cells name columns: at least one identity or amount header, no cell that is a number (a row with a number in
    it is a record or a sentence, never a header)."""
    for delimiter in _COLUMN_DELIMITERS:
        if delimiter not in line or len(line) > 400:
            continue
        cells = _split_cells(line, delimiter)
        if len(cells) < 2 or any(_NUMERIC_CELL.fullmatch(line[a:b].strip()) for a, b in cells):
            continue
        identity: dict[int, set[str]] = {}
        amount: set[int] = set()
        for i, (a, b) in enumerate(cells):
            if b - a > 60:
                continue
            if types := _header_types(line[a:b]):
                identity[i] = types
            elif _AMOUNT_HEADER.fullmatch(_fold_cell(line[a:b])):
                amount.add(i)
        if identity or amount:
            return _Table(delimiter, len(cells), identity, amount)
    return None


def is_header_row(line: str) -> bool:
    return _header_row(line) is not None


def header_delimiter(line: str) -> str | None:
    """The delimiter of the table the header row `line` opens, or None when `line` is no header row."""
    header = _header_row(line)
    return None if header is None else header.delimiter


def row_lines_up(header_line: str, line: str) -> bool:
    """`line` has as many cells as the header row `header_line` (a record of its table)."""
    header = _header_row(header_line)
    return header is not None and header.delimiter in line and len(_split_cells(line, header.delimiter)) == header.cells


def _table_rows(text: str):
    """(offset of the line, the line, its cells, its table) for every DATA row of every table in `text`.

    A table is opened by a header row and holds only the rows that LINE UP with it: a row with another number of cells ends the
    table (a short row, a sentence with a comma, text after the table), and so does a blank line, a line without the delimiter,
    a row of letters only (the next table's header, even one with no identity in it) and a new header row, which opens the next
    table. A markdown separator row and a "Toplam, ..." line are skipped. A value is never read from a row that does not line up."""
    table: _Table | None = None
    seen_row = False
    offset = 0
    for line in text.split("\n"):
        base, offset = offset, offset + len(line) + 1
        if (header := _header_row(line)) is not None:
            table, seen_row = header, False
            continue
        if table is None:
            continue
        if not line.strip() and not seen_row:
            continue  # blank lines between the header and its first row: `_own_line_before` reads the header across them too
        if not line.strip() or table.delimiter not in line:
            table = None
            continue
        cells = _split_cells(line, table.delimiter)
        if len(cells) != table.cells:
            table = None
            continue
        parts = [line[a:b].strip() for a, b in cells]
        if all(not p.strip(" -:|") for p in parts):  # a markdown separator row
            continue
        if not any(c.isdigit() for c in line):  # letters only: the next table's header (or a row that says nothing)
            table = None
            continue
        if any(_TOTAL_WORDS.search(_fold_cell(p)) or _words(p) >= 4 for p in parts if p):
            continue  # a sum line or a sentence, not a record
        seen_row = True
        yield base, line, cells, table


def _words(cell: str) -> int:
    """How many words with a letter in them the cell has ("100 000 001 46" has none: a grouped number is no phrase)."""
    return sum(1 for w in cell.split() if any(c.isalpha() for c in w))


def amount_column_spans(text: str) -> list[tuple[int, int, bool]]:
    """The cells under an amount header ("Tutar", "KDV", "Vergi" ...), as strong protected spans: no identifier detector may touch
    them, whatever their digits pass (about one 10-digit amount in ten passes the VKN checksum, one 11-digit in a hundred the TCKN's)."""
    if "\n" not in text or not any(c.isdigit() for c in text):
        return []
    out: list[tuple[int, int, bool]] = []
    for base, line, cells, table in _table_rows(text):
        for index in table.amount:
            a, b = cells[index]
            while a < b and (line[a].isspace() or line[a] in "\"'"):
                a += 1
            while b > a and (line[b - 1].isspace() or line[b - 1] in "\"'"):
                b -= 1
            if a < b and any(c.isdigit() for c in line[a:b]):
                out.append((base + a, base + b, True))
    return out


def non_identity_cell_spans(text: str) -> list[tuple[int, int, bool]]:
    """The cells of a recognised table whose column header is NOT an identity label: only their own header could label them, so no
    unlabelled number rule (the bare 11-digit TCKN rule) may take a value there ("Satış;Tutar" / "13797895964;1500")."""
    if "\n" not in text or not any(c.isdigit() for c in text):
        return []
    out: list[tuple[int, int, bool]] = []
    for base, line, cells, table in _table_rows(text):
        for index, (a, b) in enumerate(cells):
            if index not in table.identity and any(c.isdigit() for c in line[a:b]):
                out.append((base + a, base + b, True))
    return out
