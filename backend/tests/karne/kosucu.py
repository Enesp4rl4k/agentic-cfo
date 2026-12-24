"""Karne koşucusu: her vakayı yükleme sayfasının önizleme kapısından (`veri_onizleme.onizle`) geçirir.

Önizleme, yüklemenin gerçek okuyucularını kullanır, modeli kapatır ve hiçbir şey yazmaz. Burada iki şey alınır:
kullanıcının ekranda gördüğü özet ve okuma hattının BÜTÜN satırları (ekran yalnız ilk 8 örneği gösterir).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.api import veri_onizleme
from app.config import get_settings
from app.services.bank_balance import closing_balance
from app.services.ingest.ekle import Sahip
from tests.karne import puanlama
from tests.karne.uretici import Satir, Vaka, vakalar

GERCEK = Path(__file__).resolve().parent / "gercek"


def gercek_vakalar() -> list[Vaka]:
    """`gercek/<ad>/beklenen.json` + yanındaki dosya (anonimleştirilmiş). Klasör boşsa liste boştur."""
    out: list[Vaka] = []
    for yol in sorted(GERCEK.glob("*/beklenen.json")):
        b = json.loads(yol.read_text(encoding="utf-8"))
        out.append(Vaka(
            f"gercek_{yol.parent.name}", b.get("zorluk", "gerçek dosya (anonimleştirilmiş)"), b["dosya"],
            (yol.parent / b["dosya"]).read_bytes(), [Satir(**s) for s in b["satirlar"]],
            b.get("acilis_kurus"), b.get("kapanis_kurus"), b.get("taban", "TRY"), b.get("bilinen_hata", {}),
        ))
    return out


def tum_vakalar() -> list[Vaka]:
    return [*vakalar(), *gercek_vakalar()]


def _dosya_tutarli(v: Vaka) -> bool | None:
    if v.acilis_kurus is None or v.kapanis_kurus is None:
        return None
    hareket = sum(s.tutar_kurus if s.yon == "income" else -s.tutar_kurus for s in v.satirlar)
    return v.acilis_kurus + hareket == v.kapanis_kurus


def _bakiye_kontrolu(v: Vaka, p: dict[str, Any], mutabakat: list[dict[str, Any]], zincir: str | None) -> str:
    """Ürünün bakiye kontrolü doğru şeyi söyledi mi?

    "sorun var" = dosya tutarsız ya da toplamlara girecek satırlar eksik/yanlış.
    yakaladi: sorun var ve ürün "tutmuyor" dedi. kacirdi: sorun var, ürün "tutuyor" dedi. soylemedi: sorun var, ürün
    bakiye için bir şey söylemedi (hesaplanamadı / kontrol yok). yanlis_alarm: sorun yok, "tutmuyor" dedi.
    """
    sorun = _dosya_tutarli(v) is False or puanlama.sessiz_yanlis(p) + p["varsayim_yanlis_adet"] > 0
    durumlar = {m.get("durum") for m in mutabakat}
    if sorun:
        if "tutmuyor" in durumlar:
            return "yakaladi"
        if "tutuyor" in durumlar:
            return "kacirdi"
        return "soylemedi"
    if "tutmuyor" in durumlar:
        return "yanlis_alarm"
    return "dogru_tutuyor" if "tutuyor" in durumlar else "kontrol_yok"


async def olc(v: Vaka, calisma: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    yakalanan: list[Any] = []
    asil_oku = veri_onizleme._oku

    async def oku(hazir: Any, org_id: str | None) -> Any:
        sonuc = await asil_oku(hazir, org_id)
        yakalanan.append(sonuc)
        return sonuc

    async def taban(_org: Any) -> str | None:
        return v.taban

    monkeypatch.setattr(veri_onizleme, "_oku", oku)
    monkeypatch.setattr("app.services.org_identity.own_base_currency", taban)
    monkeypatch.setattr(get_settings(), "storage_local_path", str(calisma / "depo"), raising=False)
    try:
        cevap = (await veri_onizleme.onizle(None, Sahip(None, "karne"), [(v.dosya_adi, v.veri)]))["dosyalar"][0]
    finally:
        monkeypatch.setattr(veri_onizleme, "_oku", asil_oku)

    patch = (yakalanan[0].patch or {}) if yakalanan else {}
    kabul = list(patch.get("transactions") or [])
    bekleyen = list(patch.get("held_transactions") or [])
    onizleme = cevap.get("onizleme") or {}
    reddedildi = cevap["durum"] != "onizleme"
    p = puanlama.puanla(v.satirlar, kabul, bekleyen, reddedildi)

    mutabakat = onizleme.get("mutabakat") or []
    zincir = onizleme.get("bakiye_zinciri")
    kap = patch.get("statement_closing_balance") or closing_balance(kabul)
    kap_kurus = kap.get("balance_cents") if kap else None
    ekran = {
        "durum": cevap["durum"],
        "mesaj": str(cevap.get("mesaj") or "")[:200],
        "kabul": len(kabul), "bekleyen": len(bekleyen),
        "uyarilar": [u["kod"] for u in onizleme.get("uyarilar", [])],
        "bekleme_nedenleri": {s["kod"]: s["adet"] for s in (onizleme.get("bekleyen") or {}).get("sorunlar", [])},
        "atlanan": {a["neden"]: a["adet"] for a in onizleme.get("atlanan", [])},
        "mutabakat": [m.get("durum") for m in mutabakat],
        "bakiye_zinciri": zincir,
        "onaylanabilir": onizleme.get("onaylanabilir"),
        "para": (onizleme.get("para") or {}).get("kodlar"),
        "varsayilan_para_satiri": (onizleme.get("para") or {}).get("varsayilan_uygulanan"),
    }
    return {
        "vaka": v.kimlik, "zorluk": v.zorluk, **p,
        "sessiz_yanlis_adet": puanlama.sessiz_yanlis(p),
        "bakiye_kontrolu": _bakiye_kontrolu(v, p, mutabakat, zincir),
        # Ürünün "hesapta bu kadar var" diyeceği rakam: kanıtlayamıyorsa None (dürüst), yanlışsa sessiz yanlıştır.
        "kapanis_bakiyesi": {"beklenen": v.kapanis_kurus, "urun": kap_kurus,
                             "yanlis": kap_kurus is not None and v.kapanis_kurus is not None and kap_kurus != v.kapanis_kurus},
        "ekran": ekran,
    }


def tam_mi(r: dict[str, Any]) -> bool:
    """Sorulması gerekenler dışındaki her satır doğru ve sorusuz; sorulması gerekenler soruldu."""
    return (r["dogru_adet"] == r["beklenen"] - r["sorulmasi_gereken"] and r["soruldu_adet"] == r["sorulmasi_gereken"]
            and not r["sessiz_yanlis_adet"] and not r["uydurma_bekleyen_adet"])


def ozet(sonuclar: list[dict[str, Any]]) -> dict[str, Any]:
    topla = ("beklenen", "dogru_adet", "yanlis_adet", "kayip_adet", "uydurma_kabul_adet", "bekliyor_yanlis_adet",
             "soruldu_adet", "uydurma_bekleyen_adet", "varsayim_yanlis_adet", "sessiz_yanlis_adet")
    out: dict[str, Any] = {k: sum(r[k] for r in sonuclar) for k in topla}
    out["vaka"] = len(sonuclar)
    out["tam_okunan_vaka"] = sum(tam_mi(r) for r in sonuclar)
    out["sessiz_yanlisli_vaka"] = [r["vaka"] for r in sonuclar if r["sessiz_yanlis_adet"]]
    out["yanlis_kapanis_bakiyeli_vaka"] = [r["vaka"] for r in sonuclar if r["kapanis_bakiyesi"]["yanlis"]]
    out["para_karisan_vaka"] = [r["vaka"] for r in sonuclar if r["para_karismasi"]]
    out["bakiye_kontrolu"] = {}
    for r in sonuclar:
        out["bakiye_kontrolu"][r["bakiye_kontrolu"]] = out["bakiye_kontrolu"].get(r["bakiye_kontrolu"], 0) + 1
    out["alan_dogrulugu"] = {
        a: {k: sum(r["alan_dogrulugu"][a][k] for r in sonuclar) for k in ("dogru", "toplam")} for a in puanlama.ALANLAR
    }
    return out


def _oran(d: dict[str, int]) -> str:
    # Aşağı yuvarlanır: tek bir hata bile "%100" görünmesin.
    return "—" if not d["toplam"] else f"%{100 * d['dogru'] // d['toplam']}"


def markdown(sonuclar: list[dict[str, Any]]) -> str:
    o = ozet(sonuclar)
    s = [
        "# Ekstre okuma karnesi", "",
        f"{o['vaka']} vaka, {o['beklenen']} beklenen satır. Sorusuz tam okunan vaka: **{o['tam_okunan_vaka']}**.",
        f"**Sessiz yanlış satır: {o['sessiz_yanlis_adet']}** (yanlış kabul {o['yanlis_adet']}, kayıp {o['kayip_adet']}, "
        f"uydurma {o['uydurma_kabul_adet']}). Etiketli varsayımla yanlış para birimi: **{o['varsayim_yanlis_adet']}**. Doğru kabul: {o['dogru_adet']}. Sorulan: {o['soruldu_adet']}. "
        f"Sorulan ama yanlış değer gösteren: {o['bekliyor_yanlis_adet']}. "
        f"Bekleyen listede uydurma satır: {o['uydurma_bekleyen_adet']}.",
        "",
        "Alan doğruluğu (eşleşen satırlarda): " + ", ".join(f"{a} {_oran(d)}" for a, d in o["alan_dogrulugu"].items()),
        "",
        "| Vaka | Satır | Doğru | Sessiz yanlış | Varsayım yanlış | Kayıp | Soruldu | Soruldu-yanlış | Bekleyen uydurma | Bakiye kontrolü | Ekran |",
        "|---|--:|--:|--:|--:|--:|--:|--:|--:|---|---|",
    ]
    for r in sonuclar:
        e = r["ekran"]
        ekran = e["durum"] if e["durum"] != "onizleme" else ", ".join([*e["uyarilar"], *e["bekleme_nedenleri"]]) or "uyarı yok"
        s.append(f"| {r['vaka']} | {r['beklenen']} | {r['dogru_adet']} | {r['yanlis_adet'] + r['uydurma_kabul_adet']} | "
                 f"{r['varsayim_yanlis_adet']} | {r['kayip_adet']} | {r['soruldu_adet']} | {r['bekliyor_yanlis_adet']} | "
                 f"{r['uydurma_bekleyen_adet']} | {r['bakiye_kontrolu']} | {ekran} |")
    return "\n".join(s) + "\n"


def yaz(sonuclar: list[dict[str, Any]], klasor: Path) -> None:
    klasor.mkdir(parents=True, exist_ok=True)
    (klasor / "karne.json").write_text(
        json.dumps({"ozet": ozet(sonuclar), "vakalar": sonuclar}, ensure_ascii=False, indent=2), encoding="utf-8")
    (klasor / "karne.md").write_text(markdown(sonuclar), encoding="utf-8")
