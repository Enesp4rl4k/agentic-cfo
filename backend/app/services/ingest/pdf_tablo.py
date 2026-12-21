"""A text PDF's statement table read BY POSITION: the columns the plain text loses.

A bank PDF is a drawing of a table: every cell is placed at an x and a y. Read as text, an empty Borç or Alacak cell leaves
no trace and the one amount left on a line says nothing about the side it stood on. Here the words keep their positions
(`pdf_embedded.sayfa_kelimeleri`, read in the PDF child process) and the table is put back:

  * words on one y are a row; the header row is the row naming the most known columns (`recognize` aliases, the same words
    an Excel header is read by);
  * the columns are the x-ranges the words of the header and of the dated rows occupy, merged where the gap between two
    words is no wider than a gap inside a cell. A column boundary is a vertical channel NO word of any of those rows crosses,
    on every page; a header whose cells do not each get their own channel is no table;
  * a row without a date and without an amount is the wrapped end of the description above it, or a page header/footer; a
    row with an amount is NEVER dropped (it is emitted, and the table reader holds what it cannot read); a header repeated on
    a later page is emitted as the repeat it is (the table reader drops and counts it).

The result is the plain list of rows an XLSX gives, handed to the SAME reader (`rows._tablo_ekstresi`): direction rules, balance
chain, hold-and-ask, per-currency totals are not touched. Nothing is inferred from the positions beyond which column a cell
stood in; a layout that is not a clean grid (text-line PDFs, columns that touch, a second differing header, a page without a
text layer) returns NO table and the text path reads the file as before. `ReadLedger.pdf_yolu` says which path was used.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.core.turkish import fold
from app.services.ingest.hesap_gruplari import metin_basligi
from app.services.ingest.table import _AY_ADLARI, Tablo, anahtar, tabloyu_bul

_TARIH = re.compile(r"\d{1,2}[./-]\d{1,2}[./-](?:\d{4}|\d{2})|\d{4}-\d{2}-\d{2}")
_PARA = re.compile(r"[(+-]?\d[\d.,]*[.,]\d{2}\)?-?")
_MIN_BASLIK = 3          # a header row names at least this many known columns
_UST_SATIR = 20          # the rows above the header kept as the statement's identity (the table reader looks 25 rows down)
_DEVAM_ARALIK = 1.6      # a wrapped line is no further below the row above than this many word heights


@dataclass
class _Satir:
    sayfa: int
    y: float
    kelimeler: list[tuple[float, float, str]]      # (x0, x1, text), left to right
    h: float = 0.0
    hucreler: list[str] = field(default_factory=list)

    @property
    def metin(self) -> str:
        return " ".join(k[2] for k in self.kelimeler)


def _satirlar(sayfalar: list[list[list[Any]]]) -> tuple[list[_Satir], float]:
    """Rows by y (a word joins the row whose centre is within half a word height), left to right; and the median word height."""
    boylar = sorted(k[3] - k[1] for s in sayfalar for k in s)
    h = boylar[len(boylar) // 2] if boylar else 0.0
    out: list[_Satir] = []
    for no, sayfa in enumerate(sayfalar):
        cur: list[list[Any]] = []
        merkez = 0.0
        for k in sorted(sayfa, key=lambda k: ((k[1] + k[3]) / 2, k[0])):
            c = (k[1] + k[3]) / 2
            if cur and abs(c - merkez) > 0.5 * h:
                out.append(_Satir(no, merkez, [(w[0], w[2], w[4]) for w in sorted(cur, key=lambda w: w[0])], h))
                cur = []
            merkez = c if not cur else (merkez * len(cur) + c) / (len(cur) + 1)
            cur.append(k)
        if cur:
            out.append(_Satir(no, merkez, [(w[0], w[2], w[4]) for w in sorted(cur, key=lambda w: w[0])], h))
    return out, h


def _gruplar(s: _Satir, bosluk: float) -> list[list[tuple[float, float, str]]]:
    """The words of a row as cells: a gap wider than the one inside a cell starts the next."""
    gruplar: list[list[tuple[float, float, str]]] = []
    for k in s.kelimeler:
        if gruplar and k[0] - gruplar[-1][-1][1] <= bosluk:
            gruplar[-1].append(k)
        else:
            gruplar.append([k])
    return gruplar


def _anahtarlar(s: _Satir, bosluk: float) -> list[str]:
    return [anahtar(" ".join(w[2] for w in g)) for g in _gruplar(s, bosluk)]


def _tarihli(s: _Satir) -> bool:
    """A row that opens with a date (after a row number at most): a movement row. "Dönem: 01.03.2026 - ..." is not."""
    w = [k[2] for k in s.kelimeler[:3]]
    if w and _TARIH.fullmatch(w[0]):
        return True
    if len(w) >= 2 and w[0].isdigit() and len(w[0]) <= 6 and _TARIH.fullmatch(w[1]):
        return True
    return (len(w) == 3 and w[0].isdigit() and len(w[0]) <= 2 and w[2].isdigit() and len(w[2]) == 4
            and fold(w[1]).strip(".") in _AY_ADLARI)


def _parali(s: _Satir) -> bool:
    return any(_PARA.fullmatch(k[2]) for k in s.kelimeler)


def _bolgeler(satirlar: list[_Satir], bosluk: float) -> list[tuple[float, float]]:
    """The x-ranges the words of these rows occupy, merged when the gap is no wider than a gap inside a cell."""
    aralik = sorted((k[0], k[1]) for s in satirlar for k in s.kelimeler)
    out: list[list[float]] = []
    for a, b in aralik:
        if out and a - out[-1][1] <= bosluk:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [(a, b) for a, b in out]


def _bolge_no(k: tuple[float, float, str], bolgeler: list[tuple[float, float]]) -> int | None:
    """The column a word stood in: the one it overlaps most; None when it overlaps less than half of itself with any."""
    en_iyi, en_cok = None, 0.0
    for i, (a, b) in enumerate(bolgeler):
        ortak = min(b, k[1]) - max(a, k[0])
        if ortak > en_cok:
            en_iyi, en_cok = i, ortak
    return en_iyi if en_iyi is not None and en_cok >= 0.5 * (k[1] - k[0]) else None


def _hucreler(s: _Satir, bolgeler: list[tuple[float, float]]) -> list[str] | None:
    parcalar: list[list[str]] = [[] for _ in bolgeler]
    for k in s.kelimeler:
        i = _bolge_no(k, bolgeler)
        if i is None:
            return None
        parcalar[i].append(k[2])
    return [" ".join(p) for p in parcalar]


def _tablo_satirlari(sayfalar: list[list[list[Any]]], bilinen: set[str], aciklama: set[str]) -> tuple[list[list[str]], int] | None:
    """The rows of the statement table (identity rows, header, movement rows) and how many text rows between movements were
    not read; None when the pages hold no clean grid."""
    satirlar, h = _satirlar(sayfalar)
    if not satirlar or h <= 0:
        return None
    bosluk = max(4.0, 0.55 * h)
    sayfa0 = [i for i, s in enumerate(satirlar) if s.sayfa == 0]
    adaylar = [(sum(1 for a in _anahtarlar(satirlar[i], bosluk) if a in bilinen), -i) for i in sayfa0]
    puan, eksi = max(adaylar, default=(0, 0))
    bas = -eksi
    if puan < _MIN_BASLIK or not any(_tarihli(s) for s in satirlar[bas + 1:]):
        return None
    baslik = satirlar[bas]
    anahtarlar = [a for a in _anahtarlar(baslik, bosluk) if a]
    kapsam: list[_Satir] = []                 # the rows whose words DEFINE the columns: the header and the dated rows
    govde: list[tuple[_Satir, str]] = []      # (row, "baslik_tekrari" | "tarihli" | "parali" | "metin")
    for i, s in enumerate(satirlar):
        if s.sayfa == 0 and i <= bas:
            continue
        keys = [a for a in _anahtarlar(s, bosluk) if a]
        if keys == anahtarlar:
            govde.append((s, "baslik_tekrari"))
            kapsam.append(s)
        elif sum(1 for a in keys if a in bilinen) >= _MIN_BASLIK:
            return None                        # a second, different header: a second table is not read as this one
        elif _tarihli(s):
            govde.append((s, "tarihli"))
            kapsam.append(s)
        else:
            govde.append((s, "parali" if _parali(s) else "metin"))
    if not any(t == "tarihli" for _s, t in govde):
        return None
    bolgeler = _bolgeler([baslik, *kapsam], bosluk)
    # every header cell its own column: a column with two header cells is a boundary nobody can place
    baslik_hucre: list[str] = [""] * len(bolgeler)
    for g in _gruplar(baslik, bosluk):
        idx = {_bolge_no(k, bolgeler) for k in g}
        if len(idx) != 1 or None in idx:
            return None
        hucre_no = next(iter(idx))
        if hucre_no is None or baslik_hucre[hucre_no]:
            return None
        baslik_hucre[hucre_no] = " ".join(k[2] for k in g)
    aciklama_no = next((i for i, b in enumerate(baslik_hucre) if anahtar(b) in aciklama), None)
    ust = [" ".join(k[2] for k in s.kelimeler) for s in satirlar[:bas] if s.sayfa == 0][-_UST_SATIR:]
    out: list[list[str]] = [[t] for t in ust] + [baslik_hucre]
    atilan = 0
    onceki: _Satir | None = None
    aralik: dict[int, tuple[int, int]] = {}     # per page: the first and the last movement row (text between them is inside the table)
    for i, (s, t) in enumerate(govde):
        if t == "tarihli":
            aralik[s.sayfa] = (aralik.get(s.sayfa, (i, i))[0], i)
    for i, (s, tur) in enumerate(govde):
        if tur in ("tarihli", "baslik_tekrari", "parali"):
            hucre = _hucreler(s, bolgeler)
            if hucre is None:                  # a row with an amount that sits in no column: kept whole, held by the reader
                hucre = [""] * len(bolgeler)
                hucre[aciklama_no or 0] = s.metin
            out.append(hucre)
            onceki = s if tur != "baslik_tekrari" else None
            continue
        hucre = _hucreler(s, bolgeler)
        yakin = onceki is not None and onceki.sayfa == s.sayfa and s.y - onceki.y <= _DEVAM_ARALIK * h
        if (hucre is not None and aciklama_no is not None and yakin and out[-1][aciklama_no]
                and all(c == "" for j, c in enumerate(hucre) if j != aciklama_no)):
            out[-1][aciklama_no] += " " + hucre[aciklama_no]          # the wrapped end of the description above
            onceki = s
        elif metin_basligi(s.metin) is not None:
            # A line that names a currency or an IBAN ("Para Birimi: USD") says which account the rows below belong to: kept as the
            # one-cell title row an XLSX holds there, so a file that stacks accounts reads the same in both (hesap_gruplari).
            out.append([s.metin, *[""] * (len(bolgeler) - 1)])
            onceki = None
        elif s.sayfa in aralik and aralik[s.sayfa][0] < i < aralik[s.sayfa][1]:
            atilan += 1                        # text between two movements that is no description: said, not booked
    return out, atilan


def _bilinen() -> tuple[set[str], set[str]]:
    from app.services.ingest import schemas as S
    from app.services.ingest.recognize import _ESLER

    esler = _ESLER[S.BANKA_EKSTRESI]
    return set(esler), {k for k, v in esler.items() if v == "açıklama"}


def tablo_kur(sayfalar: list[list[list[Any]]]) -> tuple[Tablo, int] | None:
    """The statement table of these word positions (and the count of unread in-between text rows), or None: no clean grid."""
    from app.services.ingest import schemas as S
    from app.services.ingest.recognize import _eslestir

    bilinen, aciklama = _bilinen()
    okunan = _tablo_satirlari(sayfalar, bilinen, aciklama)
    if okunan is None:
        return None
    satirlar, atilan = okunan
    tablo = tabloyu_bul(satirlar, bilinen)
    if tablo is None or not tablo.satirlar or _eslestir(S.SEMA_BY_TUR[S.BANKA_EKSTRESI], tablo.basliklar).eksik:
        return None                            # not a complete statement table (an invoice's lines, a list): not read as one
    return tablo, atilan


def pdf_tablolari(file_path: str, ledger: Any) -> list[Tablo]:
    """[the PDF's statement table] read by position, or [] when the text path is to read the file. Says which in `ledger.pdf_yolu`."""
    from app.services.ocr_service import extract_text_from_pdf

    ledger.pdf_yolu = "metin"
    meta = extract_text_from_pdf(file_path).metadata or {}
    sayfalar = meta.get("pdf_kelimeler")
    if not sayfalar or any(not s for s in sayfalar):      # no words, or a page without a text layer: never a part of a table
        return []
    kuruldu = tablo_kur(sayfalar)
    if kuruldu is None:
        return []
    tablo, atilan = kuruldu
    ledger.pdf_yolu = "sutun"
    if atilan:
        ledger.notes.append(f"PDF'te hareketler arasında, açıklamanın devamı olmayan {atilan} metin satırı okunmadı.")
    return [tablo]
