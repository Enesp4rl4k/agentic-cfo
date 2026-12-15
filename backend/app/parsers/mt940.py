"""MT940 (SWIFT customer statement) as text: statements, balances, movements. No library, no pipeline.

Written against the published SWIFT field definitions as the author knows them; NOT tested against a real bank
export (none was available). What the parser accepts is exactly what is listed here, and what it does not
understand is kept, never dropped:

  :20:   transaction reference                      :61:  statement line (see `_STATEMENT_LINE`)
  :21:   related reference                           :62F: / :62M:  closing balance (final / intermediate)
  :25:   account identification                      :64:  closing available balance
  :28C:  statement number / sequence                 :65:  forward available balance (may repeat)
  :60F: / :60M:  opening balance (final / intermediate)
  :86:   information to the account owner: free text of up to 6 lines, or the structured form `NNN?00...?20...?32...`
         (sub-fields ?20-?29 are the purpose lines, ?32 / ?33 the counterparty name); the raw text is always kept.

Debit / credit marks of :61: and the balances (account owner's point of view): C credit = money in, D debit = money out,
RC reversal of a credit = money out, RD reversal of a debit = money in. Amounts use the comma as the decimal sign and
have no thousands separator. Dates are YYMMDD (value date) and MMDD (entry date): the century of a two-digit year is
2000 + YY (stated in the preview), and the entry date takes the value date's year unless that puts it more than six months
away (a statement that crosses New Year). A message may be wrapped in SWIFT blocks (`{1:..}{4: .. -}`); a file may hold
several statements, one per `:20:`, in different accounts and currencies. A field this parser does not know is kept
(`Mt940Ekstre.bilinmeyen`, or on the movement it follows).

The reconciliation (`Mt940Ekstre.mutabakat`) is opening + movements = closing, per statement, in Decimal; a difference is
reported with its size, never corrected.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation

MAX_STATEMENTS = 500

_TAG = re.compile(r"^:(\d{2}[A-Z]?):(.*)$")
_BALANCE = re.compile(r"^([DC])(\d{6})([A-Z]{3})(\d+(?:,\d*)?)$")
# value date, optional entry date, mark, optional funds code, amount, N/F/S + 3-char type code, then the references.
_STATEMENT_LINE = re.compile(
    r"^(?P<valor>\d{6})(?P<giris>\d{4})?(?P<isaret>RC|RD|D|C)(?P<fon>[A-Z])?(?P<tutar>\d+(?:,\d*)?)"
    r"(?P<tur>[NFS][A-Z0-9]{3})(?P<ref>.*)$",
)
_STRUCTURED = re.compile(r"^(\d{3})\?(\d{2})")
_SUBFIELD = re.compile(r"\?(\d{2})")
_OUT = {"D", "RC"}
KNOWN_TAGS = frozenset({"20", "21", "25", "28C", "60F", "60M", "61", "62F", "62M", "64", "65", "86"})


@dataclass
class Uyari:
    kod: str
    mesaj: str
    satir: int = 0


@dataclass
class Bakiye:
    isaret: str                      # "C" | "D"
    tarih: date | None
    para: str
    tutar: Decimal                   # unsigned, as written
    ara: bool = False                # :60M: / :62M:

    @property
    def isaretli(self) -> Decimal:
        return -self.tutar if self.isaret == "D" else self.tutar


@dataclass
class Hareket:
    satir: int
    ham_61: str
    isaret: str = ""                 # D | C | RD | RC ("" when the line could not be read)
    valor: date | None = None
    giris_tarihi: date | None = None
    tutar: Decimal | None = None
    tutar_metni: str = ""
    tur_kodu: str = ""
    musteri_ref: str = ""
    banka_ref: str = ""
    ek_detay: str = ""               # the 34x line some banks add under :61:
    ham_86: str = ""
    aciklama: str = ""
    alt_alanlar: dict[str, str] = field(default_factory=dict)
    ek_alanlar: list[str] = field(default_factory=list)   # unknown tags that followed this line, as ":NN:text"
    okunamadi: bool = False

    @property
    def para_cikisi(self) -> bool:
        return self.isaret in _OUT

    @property
    def isaretli(self) -> Decimal | None:
        if self.tutar is None or not self.isaret:
            return None
        return -self.tutar if self.para_cikisi else self.tutar


@dataclass
class Ekstre:
    referans: str = ""
    iliski: str = ""
    hesap: str = ""
    sira: str = ""
    acilis: Bakiye | None = None
    kapanis: Bakiye | None = None
    kullanilabilir: list[Bakiye] = field(default_factory=list)
    hareketler: list[Hareket] = field(default_factory=list)
    bilinmeyen: list[str] = field(default_factory=list)
    bilgi: list[str] = field(default_factory=list)       # :86: that belongs to no movement
    para: str = ""

    def mutabakat(self) -> dict[str, object]:
        """Opening + movements = closing. `durum`: tutuyor | tutmuyor | hesaplanamadi (with `neden`)."""
        base: dict[str, object] = {"hesap": self.hesap, "para": self.para, "ekstre": self.referans, "sira": self.sira}
        if self.acilis is None or self.kapanis is None:
            return {**base, "durum": "hesaplanamadi", "neden": "acilis_veya_kapanis_bakiyesi_yok"}
        okunmayan = [h for h in self.hareketler if h.isaretli is None]
        if okunmayan:
            # Which lines of the file, so the person can open them: the statement is NOT lost, only its check is not computed.
            return {**base, "durum": "hesaplanamadi", "neden": "okunamayan_hareket", "okunamayan": len(okunmayan),
                    "satirlar": [h.satir for h in okunmayan][:25]}
        if self.acilis.para != self.kapanis.para:
            return {**base, "durum": "hesaplanamadi", "neden": "acilis_ve_kapanis_para_birimi_farkli"}
        hareket = sum((h.isaretli or Decimal(0) for h in self.hareketler), Decimal(0))
        fark = self.kapanis.isaretli - (self.acilis.isaretli + hareket)
        return {
            **base, "para": self.acilis.para, "acilis": str(self.acilis.isaretli), "hareket_toplami": str(hareket),
            "kapanis": str(self.kapanis.isaretli), "fark": str(fark),
            "beklenen_kapanis": str(self.acilis.isaretli + hareket), "durum": "tutuyor" if fark == 0 else "tutmuyor",
        }


@dataclass
class Dosya:
    ekstreler: list[Ekstre] = field(default_factory=list)
    uyarilar: list[Uyari] = field(default_factory=list)

    @property
    def hareket_sayisi(self) -> int:
        return sum(len(e.hareketler) for e in self.ekstreler)


def _tutar(metin: str) -> Decimal | None:
    """"1234,56" -> Decimal("1234.56"); "1234," is 1234; anything else None."""
    t = metin.strip()
    if not re.fullmatch(r"\d+(?:,\d*)?", t):
        return None
    try:
        return Decimal(t.replace(",", "."))
    except InvalidOperation:
        return None


def _tarih(yymmdd: str) -> date | None:
    try:
        return date(2000 + int(yymmdd[:2]), int(yymmdd[2:4]), int(yymmdd[4:6]))
    except ValueError:
        return None


def _giris_tarihi(mmdd: str | None, valor: date | None) -> date | None:
    """Entry date: MMDD in the value date's year, moved a year when that is more than six months from the value date."""
    if not mmdd or valor is None:
        return None
    month, day = int(mmdd[:2]), int(mmdd[2:])
    for year in (valor.year, valor.year - 1, valor.year + 1):
        try:
            candidate = date(year, month, day)
        except ValueError:
            continue
        if abs((candidate - valor).days) <= 183:
            return candidate
    return None


def _blok_sonu(metin: str, bas: int) -> int:
    """Index just past the SWIFT block (`{1:...}`, one nesting level allowed) that starts at `bas`, or -1 when it is not closed.
    One left-to-right scan that gives up at the second nesting level: no regex backtracking over uploaded text."""
    derinlik = 0
    for i in range(bas, len(metin)):
        c = metin[i]
        if c == "{":
            derinlik += 1
            if derinlik > 2:
                return -1
        elif c == "}":
            derinlik -= 1
            if derinlik == 0:
                return i + 1
    return -1


def _swift_bloklari_sil(metin: str) -> str:
    """The text without its `{1:..}{2:..}{3:..}{5:..}` wrapper blocks (block 4, the message, is kept)."""
    parcalar: list[str] = []
    konum = 0
    bas = metin.find("{")
    while bas >= 0:
        son = _blok_sonu(metin, bas) if metin[bas + 1:bas + 3] in ("1:", "2:", "3:", "5:") else -1
        if son < 0:
            bas = metin.find("{", bas + 1)
            continue
        parcalar.append(metin[konum:bas])
        konum = son
        bas = metin.find("{", son)
    parcalar.append(metin[konum:])
    return "".join(parcalar)


def alanlar(metin: str) -> list[tuple[int, str, str]]:
    """The message as (line number, tag, text): a line that is not `:NN[A]:` continues the field above it.

    SWIFT block wrappers (`{1:..}{2:..}{3:..}`, `{4:` and the closing `-}`, `{5:..}`) and the `-` line that ends a message
    are not fields: the end of a message is tag "-".
    """
    if "{" in metin:
        metin = _swift_bloklari_sil(metin).replace("{4:", "\n").replace("-}", "\n-\n")
    out: list[tuple[int, str, str]] = []
    for n, line in enumerate(metin.splitlines(), start=1):
        stripped = line.strip()
        if stripped == "-":
            out.append((n, "-", ""))
        elif m := _TAG.match(stripped):
            out.append((n, m.group(1), m.group(2)))
        elif out and stripped and out[-1][1] != "-":
            ln, tag, text = out[-1]
            out[-1] = (ln, tag, f"{text}\n{stripped}")
    return out


def _bakiye(tag: str, text: str, uyari: list[Uyari], satir: int) -> Bakiye | None:
    m = _BALANCE.match(text.strip())
    tutar = _tutar(m.group(4)) if m else None
    if not m or tutar is None:
        uyari.append(Uyari("bakiye_okunamadi", f":{tag}: bakiye alanı okunamadı: {text.strip()[:60]}", satir))
        return None
    return Bakiye(m.group(1), _tarih(m.group(2)), m.group(3), tutar, ara=tag.endswith("M"))


def _alt_alanlar(metin: str) -> tuple[str, dict[str, str]]:
    """(description, sub-fields) of a :86: field. Unstructured text is joined by single spaces."""
    duz = metin.replace("\n", "")
    if not _STRUCTURED.match(duz):
        return " ".join(metin.split()), {}
    parcalar = _SUBFIELD.split(duz)
    alt: dict[str, str] = {}
    for kod, deger in zip(parcalar[1::2], parcalar[2::2], strict=False):
        alt[kod] = alt.get(kod, "") + deger.strip()
    amac = " ".join(alt[k] for k in sorted(alt) if "20" <= k <= "29" and alt[k])
    isim = " ".join(alt[k] for k in ("32", "33") if alt.get(k))
    return " ".join(x for x in (amac, isim) if x) or " ".join(metin.split()), alt


def _hareket(satir: int, text: str, uyari: list[Uyari]) -> Hareket:
    govde, _, ek = text.partition("\n")
    h = Hareket(satir=satir, ham_61=text, ek_detay=" ".join(ek.split()))
    m = _STATEMENT_LINE.match(govde.strip())
    if not m:
        h.okunamadi = True
        uyari.append(Uyari("satir_okunamadi", f":61: satırı okunamadı: {govde.strip()[:60]}", satir))
        return h
    h.valor = _tarih(m.group("valor"))
    h.giris_tarihi = _giris_tarihi(m.group("giris"), h.valor)
    h.isaret, h.tutar_metni, h.tur_kodu = m.group("isaret"), m.group("tutar"), m.group("tur")
    h.tutar = _tutar(h.tutar_metni)
    ref, _, banka = m.group("ref").partition("//")
    h.musteri_ref, h.banka_ref = ref.strip(), banka.strip()
    if h.valor is None:
        h.okunamadi = True
        uyari.append(Uyari("tarih_okunamadi", f":61: değer tarihi geçerli bir tarih değil: {m.group('valor')}", satir))
    if h.tutar is None:
        h.okunamadi = True
        uyari.append(Uyari("tutar_okunamadi", f":61: tutarı okunamadı: {m.group('tutar')}", satir))
    return h


def _hesap(text: str) -> str:
    return " ".join(text.split())


def _86_isle(ekstre: Ekstre, text: str) -> None:
    if ekstre.hareketler and not ekstre.kapanis and not ekstre.hareketler[-1].ham_86:
        h = ekstre.hareketler[-1]
        h.ham_86 = text
        h.aciklama, h.alt_alanlar = _alt_alanlar(text)
    else:
        ekstre.bilgi.append(" ".join(text.split()))


def _bilinmeyen_isle(ekstre: Ekstre, satir: int, tag: str, text: str, uyari: list[Uyari]) -> None:
    satir_metni = f":{tag}:{text}".replace("\n", " ")
    (ekstre.hareketler[-1].ek_alanlar if ekstre.hareketler and not ekstre.kapanis else ekstre.bilinmeyen).append(satir_metni)
    uyari.append(Uyari("bilinmeyen_alan", f":{tag}: alanı tanınmadı, olduğu gibi saklandı", satir))


def _isle(ekstre: Ekstre, satir: int, tag: str, text: str, uyari: list[Uyari]) -> None:
    if tag in ("20", "21", "25", "28C"):
        _kimlik_isle(ekstre, tag, text)
    elif tag in ("60F", "60M"):
        ekstre.acilis = _bakiye(tag, text, uyari, satir)
    elif tag in ("62F", "62M"):
        ekstre.kapanis = _bakiye(tag, text, uyari, satir)
    elif tag in ("64", "65"):
        if (b := _bakiye(tag, text, uyari, satir)) is not None:
            ekstre.kullanilabilir.append(b)
    elif tag == "61":
        ekstre.hareketler.append(_hareket(satir, text, uyari))
    elif tag == "86":
        _86_isle(ekstre, text)
    else:
        _bilinmeyen_isle(ekstre, satir, tag, text, uyari)


def _kimlik_isle(ekstre: Ekstre, tag: str, text: str) -> None:
    if tag == "20":
        ekstre.referans = text.strip()
    elif tag == "21":
        ekstre.iliski = text.strip()
    elif tag == "25":
        ekstre.hesap = _hesap(text)
    else:
        ekstre.sira = text.strip()


def _para_birimlerini_yaz(out: Dosya) -> None:
    for e in out.ekstreler:
        bakiye = e.acilis or e.kapanis
        e.para = bakiye.para if bakiye is not None else ""
        if not e.para:
            out.uyarilar.append(Uyari("para_birimi_yok", f"{e.referans or e.hesap or 'ekstre'}: para birimi bakiye alanlarından okunamadı"))


def ayristir(metin: str) -> Dosya:
    """Every statement of `metin`. Never raises: a field that cannot be read is a `Uyari` and an unreadable `Hareket`."""
    out = Dosya()
    ekstre: Ekstre | None = None
    for satir, tag, text in alanlar(metin):
        if tag == "-":
            ekstre = None
            continue
        if tag == "20" or ekstre is None:
            if len(out.ekstreler) >= MAX_STATEMENTS:
                out.uyarilar.append(Uyari("cok_ekstre", f"{MAX_STATEMENTS} ekstreden fazlası okunmadı", satir))
                break
            ekstre = Ekstre()
            out.ekstreler.append(ekstre)
            if tag != "20":
                out.uyarilar.append(Uyari("baslangic_yok", ":20: alanı olmadan başlayan bölüm okundu", satir))
        _isle(ekstre, satir, tag, text, out.uyarilar)
    _para_birimlerini_yaz(out)
    return out


def mt940_mi(metin: str) -> bool:
    """Whether the text is a customer statement: a `:20:` field and either an opening balance or a statement line."""
    return bool(re.search(r"(?m)^(?:\{4:)?:20:", metin) and re.search(r"(?m)^:(?:60[FM]|61):", metin))
