"""Komut satırı: `python -m tools.ekstre_anonim girdi.csv -o cikti.csv`."""
from __future__ import annotations

import argparse
import random
import secrets
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

from . import csv_io, kontrol, ozet
from .metin import Maskeleyici, Rapor, Takma
from .tablo import donustur

DESTEKLENEN = {".csv": "csv", ".txt": "csv", ".xlsx": "xlsx", ".xlsm": "xlsx"}


class Reddedildi(Exception):
    """Dosya bu araçla işlenemez; ileti kişiye gösterilir."""


def _tur(yol: Path, veri_basi: bytes) -> str:
    uz = yol.suffix.lower()
    if veri_basi.startswith(b"%PDF") or uz == ".pdf":
        raise Reddedildi("PDF desteklenmez: PDF'te sütun yapısı yoktur ve metni güvenle maskelenemez. Bankanızın internet şubesinden "
                         "Excel (.xlsx) ya da CSV olarak indirin.")
    if veri_basi.startswith(b"\xd0\xcf\x11\xe0") or uz == ".xls":
        raise Reddedildi("Eski .xls biçimi desteklenmez. Excel'de açıp 'Farklı kaydet > Excel Çalışma Kitabı (.xlsx)' ile kaydedin, sonra onu verin.")
    if uz in (".sta", ".mt940", ".940"):
        raise Reddedildi("MT940 (.sta/.mt940) desteklenmez; yalnız CSV ve XLSX.")
    if veri_basi.startswith(b"PK\x03\x04"):
        return "xlsx"
    if uz in DESTEKLENEN:
        if DESTEKLENEN[uz] == "xlsx":
            raise Reddedildi("Dosya .xlsx uzantılı ama bir Excel çalışma kitabı değil.")
        return "csv"
    raise Reddedildi(f"'{uz or 'uzantısız'}' desteklenmez; yalnız .csv ve .xlsx.")


def _olcek(deger: str, rng: random.Random) -> Decimal:
    if deger.strip().lower() in ("rastgele", "random", ""):
        while True:
            f = Decimal(str(round(rng.uniform(0.55, 1.85), 4)))
            if abs(f - 1) >= Decimal("0.10"):
                return f
    try:
        f = Decimal(deger.replace(",", "."))
    except InvalidOperation:
        raise Reddedildi(f"--tutar-olcegi bir sayı olmalı: {deger!r}") from None
    if f <= 0:
        raise Reddedildi("--tutar-olcegi sıfırdan büyük olmalı.")
    return f


def calistir(girdi: Path, cikti: Path, *, olcek: str = "rastgele", gun: int = 0, tohum: str | None = None, koru: list[str] | None = None,
             ayrintili: bool = False) -> tuple[Rapor, str, int, str]:
    """Dosyayı dönüştürür ve çıktıyı yazar. Döner: (rapor, özet metni, satır sayısı, olcek yazısı)."""
    veri = girdi.read_bytes()
    tur = _tur(girdi, veri[:8])
    rng = random.Random(tohum) if tohum else random.SystemRandom()
    carpan = _olcek(olcek, rng)
    rapor = Rapor()
    m = Maskeleyici(Takma(tohum or secrets.token_hex(16)), rapor, carpan=carpan, gun=gun, koru=set(koru or []))
    satir = 0
    sonuclar: list[str] = []

    def tablo_notu(ad: str, s) -> str:
        if s.baslik_satiri is None:
            return f"  {ad}: tablo başlığı bulunamadı (genel maskeleme)"
        return (f"  {ad}: başlık satırı {s.baslik_satiri + 1}; sütun rolleri: {', '.join(r for r in s.roller if r != 'diger') or '-'}; "
                f"bakiye zinciri: {s.zincir} ({s.kalem_sayisi} kalem)")

    if tur == "csv":
        d = csv_io.ayristir(veri)
        if d.kapanmayan_tirnak:
            rapor.uyarilar.append("CSV'de kapanmayan tırnak var; son alan olduğu gibi tırnaklı yazıldı")
        sonuc = donustur([k.alanlar for k in d.kayitlar], m, "")
        for k, yeni in zip(d.kayitlar, sonuc.satirlar, strict=True):
            k.alanlar = [str(x) if x is not None else "" for x in yeni]
        satir = len(d.kayitlar)
        bicim = f"CSV (ayraç {d.ayrac!r}, kodlama {d.kodlama}{' + BOM' if d.bom else ''})"
        sonuclar.append(tablo_notu("tablo", sonuc))
        cikti.write_bytes(csv_io.yaz(d))
    else:
        from . import xlsx_io

        sayfalar = xlsx_io.isle(girdi, cikti, m)
        satir = sum(n for _, _, n in sayfalar)
        bicim = f"XLSX ({len(sayfalar)} sayfa)"
        for ad, s, _ in sayfalar:
            sonuclar.append(tablo_notu(ad, s))
    yazi = "uygulanmadı (1)" if carpan == 1 else ("rastgele çarpan uygulandı (gizli)" if olcek.strip().lower() in ("rastgele", "random", "") else f"{carpan}")
    metin = ozet.metin(rapor, satir=satir, bicim=bicim, olcek=yazi, kaydirma=gun, ayrintili=ayrintili, sonuclar=sonuclar)
    return rapor, metin, satir, yazi


def main(argv: list[str] | None = None) -> int:
    for akis in (sys.stdout, sys.stderr):
        try:
            akis.reconfigure(encoding="utf-8", errors="replace")   # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(prog="python -m tools.ekstre_anonim", description="Banka ekstresini yapısını koruyarak anonimleştirir (yerel, ağsız).")
    ap.add_argument("girdi", type=Path, help="ekstre dosyası (.csv ya da .xlsx)")
    ap.add_argument("-o", "--cikti", type=Path, help="yazılacak dosya (varsayılan: girdi.anonim.uzanti)")
    ap.add_argument("--tutar-olcegi", default="rastgele", help="tutar çarpanı; varsayılan: rastgele tek çarpan; 1 = tutarlar olduğu gibi")
    ap.add_argument("--gun-kaydir", type=int, default=0, help="tüm tarihleri bu kadar gün kaydır (varsayılan 0: kaydırma yok)")
    ap.add_argument("--tohum", help="sonucu yeniden üretilebilir yapar (aynı girdi + aynı tohum = aynı çıktı). Paylaşmayın.")
    ap.add_argument("--koru", action="append", default=[], metavar="SÖZCÜK", help="ad sayılmayıp AYNEN kalacak sözcük (birden çok kez verilebilir)")
    ap.add_argument("--ayrintili", action="store_true", help="şüpheli hücrelerin hepsini listele")
    ap.add_argument("--kontrol-yok", action="store_true", help="ürün okuyucusuyla karşılaştırmayı atla")
    ap.add_argument("--ustune-yaz", action="store_true", help="çıktı dosyası varsa üzerine yaz")
    a = ap.parse_args(argv)

    girdi = a.girdi
    if not girdi.is_file():
        print(f"Dosya yok: {girdi}", file=sys.stderr)
        return 2
    cikti = a.cikti or girdi.with_name(f"{girdi.stem}.anonim{girdi.suffix}")
    if cikti.resolve() == girdi.resolve():
        print("Çıktı girdinin üstüne yazılamaz.", file=sys.stderr)
        return 2
    if cikti.exists() and not a.ustune_yaz:
        print(f"{cikti} zaten var; üzerine yazmak için --ustune-yaz.", file=sys.stderr)
        return 2
    try:
        _rapor, metin, _satir, _yazi = calistir(girdi, cikti, olcek=a.tutar_olcegi, gun=a.gun_kaydir, tohum=a.tohum, koru=a.koru, ayrintili=a.ayrintili)
    except Reddedildi as e:
        print(f"Reddedildi: {e}", file=sys.stderr)
        return 2
    print(f"Yazıldı: {cikti}")
    print(metin)
    if a.kontrol_yok:
        print("Ürün okuyucusuyla karşılaştırma: ATLANDI (--kontrol-yok).")
        return 0
    try:
        olcek_bir = a.tutar_olcegi.strip() in ("1", "1.0", "1,0")
        g, c, fark = kontrol.karsilastir(girdi, cikti, olcek_bir=olcek_bir, gun=a.gun_kaydir)
    except kontrol.OkuyucuYok as e:
        print(f"Ürün okuyucusuyla karşılaştırma YAPILAMADI: {e}")
        return 0
    except Exception as e:     # okuyucu çöktü: bu da bir bulgudur, sessiz geçilmez
        print(f"Ürün okuyucusuyla karşılaştırma HATA verdi: {type(e).__name__}: {e}")
        return 3
    print(f"Ürün okuyucusu: girdi {g['kabul']} kabul / {g['bekleyen']} bekleyen, çıktı {c['kabul']} kabul / {c['bekleyen']} bekleyen; "
          f"bakiye kanıtı girdi {'var' if g['bakiye_kaniti'] else 'yok'}, çıktı {'var' if c['bakiye_kaniti'] else 'yok'}.")
    if fark:
        print("OKUYUCU FARKI VAR (çıktıyı paylaşmadan önce bakın):")
        for f in fark:
            print(f"  - {f}")
        return 3
    print("Okuyucu karşılaştırması: fark yok." + ("" if olcek_bir else " (tutar ölçeği 1 değil: tutar toplamları karşılaştırılmadı)"))
    return 0
