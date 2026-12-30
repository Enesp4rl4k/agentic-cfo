"""Okunan satırları doğru cevapla karşılaştıran saf işlevler (dosya ya da ağ yok).

Her beklenen satır tam bir sınıfa girer; en kötüden en iyiye:

  yanlis   kabul edildi (toplamlara giriyor) ama tarih / tutar / yön / para birimi yanlış — ya da sorulması gereken
           satır sorulmadan kabul edildi. Uydurma satır (toplam satırının hareket sayılması gibi) da `yanlis`tır.
  kayip    dosya kabul edildi ama satır ne kabulde ne beklemede: kimse sormayacak.
  bekliyor_yanlis  insana soruluyor, ama ekranda yanlış bir değer duruyor (onaylarsa yanlış girer).
  soruldu  insana soruluyor ve yazan hiçbir değer yanlış değil (boş olabilir); ya da dosya açıkça reddedildi.
  varsayim_yanlis  kabul edildi, yalnız para birimi yanlış ve satır "varsayıldı" diye işaretli (soru yok, etiket var).
  dogru    kabul edildi, dört para alanı da doğru.

`yanlis` ve `kayip` SESSİZDİR: kullanıcıya ne soru gelir ne de bir etiket görür.
"""
from __future__ import annotations

from typing import Any

from tests.karne.uretici import Satir

PARA_ALANLARI = ("tarih", "tutar", "yon", "para")
ALANLAR = (*PARA_ALANLARI, "aciklama", "bakiye")


def _duz(metin: Any) -> str:
    return " ".join(str(metin or "").split())


def okunan_deger(r: dict[str, Any]) -> dict[str, Any]:
    """Okuma hattının satırı, karnenin alan adlarıyla."""
    return {
        "tarih": str(r.get("transaction_date") or "")[:10] or None,
        "tutar": r.get("amount_cents"),
        "yon": r.get("type") if r.get("type") in ("income", "expense") else None,
        "para": str(r.get("currency") or "").strip() or None,
        "aciklama": _duz(r.get("description")),
        "bakiye": r.get("balance_cents"),
    }


def _beklenen_deger(s: Satir) -> dict[str, Any]:
    return {"tarih": s.tarih, "tutar": s.tutar_kurus, "yon": s.yon, "para": s.para, "aciklama": _duz(s.aciklama),
            "bakiye": s.bakiye_kurus}


def _yakinlik(b: dict[str, Any], o: dict[str, Any]) -> int:
    puan = 4 * (b["tutar"] == o["tutar"]) + 3 * (b["tarih"] == o["tarih"]) + 2 * (b["yon"] == o["yon"]) + (b["para"] == o["para"])
    if o["aciklama"] and (b["aciklama"].startswith(o["aciklama"]) or o["aciklama"].startswith(b["aciklama"])):
        puan += 5
    elif b["tutar"] != o["tutar"]:
        return 0          # ne açıklama ne tutar tutuyor: aynı satır sayılmaz
    return puan


def eslestir(beklenen: list[dict[str, Any]], okunan: list[dict[str, Any]]) -> dict[int, int]:
    """{beklenen sırası: okunan sırası}; en yakın çiftten başlayarak, her satır en çok bir kez."""
    ciftler = sorted(((-_yakinlik(b, o), i, j) for i, b in enumerate(beklenen) for j, o in enumerate(okunan)))
    out: dict[int, int] = {}
    kullanilan: set[int] = set()
    for eksi, i, j in ciftler:
        if eksi < 0 and i not in out and j not in kullanilan:
            out[i] = j
            kullanilan.add(j)
    return out


def puanla(
    satirlar: list[Satir], kabul: list[dict[str, Any]], bekleyen: list[dict[str, Any]], reddedildi: bool = False,
) -> dict[str, Any]:
    beklenen = [_beklenen_deger(s) for s in satirlar]
    ham = [*kabul, *bekleyen]
    okunan = [okunan_deger(r) for r in ham]
    es = eslestir(beklenen, okunan)
    siniflar: dict[str, list[dict[str, Any]]] = {k: [] for k in ("yanlis", "kayip", "varsayim_yanlis", "bekliyor_yanlis", "soruldu", "dogru")}
    alan_dogru = dict.fromkeys(ALANLAR, 0)
    alan_toplam = dict.fromkeys(ALANLAR, 0)
    karisan_para: list[str] = []

    for i, (s, b) in enumerate(zip(satirlar, beklenen, strict=True)):
        kayit: dict[str, Any] = {"sira": i + 1, "beklenen": b}
        j = es.get(i)
        if j is None:
            siniflar["soruldu" if reddedildi else "kayip"].append(kayit)
            continue
        o, kabulde = okunan[j], j < len(kabul)
        kayit["okunan"] = o
        if not kabulde:
            kayit["nedenler"] = list(ham[j].get("hold_reasons") or [])
        if not s.sorulmali:
            for alan in ALANLAR:
                if b[alan] is None:
                    continue
                alan_toplam[alan] += 1
                alan_dogru[alan] += b[alan] == o[alan]
        farkli = [a for a in PARA_ALANLARI if o[a] != b[a]]
        if kabulde:
            if o["para"] != b["para"]:
                karisan_para.append(f"{b['para']}→{o['para']}")
            if s.sorulmali:
                siniflar["yanlis"].append({**kayit, "farkli": ["sorulmaliydi"]})
            elif farkli == ["para"] and ham[j].get("currency_assumed"):
                siniflar["varsayim_yanlis"].append({**kayit, "farkli": farkli})
            elif farkli:
                siniflar["yanlis"].append({**kayit, "farkli": farkli})
            else:
                siniflar["dogru"].append(kayit)
        else:
            # Sorulan satırda boş alan dürüstlüktür; yanlış DOLU alan değildir.
            dolu_yanlis = [a for a in farkli if o[a] is not None and not s.sorulmali]
            siniflar["bekliyor_yanlis" if dolu_yanlis else "soruldu"].append(
                {**kayit, **({"farkli": dolu_yanlis} if dolu_yanlis else {})})

    fazla_kabul = [okunan[j] for j in range(len(kabul)) if j not in es.values()]
    fazla_bekleyen = [okunan[j] for j in range(len(kabul), len(ham)) if j not in es.values()]
    return {
        "beklenen": len(satirlar),
        "sorulmasi_gereken": sum(s.sorulmali for s in satirlar),
        **{f"{k}_adet": len(v) for k, v in siniflar.items()},
        "uydurma_kabul_adet": len(fazla_kabul),
        "uydurma_bekleyen_adet": len(fazla_bekleyen),
        "yakalama_orani": round((len(satirlar) - len(siniflar["kayip"]) - (len(satirlar) if reddedildi else 0))
                                / len(satirlar), 3) if satirlar else None,
        "alan_dogrulugu": {a: {"dogru": alan_dogru[a], "toplam": alan_toplam[a]} for a in ALANLAR},
        "para_karismasi": sorted(set(karisan_para)),
        "ayrinti": {**{k: v for k, v in siniflar.items() if k != "dogru"},
                    "uydurma_kabul": fazla_kabul, "uydurma_bekleyen": fazla_bekleyen},
    }


def sessiz_yanlis(p: dict[str, Any]) -> int:
    """Kullanıcıya hiçbir soru gelmeden yanlış giden satır sayısı."""
    return p["yanlis_adet"] + p["kayip_adet"] + p["uydurma_kabul_adet"]
