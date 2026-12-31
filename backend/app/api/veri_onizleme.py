"""The preview of a bank statement: what the system understood, BEFORE anything is written.

`onizle` reads each recognised statement with the very readers an upload uses (`ekle.dosyalari_tani`, `hazirla.hazirla`,
`data_ingestion._belgeyi_al` and the hold step), on a temporary copy under the storage path that is removed at once, with
the model switched off (`state["onizleme"]`). It writes nothing to the database. The person confirms by sending the same
files to `POST /veri/ekle` (the write); `imza` (SHA-256 of the bytes) lets that call check that the file is the one
previewed. Files that are not bank statements get `durum: "dogrudan"`: they have no preview and are added as before.

The answer is data, not sentences: codes, counts and line numbers. The Turkish and English texts are the frontend's
(`baglan.onizleme` in the i18n messages), so that a message is written once.
"""
from __future__ import annotations

import asyncio
import hashlib
import os
import shutil
import uuid
from collections import Counter
from datetime import date
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.data_ingestion import _belgeyi_al, _uncertain_rows_wait
from app.agents.state import AgentRunConfig, CFOState, SkillResult
from app.config import get_settings
from app.core.clock import business_today
from app.services.account_question import new_rows, waiting_rows
from app.services.account_scope import scope_of_result
from app.services.ingest import schemas as S
from app.services.ingest.bakiye_sutunu import bakiye_sutunu
from app.services.ingest.dosya_toplami import dosya_toplamlari
from app.services.ingest.ekle import (
    MUKERRER,
    ONIZLEME,
    REDDEDILDI,
    SECIM_GEREKLI,
    TANINMADI,
    Sahip,
    _dosya_yaz,
    _mizan_onizle,
    dosyalari_tani,
)
from app.services.ingest.hazirla import Hazir, bicim_bilgisi, hazirla
from app.services.ingest.mutabakat import beyanlar, kontrol
from app.services.ingest.olasi_mukerrer import olasi_mukerrerler
from app.services.ingest.readers import KAYNAK_ADI
from app.services.ingest.recognize import (
    BELIRSIZ,
    KESIN,
    OKUNAMAYAN_DOSYA_SOZLERI,
    Tanima,
    para_sutunu_mu,
    para_sutunu_var,
)
from app.services.ingest.sutun_kararlari import kararlar as sutun_kararlari
from app.services.ingest.table import OkunamayanDosya
from app.services.sheet_child import ayirici, kodlama_tani
from app.services.statement_account import mask

DOGRUDAN = "dogrudan"
MAX_LISTELENEN = 25
_ORNEK = 8
_METIN_UZANTILARI = ("csv", "txt", "tsv", "sta", "mt940", "940")


def _tur(uzanti: str, veri: bytes, hazir: Hazir) -> str:
    if hazir.mt940 is not None:
        return "mt940"
    if uzanti == "xls":
        return "xls" if veri.startswith(b"\xd0\xcf\x11\xe0") else "xls_metin"
    return uzanti


def _kodlama_sorunlu(metin: str, kodlama: str) -> bool:
    """Okunamayan harf var mı: metinde "değiştirme karakteri" (U+FFFD) varsa ya da Windows-1254 dosyayı okuyamayıp en son
    çare ISO-8859-9 kullanıldıysa (dosyada Windows-1254'te karşılığı olmayan bayt var). Başka bir şey bilinmez:
    kodlamanın "doğru" olduğunu bu işlev iddia etmez, yalnızca bu iki belirtiyi arar."""
    return "\ufffd" in metin or kodlama == "iso-8859-9"


def _bicim(ad: str, veri: bytes, hazir: Hazir, tanima: Tanima) -> dict[str, Any]:
    uzanti = ad.rsplit(".", 1)[-1].lower() if "." in ad else ""
    tur = _tur(uzanti, veri, hazir)
    out: dict[str, Any] = {"tur": tur, **bicim_bilgisi(hazir), "sayfa_sayisi": hazir.tablolar, "sayfalar": hazir.sayfa_adlari}
    if hazir.mt940 is not None:
        metin, kodlama = kodlama_tani(veri)
        out.update(kodlama=hazir.mt940.kodlama, kodlama_sorunlu=_kodlama_sorunlu(metin, kodlama), ekstre_sayisi=len(hazir.mt940.ekstreler))
    elif uzanti in _METIN_UZANTILARI or tur == "xls_metin":
        metin, kodlama = kodlama_tani(veri)
        out.update(kodlama=kodlama, kodlama_sorunlu=_kodlama_sorunlu(metin, kodlama), ayirici=ayirici(metin))
    if hazir.tablo is not None and hazir.tablo.gizli_sayfalar:
        out["gizli_sayfalar"] = list(hazir.tablo.gizli_sayfalar)
    out["tur_etiketi"] = tanima.etiket
    return out


def _eslesme(hazir: Hazir) -> dict[str, Any]:
    t = hazir.tablo
    if t is None:
        return {"eslesen": [], "tutulan": []}
    kullanilan = set(hazir.eslesme.values())
    return {
        "eslesen": [{"alan": alan, "sutun": sutun} for alan, sutun in hazir.eslesme.items()],
        "tutulan": [h for h in t.basliklar if h and h not in kullanilan and not para_sutunu_mu(h)],
        "para_sutunu": para_sutunu_var(t),
    }


async def _oku(hazir: Hazir, org_id: str | None) -> SkillResult:
    """The statement read as the analysis reads it, from a temporary copy that is removed before this returns."""
    dizin = os.path.join(get_settings().storage_local_path, "uploads", "_onizleme", uuid.uuid4().hex)
    try:
        yol = await asyncio.to_thread(_dosya_yaz, dizin, f"document.{hazir.uzanti}", hazir.veri)
        if hazir.kaynak is not None:
            await asyncio.to_thread(_dosya_yaz, dizin, f"{KAYNAK_ADI}.{hazir.kaynak[0]}", hazir.kaynak[1])
        state: CFOState = {"file_path": yol, "file_type": hazir.uzanti, "job_id": "onizleme", "org_id": org_id, "onizleme": True}
        return _uncertain_rows_wait(await _belgeyi_al(yol, hazir.uzanti, state, AgentRunConfig()))
    finally:
        await asyncio.to_thread(shutil.rmtree, dizin, True)


def _gun(row: dict[str, Any]) -> str:
    return str(row.get("transaction_date") or "")[:10]


def _satir_no(row: dict[str, Any], hazir: Hazir) -> int | None:
    """The line (row number) of the file this row came from; None when the file's rows were read as several sheets."""
    t, i = hazir.tablo, row.get("source_index")
    if t is None or not isinstance(i, int) or not 0 <= i < len(t.kaynak_satirlari):
        return None
    return t.kaynak_satirlari[i]


def _bekleyenler(bekleyen: list[dict[str, Any]], hazir: Hazir, olasi: frozenset[int] | set[int] = frozenset()) -> dict[str, Any]:
    nedenler: dict[str, list[int | None]] = {}
    for r in bekleyen:
        for kod in r.get("hold_reasons") or []:
            nedenler.setdefault(kod, []).append(_satir_no(r, hazir))
    return {
        "sorunlar": [
            {"kod": kod, "adet": len(satirlar), "satirlar": sorted({s for s in satirlar if s is not None})[:MAX_LISTELENEN]}
            for kod, satirlar in sorted(nedenler.items(), key=lambda kv: -len(kv[1]))
        ],
        "satirlar": [
            {"satir": _satir_no(r, hazir), "nedenler": list(r.get("hold_reasons") or []), "tarih": _gun(r) or None,
             "aciklama": str(r.get("description") or "")[:80], "tutar_kurus": r.get("amount_cents"), "yon": r.get("type"),
             "para": r.get("currency"), "olasi_mukerrer": i in olasi}
            for i, r in enumerate(bekleyen[:MAX_LISTELENEN])
        ],
    }


def _atlananlar(counts: dict[str, Any]) -> list[dict[str, Any]]:
    neden = (("bos", "blank"), ("baslik_tekrari", "header_repeats"), ("ozet_satiri", "summary_skipped"),
             ("gecis_kapanis_kaydi", "account_skipped"), ("baska_sayfanin_tekrari", "sheet_skipped"))
    out = [{"neden": ad, "adet": int(counts.get(k, 0))} for ad, k in neden if counts.get(k)]
    for o in out:
        if o["neden"] == "ozet_satiri":
            o["ornekler"] = [str(s.get("description", ""))[:60] + (f": {s['reason']}" if s.get("reason") else "")
                             for s in counts.get("summary_lines", [])[:5]]
    return out


def _para(kabul: list[dict[str, Any]], bekleyen: list[dict[str, Any]], taban: str | None) -> dict[str, Any]:
    satirlar = [*kabul, *bekleyen]
    kodlar = Counter(str(r["currency"]) for r in satirlar if r.get("currency"))
    varsayilan = sum(1 for r in satirlar if r.get("currency_assumed"))
    # Rows a question will come for: those still without a currency. Rows taken as the company's confirmed currency
    # (`varsayilan`) ask nothing and are counted apart, so the preview never promises a question that will not come.
    belirtilmemis = sum(1 for r in bekleyen if not r.get("currency"))
    durum = "belirtilmis"
    if len(kodlar) > 1:
        durum = "karisik"
    if belirtilmemis or varsayilan:
        durum = "belirtilmemis"
    return {
        "kodlar": dict(kodlar), "belirtilmemis_satir": belirtilmemis, "varsayilan_uygulanan": varsayilan,
        "taban_onayli": taban, "durum": durum,
    }


async def _tekrarlar(
    db: AsyncSession | None, org_id: str | None, kabul: list[dict[str, Any]], hesap: str | None = None,
) -> int | None:
    """How many accepted rows the company's ledger already holds (the same file or an overlapping one uploaded again),
    judged within the account the statement states (`hesap`); with none stated, as before: by the rows alone."""
    if db is None or not org_id or not kabul:
        return None
    from app.services.account_scope import stamp
    from app.services.ingest.persist import build_transaction
    from app.services.ledger import record_ids
    from app.services.ledger_documents import existing_rows, load_aliases

    ids, _ = record_ids(org_id, stamp([build_transaction("onizleme", r) for r in kabul], hesap), await load_aliases(db, org_id))
    return len(await existing_rows(db, org_id, [i for i, _ in ids]))


def ileri_tarihli(satirlar: list[dict[str, Any]], bugun: date | None = None) -> dict[str, Any]:
    """The rows dated after today, as a fact for the preview ("N rows are dated after today, the latest D"). Nothing is blocked:
    a statement may carry a value date ahead of the upload day; the person is told so, not stopped."""
    gun = bugun or business_today()
    ilerisi = sorted(g for g in (_gun(r) for r in satirlar) if g and g > gun.isoformat())
    return {"adet": len(ilerisi), "son": ilerisi[-1] if ilerisi else None}


def _satir_ozeti(r: dict[str, Any], hazir: Hazir, kaynak: str | None) -> dict[str, Any]:
    return {"satir": _satir_no(r, hazir), "tarih": _gun(r) or None, "aciklama": str(r.get("description") or "")[:80],
            "tutar_kurus": r.get("amount_cents"), "yon": r.get("type"), "para": r.get("currency"), "kaynak": kaynak}


async def _olasi_mukerrer(
    db: AsyncSession | None, sahip: Sahip, kabul: list[dict[str, Any]], bekleyen: list[dict[str, Any]], hazir: Hazir,
) -> tuple[dict[str, Any], set[int], set[int]]:
    """(the section of the preview, the indexes of `kabul` rows flagged, the indexes of `bekleyen` rows flagged).

    Same day, same amount, same direction, a different description: in this file or already in the company's ledger. Only
    flagged: nothing is skipped or merged (exact duplicates are `sayilar.tekrar`, a separate count)."""
    tum = [*kabul, *bekleyen]
    bulunan = await olasi_mukerrerler(db, sahip.org_id, tum)
    bolum = {
        "adet": len(bulunan),
        "satirlar": [_satir_ozeti(tum[i], hazir, kaynak) for i, kaynak in list(bulunan.items())[:MAX_LISTELENEN]],
    }
    return bolum, {i for i in bulunan if i < len(kabul)}, {i - len(kabul) for i in bulunan if i >= len(kabul)}


def _mutabakat(
    hazir: Hazir, kabul: list[dict[str, Any]], bekleyen: list[dict[str, Any]], soruda: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    if hazir.mt940 is not None:
        return [dict(m) for m in hazir.mt940.mutabakat]
    if hazir.tablo is None:
        return []
    # A row the "same account?" question holds waits like any other: no verdict before its answer.
    satirlar = [*kabul, *bekleyen, *({**r, "hold_reasons": ["account_question"]} for r in soruda)]
    sonuc = kontrol(beyanlar(hazir.tablo), satirlar, lambda r: _satir_no(r, hazir))
    return [sonuc] if sonuc is not None else []


def _uyarilar(p: dict[str, Any], hazir: Hazir, counts: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = list(hazir.mt940.uyarilar) if hazir.mt940 is not None else []
    if p["para"]["belirtilmemis_satir"]:
        out.append({"kod": "para_birimi_belirtilmemis", "params": {"adet": p["para"]["belirtilmemis_satir"]}})
    if any(m.get("durum") == "tutmuyor" for m in p["mutabakat"]):
        out.append({"kod": "mutabakat_tutmuyor", "params": {}})
    if any(s["kod"] == "date_ambiguous" for s in p["bekleyen"]["sorunlar"]):
        out.append({"kod": "tarih_sirasi_belirsiz", "params": {}})
    if hazir.tablolar > 1:
        out.append({"kod": "birden_cok_sayfa", "params": {"adet": hazir.tablolar}})
    if counts.get("reader_failed"):
        out.append({"kod": "okuyucu_degisti", "params": {}})
    if p["sayilar"]["olasi_mukerrer"]:
        out.append({"kod": "olasi_mukerrer", "params": {"adet": p["sayilar"]["olasi_mukerrer"]}})
    out.extend({"kod": f"sutun_karari_{k['durum']}", "params": {"sutun": k["sutun"], "karar": k["karar"], "azinlik": k["azinlik"]}}
               for k in p["sutun_kararlari"])
    if p["sayilar"]["hesaplanamayan"]:
        out.append({"kod": "satir_hesaba_katilamadi", "params": {"adet": p["sayilar"]["hesaplanamayan"]}})
    if p["sayilar"].get("ileri_tarihli"):
        out.append({"kod": "ileri_tarihli", "params": {"adet": p["sayilar"]["ileri_tarihli"], "son": p["tarih_araligi"]["son"] if p.get("tarih_araligi") else ""}})
    if p["sayilar"].get("hesap_sorusu"):
        out.append({"kod": "daha_once_yuklenmis_olabilir", "params": {"adet": p["sayilar"]["hesap_sorusu"]}})
    if p["sayilar"]["tekrar"] and not p["hesap"]["bilinen"]:
        out.append({"kod": "hesap_bilinmiyor_tekrar", "params": {"adet": p["sayilar"]["tekrar"]}})
    if p["sayilar"]["tekrar"] and p["sayilar"]["tekrar"] == p["sayilar"]["kabul"] and not p["sayilar"]["bekleyen"]:
        out.append({"kod": "hepsi_zaten_kayitli", "params": {}})
    out.extend({"kod": "okuma_notu", "params": {"metin": str(n)}} for n in counts.get("notes", []))
    return out


async def _ekstre_onizle(
    db: AsyncSession | None, sahip: Sahip, veri: bytes, ad: str, tanima: Tanima,
) -> dict[str, Any]:
    from app.services.ledger_base import confirmed_base_of

    try:
        hazir = await asyncio.to_thread(hazirla, veri, ad, tanima)
    except OkunamayanDosya as exc:      # a limit, a damaged or protected workbook: said as the reader says it
        return {"durum": REDDEDILDI, "mesaj": str(exc), "imza": hashlib.sha256(veri).hexdigest()}
    sonuc = await _oku(hazir, sahip.org_id)
    patch = sonuc.patch or {}
    kabul, bekleyen = list(patch.get("transactions") or []), list(patch.get("held_transactions") or [])
    if not kabul and not bekleyen:
        nedeni = patch.get("unreadable")
        return {"durum": REDDEDILDI, "mesaj": sonuc.detail, "okunamayan": nedeni, "imza": hashlib.sha256(veri).hexdigest()}
    counts = patch.get("ingest_counts") or {}
    gunler = sorted(g for g in (_gun(r) for r in [*kabul, *bekleyen]) if g)
    hesap = scope_of_result(patch)
    tekrar = await _tekrarlar(db, sahip.org_id, kabul, hesap)
    # One source for every figure of the preview: a row the account question will hold is a waiting row, not an accepted one.
    soru = await waiting_rows(db, sahip.org_id, kabul, hesap)
    sayilan = [r for i, r in enumerate(kabul) if i not in soru]
    soruda = [r for i, r in enumerate(kabul) if i in soru]
    olasi, olasi_kabul, olasi_bekleyen = await _olasi_mukerrer(db, sahip, kabul, bekleyen, hazir)
    ileri = ileri_tarihli([*kabul, *bekleyen])
    taban = await confirmed_base_of(db, sahip.org_id) if db is not None and sahip.org_id else None
    p: dict[str, Any] = {
        "imza": hashlib.sha256(veri).hexdigest(),
        "bicim": _bicim(ad, veri, hazir, tanima),
        "eslesme": _eslesme(hazir),
        "sayilar": {
            "okunan": int(counts.get("read", 0)) or len(kabul) + len(bekleyen), "kabul": len(sayilan), "bekleyen": len(bekleyen) + len(soru),
            "tekrar": tekrar, "yeni": new_rows(len(kabul), tekrar, len(soru)), "hesaplanamayan": int(counts.get("unaccounted", 0)),
            "olasi_mukerrer": olasi["adet"], "ileri_tarihli": ileri["adet"], "hesap_sorusu": len(soru),
        },
        "olasi_mukerrer": olasi,
        "sutun_kararlari": sutun_kararlari(hazir.karar_tablosu or hazir.tablo) if hazir.tablo is not None else [],
        "atlanan": _atlananlar(counts),
        "bekleyen": _bekleyenler(bekleyen, hazir, olasi_bekleyen),
        "para": _para(kabul, bekleyen, taban),
        "hesap": {"bilinen": hesap is not None, "ipucu": mask(hesap)},
        "tarih_araligi": {"ilk": gunler[0], "son": gunler[-1]} if gunler else None,
        "bakiye_zinciri": counts.get("balance_check"),
        "mutabakat": _mutabakat(hazir, sayilan, bekleyen, soruda),
        "dosya_toplamlari": dosya_toplamlari(sayilan, [*bekleyen, *soruda]),
        "bakiye_sutunu": bakiye_sutunu(hazir, sayilan, [*bekleyen, *soruda], lambda r: _satir_no(r, hazir)) if tanima.tur == S.BANKA_EKSTRESI else None,
        "ornek": [{"tarih": _gun(r) or None, "aciklama": str(r.get("description") or "")[:80], "tutar_kurus": r.get("amount_cents"),
                   "yon": r.get("type"), "para": r.get("currency"), "olasi_mukerrer": i in olasi_kabul}
                  for i, r in enumerate(kabul[:_ORNEK])],
    }
    p["uyarilar"] = _uyarilar(p, hazir, counts)
    p["onaylanabilir"] = not p["sayilar"]["hesaplanamayan"]
    return {"durum": ONIZLEME, "onizleme": p, "mesaj": ""}


async def onizle(
    db: AsyncSession | None, sahip: Sahip, gelen: list[tuple[str, bytes]], secim: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Preview every file; nothing is stored. The shape of each entry follows `ekle.dosyalari_ekle`'s, with `durum` one of
    onizleme (a bank statement, understood), dogrudan (no preview for this kind), secim_gerekli, taninmadi, reddedildi, mukerrer."""
    dosyalar: list[dict[str, Any]] = []
    gorulen: set[str] = set()
    for ad, veri, tanima, sonuc in await dosyalari_tani(gelen, secim):
        sonuc["tanima"] = tanima.to_dict()
        if "durum" in sonuc:      # the door already refused it: the answer stands as it is
            dosyalar.append(sonuc)
            continue
        if tanima.durum == BELIRSIZ:
            sonuc.update(durum=SECIM_GEREKLI, mesaj=tanima.ozet)
        elif tanima.durum != KESIN or not tanima.tur or not tanima.alan:
            sonuc.update(durum=REDDEDILDI if tanima.okunamaz or tanima.ozet in OKUNAMAYAN_DOSYA_SOZLERI else TANINMADI, mesaj=tanima.ozet)
        elif tanima.tur == S.MIZAN:
            sonuc.update(await _mizan_onizle(veri, ad))
        elif tanima.tur in (S.BANKA_EKSTRESI, S.ACIK_KALEM) and tanima.alan == "cfo":
            imza = hashlib.sha256(veri).hexdigest()
            if imza in gorulen:
                sonuc.update(durum=MUKERRER, mesaj="Bu dosya bu gönderimde bir kez daha var; bir kez eklendi.")
            else:
                gorulen.add(imza)
                sonuc.update(await _ekstre_onizle(db, sahip, veri, ad, tanima))
        else:
            sonuc.update(durum=DOGRUDAN, mesaj="Bu dosya türü için önizleme yok; onaylarsanız doğrudan eklenir.")
        dosyalar.append(sonuc)
    return {"dosyalar": dosyalar}
