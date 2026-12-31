"""Gösterim için uydurma banka ekstreleri: şablonların tarihlerini verilen güne göre kaydırır.

Kullanım (depo klasöründen):
    py -3.12 scripts\\pilot\\demo_ekstre_uret.py --referans 2026-12-28

`--referans` gösterim günüdür ve ZORUNLUDUR: betik saati hiç okumaz, aynı tarih hep aynı baytları verir.
Her dosyanın son hareketi referans tarihten bir gün öncedir; satır araları, tutarlar ve bakiyeler şablondaki gibidir
(şablonlarda haftanın yedi gününde de hareket vardır, bu yüzden kaydırma hafta sonunu ayrıca ayıklamaz).

Şirket, karşı taraf ve hesap adları uydurmadır; IBAN'lar `TR00` sağlama hanesiyle yazılıdır, yani geçersizdir.
Yalnız standart kütüphane kullanır.
"""
from __future__ import annotations

import argparse
import re
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

SABLON = Path(__file__).resolve().parent / "demo_sablon"
DEPO = Path(__file__).resolve().parents[2]
VARSAYILAN_CIKTI = DEPO / "pilot-demo-ekstre"

_TARIH = re.compile(r"\d{2}\.\d{2}\.\d{4}")


def _gun(metin: str) -> date:
    gun, ay, yil = metin.split(".")
    return date(int(yil), int(ay), int(gun))


def _kurus(metin: str) -> int:
    """'12.345,67' → 1234567; boş hücre 0."""
    return int(metin.replace(".", "").replace(",", "")) if metin else 0


def tr_para(kurus: int) -> str:
    tam, kes = divmod(abs(kurus), 100)
    return ("-" if kurus < 0 else "") + f"{tam:,}".replace(",", ".") + f",{kes:02d}"


def _satirlar(metin: str) -> list[list[str]]:
    """Hareket satırları: [tarih, açıklama, borç, alacak, bakiye]."""
    return [s.split(";") for s in metin.splitlines() if _TARIH.match(s)]


def ozet(metin: str) -> dict[str, object]:
    """Dosyanın kendi içindeki rakamları; bakiye zinciri tutmuyorsa hata verir."""
    satirlar = _satirlar(metin)
    ilk = satirlar[0]
    acilis = _kurus(ilk[4]) + _kurus(ilk[2]) - _kurus(ilk[3])
    bakiye = acilis
    for tarih, _, borc, alacak, yazan in satirlar:
        bakiye += _kurus(alacak) - _kurus(borc)
        if bakiye != _kurus(yazan):
            raise ValueError(f"bakiye tutmuyor: {tarih} beklenen {tr_para(bakiye)}, yazan {yazan}")
    return {
        "satir": len(satirlar), "ilk": _gun(ilk[0]), "son": _gun(satirlar[-1][0]),
        "acilis": acilis, "kapanis": bakiye,
    }


def _kaydir(metin: str, referans: date) -> str:
    fark = referans - timedelta(days=1) - _gun(_satirlar(metin)[-1][0])
    # "Donem: ilk - son" başlığı da hareketlerle aynı gün sayısı kadar kayar.
    return _TARIH.sub(lambda m: (_gun(m.group()) + fark).strftime("%d.%m.%Y"), metin)


def uret(referans: date) -> dict[str, str]:
    """{dosya adı: içerik}."""
    return {y.name: _kaydir(y.read_bytes().decode("utf-8"), referans) for y in sorted(SABLON.glob("*.csv"))}


def guvenli_klasor(yol: Path) -> Path:
    """Çıktı klasörünün tam yolu; depo, ev ya da geçici klasör dışındaysa hata verir."""
    tam = yol.expanduser().resolve()
    if not any(tam.is_relative_to(kok) for kok in (DEPO, Path.home().resolve(), Path(tempfile.gettempdir()).resolve())):
        raise ValueError(f"çıktı klasörü depo, ev ya da geçici klasörün altında olmalı: {tam}")
    return tam


def yaz(klasor: Path, referans: date) -> list[Path]:
    klasor = guvenli_klasor(klasor)
    klasor.mkdir(parents=True, exist_ok=True)
    yollar = []
    for ad, icerik in uret(referans).items():
        yol = klasor / Path(ad).name
        yol.write_bytes(icerik.encode("utf-8"))
        yollar.append(yol)
    return yollar


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Gösterim için uydurma banka ekstreleri")
    ap.add_argument("--referans", type=date.fromisoformat, required=True, help="gösterim günü, YYYY-AA-GG")
    ap.add_argument("--cikti", type=Path, default=VARSAYILAN_CIKTI, help="yazılacak klasör")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        cikti = guvenli_klasor(args.cikti)
    except ValueError as hata:
        ap.error(str(hata))
    yollar = yaz(cikti, args.referans)
    if cikti == VARSAYILAN_CIKTI:  # üretilen dosyalar depoya girmesin
        (cikti / ".gitignore").write_bytes(b"*\n")
    print(f"Klasör: {cikti}")
    for yol in yollar:
        o = ozet(yol.read_bytes().decode("utf-8"))
        print(
            f"{yol.name}: {o['satir']} satır, {o['ilk']:%d.%m.%Y} - {o['son']:%d.%m.%Y}, "
            f"açılış {tr_para(o['acilis'])} TL, kapanış {tr_para(o['kapanis'])} TL"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
