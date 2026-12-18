"""CSV okuma/yazma: kodlama, ayraç, tırnak düzeni, satır sonları, boş satırlar ve BOM aynen korunur.

Her alanın tırnaklı olup olmadığı ve her kaydın satır sonu ayrı ayrı tutulur; hiçbir değişiklik yapılmazsa çıktı girdiyle
BAYT BAYT aynıdır (testle sabit).
"""
from __future__ import annotations

from dataclasses import dataclass

_MAX_ARAMA = 25


@dataclass
class Kayit:
    alanlar: list[str]
    tirnakli: list[bool]
    sonu: str = "\n"          # bu kaydın satır sonu ("" = dosyanın sonu, satır sonu yok)


@dataclass
class CsvDosya:
    kayitlar: list[Kayit]
    ayrac: str
    kodlama: str              # python codec adı (yazarken kullanılır)
    bom: bool
    kapanmayan_tirnak: bool = False


def kodlama_tani(veri: bytes) -> tuple[str, str, bool]:
    """(metin, python codec, BOM var mı). Ürünün okuyucusuyla AYNI sıra: UTF-16, UTF-8, Windows-1254, ISO-8859-9."""
    if veri[:2] in (b"\xff\xfe", b"\xfe\xff"):
        kodek = "utf-16-le" if veri[:2] == b"\xff\xfe" else "utf-16-be"
        try:
            return veri[2:].decode(kodek), kodek, True
        except UnicodeDecodeError:
            pass
    elif len(veri) >= 8 and veri[:200].count(b"\x00") * 3 >= len(veri[:200]):
        for enc in ("utf-16-le", "utf-16-be"):
            try:
                metin = veri.decode(enc)
            except UnicodeDecodeError:
                continue
            bas = metin[:200]
            if "\x00" not in metin and sum(c.isprintable() or c in "\r\n\t" for c in bas) >= len(bas) * 0.95:
                return metin, enc, False
    try:
        return veri.decode("utf-8-sig"), "utf-8", veri[:3] == b"\xef\xbb\xbf"
    except UnicodeDecodeError:
        pass
    try:
        return veri.decode("cp1254"), "cp1254", False
    except UnicodeDecodeError:
        return veri.decode("iso-8859-9"), "iso-8859-9", False


def _kayit_metinleri(metin: str, en_cok: int) -> list[str]:
    kayitlar: list[str] = []
    bas, tirnakta = 0, False
    for i, c in enumerate(metin):
        if c == '"':
            tirnakta = not tirnakta
        elif c in "\r\n" and not tirnakta:
            if metin[bas:i].strip():
                kayitlar.append(metin[bas:i])
                if len(kayitlar) >= en_cok:
                    return kayitlar
            bas = i + 1
    if tirnakta:
        return [s for s in metin.splitlines() if s.strip()][:en_cok]
    if metin[bas:].strip() and len(kayitlar) < en_cok:
        kayitlar.append(metin[bas:])
    return kayitlar


def _tirnak_disi_say(kayit: str, d: str) -> int:
    n, tirnakta = 0, False
    for c in kayit:
        if c == '"':
            tirnakta = not tirnakta
        elif c == d and not tirnakta:
            n += 1
    return n


def ayrac_bul(metin: str) -> str:
    """Ürünün okuyucusuyla aynı karar: ilk kayıtlarda en çok uyuşulan, sütun sayısıyla ağırlıklı ayraç."""
    satirlar = _kayit_metinleri(metin, _MAX_ARAMA)
    en_iyi, en_puan = ",", -1
    for d in (";", "\t", ",", "|"):
        sayilar = [c for c in (_tirnak_disi_say(s, d) for s in satirlar) if c]
        if not sayilar:
            continue
        mod = max(set(sayilar), key=sayilar.count)
        puan = sayilar.count(mod) * mod
        if puan > en_puan:
            en_iyi, en_puan = d, puan
    return en_iyi


def _ayrac_sec(metin: str) -> str:
    """Ürünün okuyucusunun seçtiği ayraç; ama o seçimle tablo başlığı bulunamıyor da başka bir ayraçla bulunuyorsa, ona göre.

    (Ürün okuyucusu da başlık bulunamazsa o dosyayı zaten tablo saymaz; burada amaç, ayraç yanlış seçildiğinde başlık ve tutar
    sütunlarının hiç tanınmayıp dosyanın yalnız genel maskelemeden geçmesini önlemektir.)"""
    varsayilan = ayrac_bul(metin)
    from .tablo import baslik_bul

    def puan(d: str) -> int:
        satirlar = [k.alanlar for k in _kayitlar(metin, d)[0]]
        h, roller = baslik_bul(satirlar)
        return 0 if h is None else sum(1 for r in roller if r != "diger")

    en_iyi, en_puan = varsayilan, puan(varsayilan)
    for d in (";", "\t", ",", "|"):
        if d != varsayilan and (p := puan(d)) > en_puan:
            en_iyi, en_puan = d, p
    return en_iyi


def _kayitlar(metin: str, d: str) -> tuple[list[Kayit], bool]:
    """Metni `d` ayracıyla kayıtlara böler: (kayıtlar, sonunda kapanmayan tırnak var mı)."""
    kayitlar: list[Kayit] = []
    alanlar: list[str] = []
    tirnakli: list[bool] = []
    cur: list[str] = []
    tirnak = False
    icinde = False
    i, n = 0, len(metin)

    def alan_bitir() -> None:
        nonlocal cur, tirnak
        alanlar.append("".join(cur))
        tirnakli.append(tirnak)
        cur, tirnak = [], False

    while i < n:
        c = metin[i]
        if icinde:
            if c == '"':
                if metin[i + 1: i + 2] == '"':
                    cur.append('"')
                    i += 2
                    continue
                icinde = False
                i += 1
                continue
            cur.append(c)
            i += 1
            continue
        if c == '"' and not cur and not tirnak:
            icinde = tirnak = True
            i += 1
            continue
        if c == d:
            alan_bitir()
            i += 1
            continue
        if c in "\r\n":
            son = "\r\n" if c == "\r" and metin[i + 1: i + 2] == "\n" else c
            alan_bitir()
            kayitlar.append(Kayit(list(alanlar), list(tirnakli), son))
            alanlar.clear()
            tirnakli.clear()
            i += len(son)
            continue
        cur.append(c)
        i += 1
    if cur or tirnak or alanlar or icinde:
        alan_bitir()
        kayitlar.append(Kayit(list(alanlar), list(tirnakli), ""))
    return kayitlar, icinde


def ayristir(veri: bytes) -> CsvDosya:
    metin, kodlama, bom = kodlama_tani(veri)
    d = _ayrac_sec(metin)
    kayitlar, kapanmayan = _kayitlar(metin, d)
    return CsvDosya(kayitlar, d, kodlama, bom, kapanmayan_tirnak=kapanmayan)


def yaz(dosya: CsvDosya) -> bytes:
    d = dosya.ayrac
    parcalar: list[str] = []
    for k in dosya.kayitlar:
        alanlar = []
        for a, t in zip(k.alanlar, k.tirnakli, strict=True):
            if t or d in a or "\n" in a or "\r" in a:
                alanlar.append('"' + a.replace('"', '""') + '"')
            else:
                alanlar.append(a)
        parcalar.append(d.join(alanlar) + k.sonu)
    metin = "".join(parcalar)
    veri = metin.encode(dosya.kodlama)
    if dosya.bom:
        veri = {"utf-8": b"\xef\xbb\xbf", "utf-16-le": b"\xff\xfe", "utf-16-be": b"\xfe\xff"}.get(dosya.kodlama, b"") + veri
    return veri
