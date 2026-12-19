"""Çift tıkla başlatıcı: `Ekstreyi-Anonimlestir.cmd` bunu çalıştırır. Teknik bilgi gerektirmez.

Akış: dosya (sürükle-bırak ya da pencereden seç) -> tek soru (tutarlar değişsin mi?) -> kaynağın yanına `<ad>-anonim.<uzantı>`
-> sade özet. Kaynak dosyaya asla yazılmaz; var olan çıktının üzerine sormadan yazılmaz. Ağa hiç çıkmaz, hiçbir şey indirmez.
Çekirdek (`isle`) pencere açmaz; testler onu doğrudan çağırır.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

if __package__ in (None, ""):          # .cmd dosyası bu dosyayı doğrudan çalıştırır: depo kökünü yola ekle
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.ekstre_anonim import cli
from tools.ekstre_anonim.cli import Reddedildi

PDF_ILETI = "PDF okunamaz; bankanızdan Excel ya da CSV indirin."
SORU = ("Tutarlar da değiştirilsin mi?\n"
        "  [E] Evet  (daha gizli; rakamlar gerçek değildir)\n"
        "  [H] Hayır (rakamlar aynı kalır; adlar ve hesap numaraları yine değişir)")
_EVET = {"e", "evet"}
_HAYIR = {"h", "hayir", "hayır"}


@dataclass
class Sonuc:
    cikti: Path | None
    satir: int = 0
    degisen: dict[str, int] | None = None
    supheli: int = 0
    tutar_degisti: bool = True
    ileti: str = ""          # hata ya da atlama iletisi; boşsa başarılı


_SAYAC_ADLARI = (("ad_sozcugu", "ad/sözcük"), ("iban", "IBAN"), ("eposta", "e-posta"), ("telefon", "telefon"),
                 ("kart", "kart numarası"), ("referans", "referans/dekont numarası"), ("rakam_dizisi", "uzun rakam dizisi"),
                 ("baslik_alani", "başlık bölümü alanı"))


def cikti_yolu(girdi: Path) -> Path:
    return girdi.with_name(f"{girdi.stem}-anonim{girdi.suffix}")


def tutar_secimi(cevap: str) -> bool | None:
    """E -> True (tutarlar değişir), H -> False (aynı kalır), anlaşılmazsa None."""
    c = cevap.strip().lower()
    if c in _EVET:
        return True
    if c in _HAYIR:
        return False
    return None


def isle(girdi: Path, tutar_degissin: bool, ustune_yaz: Callable[[Path], bool] = lambda _p: False) -> Sonuc:
    """Tek dosyayı işler. Kaynağa yazmaz; var olan çıktıyı yalnız `ustune_yaz(yol)` True derse ezer."""
    girdi = Path(girdi)
    if not girdi.is_file():
        return Sonuc(None, ileti=f"Dosya bulunamadı: {girdi}")
    veri_basi = b""
    try:
        with girdi.open("rb") as f:
            veri_basi = f.read(8)
    except OSError as e:
        return Sonuc(None, ileti=f"Dosya okunamadı: {e}")
    if girdi.suffix.lower() == ".pdf" or veri_basi.startswith(b"%PDF"):
        return Sonuc(None, ileti=PDF_ILETI)
    cikti = cikti_yolu(girdi)
    if cikti.resolve() == girdi.resolve():
        return Sonuc(None, ileti="Bu dosya zaten anonimleştirilmiş görünüyor (adı '-anonim' ile bitiyor ve çıktı kendisi olurdu).")
    if cikti.exists() and not ustune_yaz(cikti):
        return Sonuc(None, ileti=f"{cikti.name} zaten var; üzerine yazılmadı.")
    try:
        rapor, _metin, satir, _yazi = cli.calistir(girdi, cikti, olcek="rastgele" if tutar_degissin else "1")
    except Reddedildi as e:
        return Sonuc(None, ileti=str(e))
    except ImportError as e:
        if "openpyxl" in str(e):
            return Sonuc(None, ileti="Excel dosyalarını okumak için 'openpyxl' gerekli ve bu bilgisayarda yok. "
                                     "Bankanızdan CSV indirmeyi deneyin ya da yardım isteyin; hiçbir şey kendiliğinden kurulmaz.")
        raise
    except Exception as e:   # beklenmeyen bozuk dosya: kişiye sade ileti, yarım çıktıyı bırakma
        cikti.unlink(missing_ok=True)
        return Sonuc(None, ileti=f"Bu dosya işlenemedi ({type(e).__name__}). Dosyayı bankadan yeniden indirip deneyin.")
    return Sonuc(cikti, satir, {k: rapor.sayac.get(k, 0) for k, _ in _SAYAC_ADLARI}, len(rapor.supheli), tutar_degissin)


def ozet_yaz(girdi: Path, s: Sonuc, yaz: Callable[[str], None] = print) -> None:
    if s.cikti is None:
        yaz(f"\n{girdi.name}: işlenemedi.\n  {s.ileti}")
        return
    yaz(f"\nTamam: {girdi.name}  ({s.satir} satır)")
    parcalar = [f"{n} {ad}" for k, ad in _SAYAC_ADLARI if (n := (s.degisen or {}).get(k, 0))]
    yaz("  Değiştirilenler: " + (", ".join(parcalar) if parcalar else "değişecek bir şey bulunamadı"))
    if s.tutar_degisti:
        yaz("  Tutarlar: gizli bir katsayıyla değiştirildi. Rakamlar gerçek değildir; bankadaki bakiyeyle karşılaştırmayın.")
    else:
        yaz("  Tutarlar: aynı kaldı (bakiye bankadakiyle karşılaştırılabilir). Adlar, IBAN ve numaralar değişti.")
    if s.supheli:
        yaz(f"  DİKKAT: {s.supheli} hücre şüpheli; dosyada bu hücrelere özellikle bakın.")
    yaz(f"  Yeni dosya: {s.cikti}")
    yaz("  GÖNDERMEDEN ÖNCE bu yeni dosyayı açıp bakın: tanıdığınız bir ad, firma ya da numara kalmış mı? Yalnız bu yeni dosyayı gönderin.")


def dosya_sec_tk() -> list[str] | None:
    """Standart Windows dosya penceresi (Python ile gelen tkinter). Kurulu değilse None."""
    try:
        import tkinter
        from tkinter import filedialog
    except ImportError:
        return None
    kok = tkinter.Tk()
    kok.withdraw()
    kok.attributes("-topmost", True)
    try:
        secilen = filedialog.askopenfilenames(title="Banka ekstresini seçin", filetypes=[("Ekstre (Excel ya da CSV)", "*.xlsx *.xlsm *.csv *.txt"), ("Tüm dosyalar", "*.*")])
    finally:
        kok.destroy()
    return list(secilen)


def dosya_sec_powershell() -> list[str] | None:
    """tkinter yoksa Windows'ta hazır gelen PowerShell penceresi."""
    kod = ("Add-Type -AssemblyName System.Windows.Forms; $d = New-Object System.Windows.Forms.OpenFileDialog; "
           "$d.Title = 'Banka ekstresini secin'; $d.Filter = 'Ekstre (*.xlsx;*.xlsm;*.csv;*.txt)|*.xlsx;*.xlsm;*.csv;*.txt|Tum dosyalar|*.*'; "
           "if ($d.ShowDialog() -eq 'OK') { [Console]::OutputEncoding = [Text.Encoding]::UTF8; $d.FileName }")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", kod], capture_output=True, timeout=600, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    return [r.stdout.decode("utf-8", "replace").strip()] if r.stdout.strip() else []


def dosya_sec() -> list[str]:
    for deneme in (dosya_sec_tk, dosya_sec_powershell):
        secilen = deneme()
        if secilen is not None:
            return secilen
    yol = input("Ekstre dosyasının yolunu yazın (ya da dosyayı bu pencereye sürükleyip Enter'a basın): ").strip().strip('"')
    return [yol] if yol else []


def main(argv: list[str] | None = None, *, girdi_fn: Callable[[str], str] = input, yaz: Callable[[str], None] = print) -> int:
    for akis in (sys.stdout, sys.stderr):
        try:
            akis.reconfigure(encoding="utf-8", errors="replace")   # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description="Ekstreyi anonimleştir (çift tıkla başlatıcının çekirdeği)")
    ap.add_argument("dosyalar", nargs="*", type=Path)
    ap.add_argument("--tutar", choices=("E", "H"), help="soru sorma: E = tutarlar değişsin, H = aynı kalsın")
    ap.add_argument("--ustune-yaz", action="store_true", help="var olan çıktının üstüne sormadan yaz (yalnız deneme/test için)")
    ap.add_argument("--bekleme-yok", action="store_true", help="bitince Enter bekleme")
    a = ap.parse_args(argv)

    def bekle() -> None:
        if not a.bekleme_yok:
            try:
                girdi_fn("\nKapatmak için Enter'a basın...")
            except EOFError:
                pass

    yaz("Banka ekstresi anonimleştirme (bu bilgisayarda çalışır; hiçbir şey internete gönderilmez)\n")
    dosyalar = [Path(p) for p in a.dosyalar]
    if not dosyalar:
        dosyalar = [Path(p) for p in dosya_sec()]
    if not dosyalar:
        yaz("Dosya seçilmedi; bir şey yapılmadı.")
        bekle()
        return 1
    if a.tutar:
        degissin: bool | None = a.tutar == "E"
    else:
        yaz(SORU)
        degissin = None
        while degissin is None:
            degissin = tutar_secimi(girdi_fn("Seçiminiz (E/H): "))
            if degissin is None:
                yaz("Lütfen E ya da H yazın.")

    def sor(yol: Path) -> bool:
        if a.ustune_yaz:
            return True
        try:
            return tutar_secimi(girdi_fn(f"{yol.name} zaten var. Üzerine yazılsın mı? [E] Evet / [H] Hayır: ")) is True
        except EOFError:
            return False

    hata = 0
    for d in dosyalar:
        s = isle(d, degissin, sor)
        ozet_yaz(d, s, yaz)
        hata += s.cikti is None
    bekle()
    return 1 if hata else 0


if __name__ == "__main__":
    raise SystemExit(main())
