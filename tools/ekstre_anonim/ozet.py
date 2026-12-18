"""Çalışma sonunda basılan özet (Türkçe, ekranda; dosyaya yazılmaz)."""
from __future__ import annotations

from .metin import Rapor

_ADLAR = (
    ("ad_sozcugu", "ad/sözcük değişikliği"), ("iban", "IBAN"), ("eposta", "e-posta"), ("telefon", "telefon"),
    ("kart", "kart numarası"), ("referans", "referans/dekont numarası"), ("rakam_dizisi", "uzun rakam dizisi"),
    ("url", "web adresi"), ("baslik_alani", "başlık bölümü alanı"), ("tarih_kaydirilan", "tarih kaydırıldı"),
    ("tutar_olceklenen", "tutar hücresi ölçeklendi"), ("tutar_metinde", "açıklama içindeki tutar"),
    ("bakiye_yeniden", "bakiye yeniden hesaplandı"), ("not_silinen", "hücre notu silindi"), ("baglanti_silinen", "bağlantı silindi"),
)


def metin(rapor: Rapor, *, satir: int, bicim: str, olcek: str, kaydirma: int, ayrintili: bool, sonuclar: list[str]) -> str:
    s = [f"Satır: {satir}  Biçim: {bicim}"]
    s += sonuclar
    s.append(f"Tutar ölçeği: {olcek}   Tarih kaydırma: {kaydirma} gün")
    s.append("Değişenler:")
    for anahtar, ad in _ADLAR:
        if rapor.sayac.get(anahtar):
            ek = f" ({len(rapor.adlar)} ayrı sözcük)" if anahtar == "ad_sozcugu" else ""
            s.append(f"  {ad}: {rapor.sayac[anahtar]}{ek}")
    s.append(f"Bakiye zincirinde özgün dosyada tutmayan adım: {rapor.sayac.get('zincir_kirik', 0)} (aynen korunur)")
    for u in rapor.uyarilar:
        s.append(f"UYARI: {u}")
    sup = rapor.supheli
    if sup:
        s.append(f"ŞÜPHELİ hücreler ({len(sup)}): gözle bakın; varsayılan olarak maskelendi, yalnız 'olduğu gibi' yazanlar OLDUĞU GİBİ kaldı")
        goster = sup if ayrintili else sup[:40]
        for sayfa, satir_no, sutun, neden in goster:
            yer = f"{sayfa}: " if sayfa else ""
            s.append(f"  {yer}satır {satir_no}, sütun {sutun}: {neden}")
        if len(sup) > len(goster):
            s.append(f"  ... ve {len(sup) - len(goster)} tane daha (hepsi için --ayrintili)")
    else:
        s.append("Şüpheli hücre yok.")
    return "\n".join(s)
