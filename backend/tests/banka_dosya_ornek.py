"""Sentetik banka dosyası üreteci: aynı beş hareket, farklı dosya biçimlerinde.

Hepsi KURGUSALDIR. Bir bankanın gerçek dışa aktarımı görülmedi; buradaki düzenler "genel şekil" varsayımlarıdır ve
hiçbiri bir bankanın adıyla anılmaz. Aynı hareketler her biçimde yazılır, böylece testler "biçim ne olursa olsun aynı
satırlar okunur" der.
"""
from __future__ import annotations

import csv
import io
from datetime import date
from decimal import Decimal
from typing import Any

ACILIS = Decimal("10000.00")
HESAP = "TR33 0006 1005 1978 6457 8413 26"
# (tarih, açıklama, işaretli tutar)
HAREKETLER: list[tuple[date, str, Decimal]] = [
    (date(2026, 2, 3), "HAVALE GELEN ÖZTÜRK İŞ ORTAKLIĞI", Decimal("12500.00")),
    (date(2026, 2, 4), "KİRA ÖDEMESİ ŞUBAT", Decimal("-7500.00")),
    (date(2026, 2, 5), "POS TAHSİLATI", Decimal("3480.50")),
    (date(2026, 2, 6), "FATURA ÖDEMESİ", Decimal("-1234.56")),
    (date(2026, 2, 9), "EFT GİDEN", Decimal("-250.00")),
]
KAPANIS = ACILIS + sum((h[2] for h in HAREKETLER), Decimal(0))
# Okunması BEKLENEN: (ISO tarih, kuruş, yön)
BEKLENEN = sorted((d.isoformat(), int(abs(t) * 100), "income" if t > 0 else "expense") for d, _, t in HAREKETLER)


def tr(d: Decimal) -> str:
    """1234.5 -> '1.234,50'."""
    s = f"{abs(d):,.2f}".replace(",", "x").replace(".", ",").replace("x", ".")
    return ("-" if d < 0 else "") + s


def en(d: Decimal) -> str:
    return f"{d:,.2f}"


def _bakiyeler() -> list[Decimal]:
    out, b = [], ACILIS
    for _, _, t in HAREKETLER:
        b += t
        out.append(b)
    return out


def satirlar(duzen: str = "borc_alacak", sayi: str = "tr", tarih: str = "nokta", *, kapanis: Decimal | None = None,
             para: str | None = "Hesap Para Birimi: TRY", ust: bool = True, alt: bool = True) -> list[list[Any]]:
    """Dosyanın satırları: üst bilgi, başlık, hareketler, alt bilgi. `duzen`: borc_alacak | isaretli | gosterge | giris_cikis."""
    f = tr if sayi == "tr" else en
    tarih_yaz = (lambda d: d.strftime("%d.%m.%Y")) if tarih == "nokta" else (lambda d: d.isoformat())
    acilis_et, kapanis_et = ("Açılış Bakiyesi", "Kapanış Bakiyesi") if sayi == "tr" else ("Opening Balance", "Closing Balance")
    rows: list[list[Any]] = []
    if ust:
        rows += [["Hesap Sahibi: ÖRNEK TİCARET LTD. ŞTİ."], [f"IBAN: {HESAP}"]]
        if para:
            rows.append([para])
        rows += [["Dönem: 01.02.2026 - 28.02.2026"], [f"{acilis_et}: {f(ACILIS)}"], []]
    bak = _bakiyeler()
    if duzen == "borc_alacak":
        rows.append(["İşlem Tarihi", "Açıklama", "Borç", "Alacak", "Bakiye"])
        rows += [[tarih_yaz(d), a, f(-t) if t < 0 else "", f(t) if t > 0 else "", f(b)] for (d, a, t), b in zip(HAREKETLER, bak, strict=True)]
    elif duzen == "isaretli":
        rows.append(["Tarih", "İşlem Açıklaması", "İşlem Tutarı", "Bakiye"])
        rows += [[tarih_yaz(d), a, f(t), f(b)] for (d, a, t), b in zip(HAREKETLER, bak, strict=True)]
    elif duzen == "gosterge":
        rows.append(["Tarih", "Açıklama", "Tutar", "B/A", "Bakiye"])
        rows += [[tarih_yaz(d), a, f(abs(t)), "B" if t < 0 else "A", f(b)] for (d, a, t), b in zip(HAREKETLER, bak, strict=True)]
    elif duzen == "giris_cikis":
        rows.append(["Tarih", "Açıklama", "Giriş", "Çıkış"])
        rows += [[tarih_yaz(d), a, f(t) if t > 0 else "", f(-t) if t < 0 else ""] for d, a, t in HAREKETLER]
    else:
        raise ValueError(duzen)
    if alt:
        rows += [["TOPLAM"], [f"{kapanis_et}: {f(KAPANIS if kapanis is None else kapanis)}"]]
    return rows


def ingilizce(**kw: Any) -> list[list[Any]]:
    """İngilizce başlıklı, ISO tarihli, 1,234.56 sayılı işaretli düzen."""
    rows = satirlar("isaretli", "en", "iso", para="Account Currency: TRY", **kw)
    for r in rows:
        if r[:1] == ["Tarih"]:
            r[:] = ["Date", "Description", "Amount", "Balance"]
    return rows


def xlsx(rows: list[list[Any]], sayfa: str = "Hesap Hareketleri") -> bytes:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = sayfa
    for r in rows:
        ws.append(r or [None])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def metin(rows: list[list[Any]], ayirici: str = ";") -> str:
    out = io.StringIO()
    csv.writer(out, delimiter=ayirici, lineterminator="\r\n").writerows(rows)
    return out.getvalue()


def csv_bytes(rows: list[list[Any]], kodlama: str = "cp1254", ayirici: str = ";") -> bytes:
    return metin(rows, ayirici).encode(kodlama)


def html_xls(rows: list[list[Any]]) -> bytes:
    from html import escape

    govde = "".join("<tr>" + "".join(f"<td>{escape(str(c))}</td>" for c in r) + "</tr>" for r in rows)
    return f"<html><head><meta charset=\"windows-1254\"></head><body><table>{govde}</table></body></html>".encode("cp1254")


def xls_yaz(rows: list[list[Any]]) -> bytes:
    """Eski Excel (BIFF8) dosyası. YALNIZ fixture üretecinde kullanılır (xlwt gerekir); testler üretilmiş dosyayı okur."""
    import xlwt

    wb = xlwt.Workbook(encoding="utf-8")
    ws = wb.add_sheet("Hesap Hareketleri")
    for i, r in enumerate(rows):
        for j, c in enumerate(r):
            ws.write(i, j, c)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
