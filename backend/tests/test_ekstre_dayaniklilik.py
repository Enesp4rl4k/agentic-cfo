"""Ekstre dayanıklılığı: sentetik bir derlemin her dosyası, üreteçteki KESİN sonuçla karşılaştırılır.

Derlem: tests/fixtures/ekstre_sentetik/ (backend/scripts/sentetik_ekstre_uret.py üretir; hepsi "sentetik, gerçek
banka dosyasından doğrulanmadı"). Her dosya, yükleme hattının gerçek girişinden (`run_data_ingestion`) geçer; gerçek
LLM yok (yedek okuyucu sahte, hiçbir şey döndürmez), ağ yok.

Her dosya için doğrulananlar:
  (a) her veri satırı ya BİREBİR (tarih, tutar, yön, para birimi, açıklama) kabul edilir ya da nedeniyle bekletilir;
      hiçbir satır kaybolmaz, değişmez, fazladan satır (altbilgi, toplam) kabul edilmez;
  (b) satır sayımı tutar: okunan = kabul + bekleyen + sayılıp atlanan, `unaccounted == 0`;
  (c) bakiye sütunu varsa: açılış + hareketler = kapanış ve ekstrenin kapanış bakiyesi doğru; zincir kopuksa
      "doğrulanmadı" denir (kapanış bakiyesi uydurulmaz);
  (d) belirsiz girdi (gün/ay sırası, kuruşsuz "1.234") sessizce tahmin edilmez;
  (e) kabul edilen kümeden hesaplanan aylık nakit akışı ve nakit pisti, üreteçteki gerçekten hesaplananla aynıdır.

BİLİNEN_ACIK, henüz düzeltilmemiş (ya da ürün kararı bekleyen) dosyaları nedeniyle listeler: xfail(strict) olarak
çalışır, yani düzeltildiği gün test kırılır ve satır silinir. Boş olması hedeftir.
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from app.agents.data_ingestion import run_data_ingestion
from app.agents.state import AgentRunConfig
from app.services.bank_balance import assess, closing_balance, statement_extent
from app.services.company_runway import monthly_series, opening_of
from app.services.ingest.dosya_sinyalleri import (
    ondalik_ayraci,
    tarih_hucresi,
    tarih_sirasi,
    tutar_hassasiyeti_gecersiz,
)
from app.services.runway import compute_runway
from tests.ekstre_yol import azalt
from tests.ekstre_yol import dosyalar as azalt_dosyalar

TESTS = Path(__file__).resolve().parent
KLASOR = TESTS / "fixtures" / "ekstre_sentetik"
URETEC = TESTS.parent / "scripts" / "sentetik_ekstre_uret.py"
MANIFEST: dict[str, Any] = json.loads((KLASOR / "manifest.json").read_text(encoding="utf-8"))
FIXTURELER: dict[str, dict[str, Any]] = MANIFEST["fixtureler"]

# kimlik -> neden. Her satır bir borçtur (bkz. docs/pilot/ekstre-destek-matrisi.md); xfail(strict).
BILINEN_ACIK: dict[str, str] = {}

_REF = re.compile(r"\bR\d{3}\b")


# ── çalıştırma ────────────────────────────────────────────────────────────────

async def oku(kimlik: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Dosyayı yükleme hattından geçirir; kabul edilenleri, bekleyenleri, sayımları ve iletiyi döndürür."""
    async def model_yok(*_a: Any, **_k: Any) -> list[dict[str, Any]]:
        return []

    monkeypatch.setattr("app.agents.data_ingestion._extract_transactions_with_llm", model_yok)
    bilgi = FIXTURELER[kimlik]
    yol = tmp_path / bilgi["dosya"]
    yol.write_bytes((KLASOR / bilgi["dosya"]).read_bytes())
    uzanti = bilgi["dosya"].rsplit(".", 1)[-1]
    sonuc = await run_data_ingestion({"file_path": str(yol), "file_type": uzanti, "job_id": "j"}, AgentRunConfig())
    patch = sonuc.patch or {}
    return {
        "ok": sonuc.ok, "detay": sonuc.detail or "", "kabul": list(patch.get("transactions") or []),
        "bekleyen": list(patch.get("held_transactions") or []), "sayim": patch.get("ingest_counts"),
        "halt": sonuc.halt,
    }


def satir_ref(row: dict[str, Any]) -> str | None:
    for alan in ("description", "raw_text"):
        if m := _REF.search(str(row.get(alan) or "")):
            return m.group(0)
    return None


def _nedenler(row: dict[str, Any]) -> set[str]:
    out = set(row.get("hold_reasons") or [])
    if isinstance(row.get("direction_file"), dict) and row["direction_file"].get("reason"):
        out.add(str(row["direction_file"]["reason"]))
    return out


def _neden_tutuyor(beklenen: str, row: dict[str, Any]) -> bool:
    if not beklenen:
        return True
    return any(beklenen in n or n in beklenen for n in _nedenler(row))


def _durum_satiri(row: dict[str, Any]) -> dict[str, Any]:
    return {"transaction_date": row.get("transaction_date"), "amount_cents": row.get("amount_cents"), "type": row.get("type"),
            "balance_cents": row.get("balance_cents"), "currency": row.get("currency"), "description": row.get("description")}


# ── değerlendirme ─────────────────────────────────────────────────────────────

def degerlendir(kimlik: str, sonuc: dict[str, Any]) -> list[str]:
    """Sorunların listesi; her biri 'SINIF: ...' ile başlar. Boş liste = dosya beklendiği gibi okundu."""
    bek = FIXTURELER[kimlik]["beklenen"]
    sorun: list[str] = []
    kabul, bekleyen = sonuc["kabul"], sonuc["bekleyen"]

    if bek["sonuc"] == "red":
        if kabul or bekleyen:
            sorun.append(f"SESSIZ: okunamaz dosyadan {len(kabul)} kabul + {len(bekleyen)} bekleyen satır çıktı")
        if sonuc["ok"] and not bekleyen:
            sorun.append("SESSIZ: okunamaz dosya 'ok' döndü")
        if not sonuc["detay"].strip():
            sorun.append("SESSIZ: okunamaz dosya için kullanıcıya iletilen bir ileti yok")
        return sorun

    # satırları ref ile eşle (aynı ref birden çok kez olabilir: sırayla tüketilir)
    cikti: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    for durum, rows in (("kabul", kabul), ("bekle", bekleyen)):
        for r in sorted(rows, key=lambda x: x.get("file_pos", 0)):
            cikti.setdefault(satir_ref(r) or "?", []).append((durum, r))
    kullanilan: dict[str, int] = {}
    for e in bek["satirlar"]:
        ref = e["ref"]
        i = kullanilan.get(ref, 0)
        kullanilan[ref] = i + 1
        adaylar = cikti.get(ref, [])
        if i >= len(adaylar):
            sorun.append(f"SESSIZ: satır kayboldu {ref}")
            continue
        durum, r = adaylar[i]
        if e["beklenen"] == "kabul":
            if durum != "kabul":
                sorun.append(f"KATI: {ref} kabul bekleniyordu, bekletildi {sorted(_nedenler(r))}")
                continue
            sorun += _satir_dogru(ref, e, r, bek)
        else:
            if durum == "kabul":
                sorun.append(f"GEVSEK: {ref} bekletilmeliydi ({e['neden']}), kabul edildi: {_durum_satiri(r)}")
            elif not _nedenler(r):
                sorun.append(f"SESSIZ: {ref} bekletildi ama nedeni yok")
            elif r.get("currency") and r["currency"] != e["para"] and bek["para_belirtilen"]:
                sorun.append(f"SESSIZ: {ref} bekletilen satırın para birimi {r['currency']}, beklenen {e['para']}")
            elif not _neden_tutuyor(e["neden"], r):
                sorun.append(f"ETIKET: {ref} bekletme nedeni {sorted(_nedenler(r))}, beklenen {e['neden']}")
    fazla_kabul = [r for ref, lst in cikti.items() for d, r in lst[kullanilan.get(ref, 0):] if d == "kabul"]
    for r in fazla_kabul:
        sorun.append(f"SESSIZ: beklenmeyen kabul edilmiş satır (altbilgi/başlık/yinelenen?): {_durum_satiri(r)}")

    # (b) sayım
    sayim = sonuc["sayim"]
    if sayim is not None:
        if sayim.get("unaccounted"):
            sorun.append(f"SESSIZ: {sayim['unaccounted']} satır hesaba katılamadı: {sayim}")
        if sayim.get("emitted") is not None and sayim["emitted"] != len(kabul) + len(bekleyen):
            sorun.append(f"SESSIZ: okuyucu {sayim['emitted']} satır çıkardı, kabul+bekleyen {len(kabul) + len(bekleyen)}")
    if len(bek["satirlar"]) > len(kabul) + len(bekleyen):
        sorun.append(f"SESSIZ: {len(bek['satirlar'])} veri satırından {len(kabul) + len(bekleyen)} tanesi kaldı")

    # sayfa bildirimleri: atlanan tekrar sayfaların satırları sayılır ve söylenir
    bildirimler = " ".join(str(n) for n in (sayim or {}).get("notes", []))
    if "atlanan_sayfa_satiri" in bek and (sayim or {}).get("sheet_skipped") != bek["atlanan_sayfa_satiri"]:
        sorun.append(f"SESSIZ: atlanan sayfa satırı {(sayim or {}).get('sheet_skipped')}, beklenen {bek['atlanan_sayfa_satiri']}")
    for parca in bek.get("not_icerir", []):
        if parca not in bildirimler:
            sorun.append(f"SESSIZ: kullanıcıya söylenmedi: {parca!r} (bildirimler: {bildirimler!r})")

    # toplamlar
    giris = sum(r["amount_cents"] for r in kabul if r.get("type") == "income")
    cikis = sum(r["amount_cents"] for r in kabul if r.get("type") == "expense")
    if (giris, cikis) != (bek["toplam_giris_kurus"], bek["toplam_cikis_kurus"]):
        sorun.append(f"SESSIZ: kabul toplamı giriş/çıkış {giris}/{cikis}, beklenen {bek['toplam_giris_kurus']}/{bek['toplam_cikis_kurus']}")

    sorun += _bakiye_denetimi(bek, kabul, bekleyen, sayim)
    sorun += _nakit_denetimi(bek, kabul)
    return sorun


def _satir_dogru(ref: str, e: dict[str, Any], r: dict[str, Any], bek: dict[str, Any]) -> list[str]:
    s: list[str] = []
    if str(r.get("transaction_date") or "")[:10] != e["tarih"]:
        s.append(f"SESSIZ: {ref} tarih {r.get('transaction_date')}, beklenen {e['tarih']}")
    if r.get("amount_cents") != e["tutar_kurus"]:
        s.append(f"SESSIZ: {ref} tutar {r.get('amount_cents')}, beklenen {e['tutar_kurus']}")
    if r.get("type") != e["yon"]:
        s.append(f"SESSIZ: {ref} yön {r.get('type')}, beklenen {e['yon']}")
    if e["aciklama"] not in str(r.get("description") or ""):
        s.append(f"SESSIZ: {ref} açıklama değişti: {r.get('description')!r}, beklenen {e['aciklama']!r}")
    if bek["bakiye_sutunu"] and r.get("balance_cents") is not None and r["balance_cents"] != e["bakiye_kurus"]:
        s.append(f"SESSIZ: {ref} bakiye {r['balance_cents']}, beklenen {e['bakiye_kurus']}")
    if bek["para_belirtilen"]:
        if r.get("currency") != e["para"]:
            s.append(f"SESSIZ: {ref} para birimi {r.get('currency')}, beklenen {e['para']}")
    elif not r.get("currency_assumed"):
        s.append(f"SESSIZ: {ref} para birimi dosyada yok ama 'varsayılan' diye işaretlenmedi ({r.get('currency')})")
    return s


def _bakiye_denetimi(bek: dict[str, Any], kabul: list[dict[str, Any]], bekleyen: list[dict[str, Any]], sayim: Any) -> list[str]:
    if not bek["bakiye_sutunu"] or not kabul:
        return []
    s: list[str] = []
    hepsi = sorted([*kabul, *bekleyen], key=lambda x: x.get("file_pos", 0))
    kapanis = closing_balance(hepsi) if not bekleyen else None
    kanit = assess(hepsi, sayim)
    if bek["zincir"] == "tutarli":
        if bekleyen:
            return s     # bekleyen satır varken zincir kasıtlı olarak ispatlanmaz (statement_whole ayrı işler)
        if kapanis is None or kapanis["balance_cents"] != bek["kapanis_kurus"]:
            s.append(f"SESSIZ: kapanış bakiyesi {kapanis}, beklenen {bek['kapanis_kurus']} (kanıt: {kanit['state']}: {kanit['reason']})")
        if kanit["state"] == "unverified":
            s.append(f"KATI: bakiye zinciri tutarlı ama doğrulanmadı: {kanit['reason']}")
        genis = statement_extent(hepsi)
        if genis and "opening_cents" in genis and bek["acilis_kurus"] is not None and genis["opening_cents"] != bek["acilis_kurus"]:
            s.append(f"SESSIZ: açılış bakiyesi {genis['opening_cents']}, beklenen {bek['acilis_kurus']}")
        # (c) açılış + hareketler = kapanış, kaynak verinin kendisinde
        net = sum(r["amount_cents"] if r["type"] == "income" else -r["amount_cents"] for r in kabul)
        if bek["acilis_kurus"] is not None and bek["acilis_kurus"] + net != bek["kapanis_kurus"]:
            s.append(f"SESSIZ: açılış {bek['acilis_kurus']} + hareketler {net} != kapanış {bek['kapanis_kurus']}")
    elif bek["zincir"] == "kopuk":
        if kapanis is not None:
            s.append(f"SESSIZ: zincir kopukken kapanış bakiyesi bildirildi: {kapanis}")
        if kanit["state"] == "verified":
            s.append("SESSIZ: zincir kopukken ekstre 'doğrulandı' dendi")
        elif not kanit["reason"]:
            s.append("SESSIZ: zincir kopuk ama kullanıcıya nedeni söylenmedi")
    elif bek["zincir"] == "kismi":
        if kapanis is not None and kapanis["balance_cents"] != bek["kapanis_kurus"]:
            s.append(f"SESSIZ: kısmi zincirde kapanış {kapanis}, beklenen {bek['kapanis_kurus']}")
    return s


def _nakit_denetimi(bek: dict[str, Any], kabul: list[dict[str, Any]]) -> list[str]:
    """(e) kabul edilen kümeden aylık net nakit akışı = üretecin kabul ettiği satırlardan hesaplanan."""
    gercek = [{"transaction_date": e["tarih"], "amount_cents": e["tutar_kurus"], "type": e["yon"], "currency": e["para"]}
              for e in bek["satirlar"] if e["beklenen"] == "kabul"]
    para = "TRY" if not gercek else gercek[0]["currency"]
    okunan = [{"transaction_date": str(r.get("transaction_date") or "")[:10], "amount_cents": r.get("amount_cents"),
               "type": r.get("type"), "currency": r.get("currency")} for r in kabul]
    farkli_para = {e["currency"] for e in gercek}
    if len(farkli_para) > 1:
        return []     # çok para birimli dosya: aylık seri tek para biriminde toplanır, ayrı test
    if monthly_series(okunan, para) != monthly_series(gercek, para):
        return ["SESSIZ: aylık nakit akışı üretecin hesapladığından farklı"]
    return []


# ── testler ───────────────────────────────────────────────────────────────────

def _parametreler() -> list[Any]:
    out = []
    secili = set(azalt_dosyalar())
    for kimlik in sorted(FIXTURELER):
        if FIXTURELER[kimlik]["dosya"] not in secili:
            continue
        marks = [pytest.mark.xfail(strict=True, reason=BILINEN_ACIK[kimlik])] if kimlik in BILINEN_ACIK else []
        out.append(pytest.param(kimlik, id=kimlik, marks=marks))
    return out


@pytest.mark.parametrize("kimlik", _parametreler())
async def test_dosya_beklendigi_gibi_okunur(kimlik: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sonuc = await oku(kimlik, tmp_path, monkeypatch)
    sorunlar = degerlendir(kimlik, sonuc)
    assert not sorunlar, f"{kimlik} ({FIXTURELER[kimlik]['aciklama']}):\n" + "\n".join(sorunlar[:12])


def test_bilinen_acik_listesinde_olmayan_dosya_yok() -> None:
    assert set(BILINEN_ACIK) <= set(FIXTURELER)


def test_derlem_ureteccle_ayni() -> None:
    """Diskteki fixture'lar betikle üretilenle aynı: elle değiştirilmiş fixture olmaz."""
    spec = importlib.util.spec_from_file_location("sentetik_ekstre_uret", URETEC)
    assert spec and spec.loader
    modul = importlib.util.module_from_spec(spec)
    sys.modules["sentetik_ekstre_uret"] = modul     # dataclass'lar modülü sys.modules'ta arar
    spec.loader.exec_module(modul)
    farkli = [x.kimlik for x in modul.fixtureler()
              if not (KLASOR / f"{x.kimlik}.{x.uzanti}").exists()
              or not modul.ayni_mi((KLASOR / f"{x.kimlik}.{x.uzanti}").read_bytes(), x.veri, x.uzanti)]
    assert not farkli, f"üreteçle uyuşmayan fixture: {farkli}; `python backend/scripts/sentetik_ekstre_uret.py` çalıştırın"
    assert (KLASOR / "manifest.json").read_text(encoding="utf-8") == modul.manifest_json(modul.fixtureler())


def test_her_fixture_sentetik_diye_isaretli() -> None:
    assert MANIFEST["etiket"] == "sentetik, gerçek banka dosyasından doğrulanmadı"
    assert all(v["etiket"] == MANIFEST["etiket"] for v in FIXTURELER.values())


# ── (e) nakit ve nakit pisti ─────────────────────────────────────────────────

def _pist(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Satırlardan nakit pisti: aylık seri (tüm aylar tam sayılır), kapanış bakiyesi ve `compute_runway`."""
    seri = [{**m, "complete": True} for m in monthly_series(rows, "TRY")]
    kapanis = closing_balance(rows)
    acilis = opening_of({"balance_cents": kapanis["balance_cents"], "date": kapanis["date"], "basis": "known"},
                        date.fromisoformat(str(kapanis["date"])[:10]), []) if kapanis else None
    return {"seri": seri, "kapanis": kapanis, "pist": compute_runway(acilis, {"monthly_series": seri}, "TRY")}


async def test_nakit_pisti_kabul_edilen_kumeden_uretecin_hesabiyla_ayni(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    kimlik = "hacim_800_satir"
    sonuc = await oku(kimlik, tmp_path, monkeypatch)
    assert not sonuc["bekleyen"]
    okunan = [{"transaction_date": str(r["transaction_date"])[:10], "amount_cents": r["amount_cents"], "type": r["type"],
               "currency": r["currency"], "balance_cents": r["balance_cents"]} for r in sonuc["kabul"]]
    bek = FIXTURELER[kimlik]["beklenen"]
    gercek = [{"transaction_date": e["tarih"], "amount_cents": e["tutar_kurus"], "type": e["yon"], "currency": e["para"],
               "balance_cents": e["bakiye_kurus"]} for e in bek["satirlar"]]
    a, b = _pist(okunan), _pist(gercek)
    assert a == b
    assert a["kapanis"]["balance_cents"] == bek["kapanis_kurus"]
    assert len(a["seri"]) >= 12 and a["pist"]["status"] in {"computed", "not_burning"}



# ── dosya sinyalleri: birim ───────────────────────────────────────────────────

@pytest.mark.parametrize(("hucreler", "beklenen"), [
    (["25/02/2026", "02/02/2026"], "gun_once"),
    (["02/25/2026", "03/02/2026"], "ay_once"),
    (["02/03/2026", "04/05/2026"], "belirsiz"),
    (["25/02/2026", "10-15-30"], "celiskili"),                 # "10-15-30" hücresi tarih biçiminde: ay-önce kanıtı (tarih sütununda)
    (["25/02/2026", "02/25/2026"], "celiskili"),
    (["03.02.2026", "2026-02-03"], "belirsiz"),      # noktalı ve ISO tarih sırayı etkilemez
])
def test_tarih_sirasi_dosyanin_kanitindan(hucreler: list[str], beklenen: str) -> None:
    assert tarih_sirasi(hucreler) == beklenen



def test_belirsiz_tarih_tahmin_edilmez_kanitli_olan_okunur() -> None:
    assert tarih_hucresi("02/03/2026", "belirsiz") == (None, "02/03/2026")
    assert tarih_hucresi("02/03/2026", "gun_once") == ("2026-03-02", None)
    assert tarih_hucresi("02/03/2026", "ay_once") == ("2026-02-03", None)
    assert tarih_hucresi("05/05/2026", "belirsiz") == ("2026-05-05", None)     # iki okuma aynı gün
    assert tarih_hucresi("02/03/2026", "celiskili") == (None, "02/03/2026")
    assert tarih_hucresi("25/02/2026", "ay_once") == (None, None)               # kanıtlanan sıraya uymuyor: okunamadı
    # iki haneli yıl (eğik çizgili/tireli): 20yy okunur (sıra yine kanıtla); "99" 2099 diye uydurulmaz
    assert tarih_hucresi("03/02/26", "gun_once") == ("2026-02-03", None)
    assert tarih_hucresi("03/02/26", "belirsiz") == (None, "03/02/26")
    assert tarih_hucresi("31/12/99", "gun_once") == (None, None)
    assert tarih_hucresi("31-12-99", "belirsiz") == (None, None)
    assert tarih_hucresi("04.02.2026 10:15:30", "belirsiz")[0] == "2026-02-04T10:15:30"


@pytest.mark.parametrize(("hucre", "ondalik", "gecersiz"), [
    ("1.234,567", None, True), ("12,3456", None, True), ("0,500", None, False), ("0.500", None, False), ("0,505", None, True),
    ("1.234,56", None, False), ("1.234", None, False), ("1,234", None, False), ("12.50", None, False),
    ("12,500", ",", False),      # virgül ondalık kanıtlı: 12,50 (sıfırla biten 3 hane, ×1000 değil)
    ("12,567", ",", True),
    ("1,5E+06", None, True), ("1.234.5", None, True), ("12..50", None, True), ("12345678901234567", None, True),
    ("5,437", ",", True),        # virgül ondalık kanıtlı ve 3 anlamlı hane: kuruş değil, bekler
    ("5,437", ".", False),       # dosya noktanın ondalık olduğunu kanıtlıyor: virgül binlik
    ("1.234", ".", True), ("1.234", ",", False), ("1.234", "celiskili", True),
    (12.345, None, True), (1234.5, None, False), ("-1.234,56 TL", None, False), ("(1.234,56)", None, False),
])
def test_ucten_fazla_kurus_hanesi_yuvarlanmaz(hucre: Any, ondalik: str | None, gecersiz: bool) -> None:
    assert tutar_hassasiyeti_gecersiz(hucre, ondalik) is gecersiz


def test_ondalik_ayraci_dosyanin_kanitindan() -> None:
    assert ondalik_ayraci(["1.234,56", "5,43"]) == ","
    assert ondalik_ayraci(["1,234.56", "12.5"]) == "."
    assert ondalik_ayraci(["1.234", "5.000"]) is None
    assert ondalik_ayraci(["12,5", "3.50"]) == "celiskili"


# ── girişler: kodlama, satır sonu, yönlendirme ─────────────────────────────────

def test_utf16_bom_ve_satir_sonu_metne_cozulur() -> None:
    from app.services.sheet_child import metin_coz

    metin = "Tarih;Açıklama\r\n01.02.2026;İŞLEM ığşüöç\r\n"
    assert metin_coz(b"\xff\xfe" + metin.encode("utf-16-le")) == metin
    assert metin_coz(b"\xfe\xff" + metin.encode("utf-16-be")) == metin
    assert metin_coz(metin.encode("utf-16-le")) == metin                  # BOM'suz: NUL örüntüsünden
    assert metin_coz(metin.encode("cp1254")) == metin
    assert metin_coz(metin.encode("utf-8-sig")) == metin


def test_mt940_artik_taninir_ve_etiketi_soylenir() -> None:
    from app.services.ingest.recognize import KESIN, tani

    bilgi = FIXTURELER["mt940_txt"]
    sonuc = tani((KLASOR / bilgi["dosya"]).read_bytes(), bilgi["dosya"])
    assert sonuc.durum == KESIN and "MT940" in (sonuc.etiket or "")


@pytest.mark.real_currency
async def test_para_birimi_hicbir_yerde_yoksa_TRY_varsayilmaz(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Gerçek organizasyon para birimi aramasıyla (onaylı taban para birimi yok): her satır bekler."""
    sonuc = await oku("para_belirtilmemis", tmp_path, monkeypatch)
    assert not sonuc["kabul"] and sonuc["bekleyen"]
    assert all("currency_unknown" in r["hold_reasons"] for r in sonuc["bekleyen"])
    assert all(not r.get("currency") for r in sonuc["bekleyen"])


@pytest.mark.real_currency
@pytest.mark.parametrize(("kimlik", "para"), [("para_hucrede_usd", "USD"), ("para_hucrede_eur_xlsx", "EUR"), ("para_hucrede_simgeler_ve_kodlar", None)])
async def test_hucredeki_para_birimi_taban_para_birimi_olmadan_da_okunur(kimlik: str, para: str | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Tutar hücresinde yazan para birimi satırın para birimidir; taban para birimi yokken de satır bekletilmez, `assumed` olmaz."""
    sonuc = await oku(kimlik, tmp_path, monkeypatch)
    beklenen = {e["ref"]: e["para"] for e in FIXTURELER[kimlik]["beklenen"]["satirlar"]}
    assert not sonuc["bekleyen"] and len(sonuc["kabul"]) == len(beklenen)
    for r in sonuc["kabul"]:
        assert r["currency"] == beklenen[satir_ref(r)] and not r.get("currency_assumed")
        assert para is None or r["currency"] == para


@pytest.mark.real_currency
async def test_kismen_jetonlu_para_birimi_taban_yokken_jetonsuz_satir_bekler(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sonuc = await oku("para_hucrede_usd_ve_jetonsuz", tmp_path, monkeypatch)
    assert [r["currency"] for r in sonuc["kabul"]] == ["USD"]
    assert not sonuc["kabul"][0].get("currency_assumed")
    assert len(sonuc["bekleyen"]) == 1 and not sonuc["bekleyen"][0].get("currency")
    assert sonuc["bekleyen"][0]["hold_reasons"] == ["currency_unreadable"]


_SAYFANIN_KENDI_PARASI = azalt(sorted(k for k in FIXTURELER if k.startswith(("para_sutun_adinda_", "para_adli_sutun_", "para_ust_beyan_", "para_siki_beyan_", "para_iki_adli_sutun_uyumlu", "para_devam_satiri_etiketli"))
                                and "kismen_bos" not in k))
_YANLIS_POZITIF = azalt(sorted(k for k in FIXTURELER if k.startswith("para_yanlis_pozitif_")))
_BEKLEYEN_PARA = azalt(sorted(k for k in FIXTURELER if k.startswith(("para_toplam_satiri_", "para_adsiz_kod_sutunu_", "para_iki_adli_sutun_celisiyor_", "para_alt_etiket_", "para_baslik_gevsek_", "para_yanlis_pozitif_"))
                        and "para_alt_etiket_tl_" not in k))
_KABUL_KALIR = azalt(sorted(k for k in FIXTURELER if k.startswith("para_kabul_kalir_")))


def test_sayfanin_kendi_para_birimi_fixture_leri_var() -> None:
    # derlemin tamamı (varsayılan altküme değil): her grup var ve her biri altkümede temsil ediliyor
    sayilar = {on: sum(k.startswith(on) for k in FIXTURELER) for on in ("para_sutun_adinda_", "para_yanlis_pozitif_", "para_alt_etiket_", "para_kabul_kalir_")}
    assert sayilar["para_yanlis_pozitif_"] >= 80 and sayilar["para_alt_etiket_"] >= 10 and sayilar["para_kabul_kalir_"] >= 6
    assert _SAYFANIN_KENDI_PARASI and _YANLIS_POZITIF and _BEKLEYEN_PARA and _KABUL_KALIR


@pytest.mark.real_currency
@pytest.mark.parametrize("kimlik", _BEKLEYEN_PARA)
async def test_rastlantisal_anma_ya_da_celisen_acik_kaynak_taban_yokken_de_bekler(kimlik: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """VARSAYIM KORUMASI ve rastlantısal anma: açık kaynak yoksa ve sayfada (hareket hücreleri dışında) başka bir para birimi anılıyorsa satırlar
    taban yokken de `currency_unreadable` ile bekler; hiçbiri kabul edilmez, hiçbirine para birimi yazılmaz."""
    sonuc = await oku(kimlik, tmp_path, monkeypatch)
    beklenen = {e["ref"] for e in FIXTURELER[kimlik]["beklenen"]["satirlar"]}
    hareketler = [r for r in sonuc["bekleyen"] if satir_ref(r) in beklenen and r.get("transaction_date")]
    assert not sonuc["kabul"] and len(hareketler) == len(beklenen)
    # (başka sayfadaki beyanı yalnız ana dalın oracle'ı görür; taban yokken de sorulur: satır `currency_unreadable` ile bekler, `currency_unknown`
    # ile değil, çünkü şirket para birimi onaylanınca `currency_unknown` satırlar o para birimiyle serbest kalır)
    neden = ("currency_unreadable",)
    assert all(any(n in r["hold_reasons"] for n in neden) and not r.get("currency") for r in hareketler)


@pytest.mark.parametrize("kimlik", _BEKLEYEN_PARA)
async def test_varsayim_korumasi_taban_varken_de_bekletir_asla_assumed_kabul_etmez(kimlik: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sonuc = await oku(kimlik, tmp_path, monkeypatch)
    beklenen = {e["ref"] for e in FIXTURELER[kimlik]["beklenen"]["satirlar"]}
    assert not [r for r in sonuc["kabul"] if satir_ref(r) in beklenen]
    assert all("currency_unreadable" in r["hold_reasons"] for r in sonuc["bekleyen"] if satir_ref(r) in beklenen and r.get("transaction_date"))


@pytest.mark.parametrize("kimlik", _KABUL_KALIR)
async def test_koruma_disinda_kalan_lira_ekstresi_taban_TRY_assumed_kabul(kimlik: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Hareket satırlarının kendi hücrelerindeki anma (açıklamada 'USD ALIŞ', tek 'Not' hücresi) ana dal gibi sayılmaz; varsayılanla aynı kod da."""
    sonuc = await oku(kimlik, tmp_path, monkeypatch)
    assert len(sonuc["kabul"]) == 4 and all(r["currency"] == "TRY" and r.get("currency_assumed") for r in sonuc["kabul"])


@pytest.mark.real_currency
@pytest.mark.parametrize("kimlik", _SAYFANIN_KENDI_PARASI)
async def test_sayfanin_kendi_para_birimi_taban_olmadan_da_okunur(kimlik: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Para birimini aynı sayfa söylüyor (sütun adı, tanınmayan para sütunu, tablonun altı): satırlar o para biriminde kabul edilir,
    taban para birimi yokken bekletilmez, `assumed` olmaz."""
    sonuc = await oku(kimlik, tmp_path, monkeypatch)
    para = FIXTURELER[kimlik]["beklenen"]["satirlar"][0]["para"]
    assert len(sonuc["kabul"]) == len(FIXTURELER[kimlik]["beklenen"]["satirlar"]) and all(r["currency"] == para and not r.get("currency_assumed") for r in sonuc["kabul"])


async def test_sayfanin_kendi_para_birimi_taban_varken_de_tabana_donmez(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for kimlik in _SAYFANIN_KENDI_PARASI:
        sonuc = await oku(kimlik, tmp_path, monkeypatch)
        para = FIXTURELER[kimlik]["beklenen"]["satirlar"][0]["para"]
        assert all(r["currency"] == para and not r.get("currency_assumed") for r in sonuc["kabul"]), kimlik


def test_gun_ay_kaniti_baska_sayfadan_alinmaz() -> None:
    """B2: kanıt yalnız aynı sayfanın işlem tarihi sütunundan gelir; sayfalar arası kanıt yolu kodda yok."""
    import inspect

    from app.services.ingest import recognize
    from app.services.ingest.dosya_sinyalleri import satirlari_coz

    assert "ek_tarihler" not in inspect.signature(satirlari_coz).parameters
    assert "ek_tarihler" not in inspect.signature(recognize.standart_csv).parameters
    assert not hasattr(recognize, "tarih_hucreleri")


@pytest.mark.parametrize("kimlik", ["tarih_belirsiz_gg_aa", "sayi_ucondalik_gecersiz", "tarih_gg_aa_yyyy_egik", "banka_garanti_csv"])
async def test_normallestirilmis_dosya_ayni_sonucu_verir(kimlik: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """/baglan ve sayfa yükleme yolu dosyayı önce `standart_csv` ile yeniden yazar (ekle._finansal_ekle): bekleyen
    satır orada da bekler, kabul edilen aynı kalır."""
    from app.services.ingest.recognize import standart_csv, tabloyu_sec
    from app.services.ingest.schemas import BANKA_EKSTRESI

    bilgi = FIXTURELER[kimlik]
    ham = (KLASOR / bilgi["dosya"]).read_bytes()
    tablo = tabloyu_sec(ham, bilgi["dosya"], BANKA_EKSTRESI)
    assert tablo is not None
    yeni = tmp_path / "normallesmis"
    yeni.mkdir()
    (yeni / "document.csv").write_bytes(standart_csv(tablo, BANKA_EKSTRESI)[0].encode("utf-8"))
    FIXTURELER["_n"] = {**bilgi, "dosya": "../normallesmis/document.csv"}
    try:
        async def model_yok(*_a: Any, **_k: Any) -> list[dict[str, Any]]:
            return []

        monkeypatch.setattr("app.agents.data_ingestion._extract_transactions_with_llm", model_yok)
        sonuc = await run_data_ingestion({"file_path": str(yeni / "document.csv"), "file_type": "csv", "job_id": "j"}, AgentRunConfig())
    finally:
        FIXTURELER.pop("_n", None)
    patch = sonuc.patch or {}
    ilk = await oku(kimlik, tmp_path, monkeypatch)
    ikinci = {"kabul": list(patch.get("transactions") or []), "bekleyen": list(patch.get("held_transactions") or [])}
    assert len(ikinci["kabul"]) == len(ilk["kabul"]) and len(ikinci["bekleyen"]) == len(ilk["bekleyen"])
    assert sorted((r["amount_cents"], str(r["transaction_date"])[:10]) for r in ikinci["kabul"]) == \
        sorted((r["amount_cents"], str(r["transaction_date"])[:10]) for r in ilk["kabul"])


@pytest.mark.parametrize(("hucre", "deger"), [("0,500", 0.5), ("0.500", 0.5), ("1.234", 1234), ("1,234", 1234), ("−1.234,56", -1234.56),
                                               ("12,5", 12.5), ("(1.500,00)", -1500)])
def test_sayi_basi_sifirli_ucluyu_binlik_sanmaz_ve_unicode_eksiyi_okur(hucre: str, deger: float) -> None:
    from app.services.ingest.table import sayi

    assert sayi(hucre) == deger




# ── ikinci inceleme: "tek okuyucu" kuralları (E1–E4) ──────────────────────────

_INGEST = Path(__file__).resolve().parents[1] / "app" / "services" / "ingest"
# feed.py: bağlayıcı/ERP/e-fatura besleme yolu; banka ekstresi değil, kendi `money_text` denetimleriyle (ayrı sözleşme).
_ESKI_KURAL_IZNI = {"feed.py"}
_ESKI_KURAL = {"parse_money", "signed_money"}


def test_mimari_ekstre_yolunda_hucre_basina_eski_tutar_kurali_cagrilmaz() -> None:
    """Bir ekstrenin tutar hücreleri TEK rutinden (dosya_sinyalleri.satirlari_coz) geçer: ingest altındaki hiçbir modül
    (feed.py hariç) eski hücre-başına kuralı (`parse_money`, `signed_money`) içe aktaramaz ya da çağıramaz."""
    import ast

    ihlal: list[str] = []
    for yol in sorted(_INGEST.glob("*.py")):
        if yol.name in _ESKI_KURAL_IZNI:
            continue
        for dugum in ast.walk(ast.parse(yol.read_text(encoding="utf-8"))):
            ad = (dugum.id if isinstance(dugum, ast.Name) else dugum.attr if isinstance(dugum, ast.Attribute)
                  else [a.name for a in dugum.names] if isinstance(dugum, ast.ImportFrom) else None)
            adlar = ad if isinstance(ad, list) else [ad]
            if _ESKI_KURAL & {a for a in adlar if a}:
                ihlal.append(f"{yol.name}:{getattr(dugum, 'lineno', '?')}")
    assert not ihlal, f"ekstre yolunda eski tutar kuralı: {ihlal}"


def test_mimari_ekstre_okuyucusu_tek_rutini_cagirir() -> None:
    """`_try_parse_csv` (tablo okuyucusu, genel CSV ve yükleme sonrası yeniden okuma hepsi onu çağırır) satırları
    `satirlari_coz` ile okur; ondan önce hiçbir yol hücreyi kendi başına yorumlamaz."""
    kaynak = (_INGEST / "rows.py").read_text(encoding="utf-8")
    assert "satirlari_coz(rows," in kaynak
    assert kaynak.count("def _try_parse_csv") == 1


def _tutar_basliklari() -> list[str]:
    from app.parsers.direction import AMOUNT_VALUE_COLUMNS

    return sorted(AMOUNT_VALUE_COLUMNS)


@pytest.mark.parametrize("baslik", _tutar_basliklari())
def test_her_tutar_sutunu_dosyanin_ondalik_ayracini_uygular(baslik: str) -> None:
    """`direction`ın bildiği HER tutar başlığı (giden tutar, ödeme tutarı, borç, miktar, bakiye, ...) aynı kuralı alır:
    virgül ondalık kanıtlı dosyada '12,500' = 12,50; bilimsel gösterim bekler; ×1000 yok."""
    from app.services.ingest.dosya_sinyalleri import BELIRSIZ_TUTAR_SUTUNU, satirlari_coz

    satirlar = [{baslik: "1.234,56"}, {baslik: "12,500"}, {baslik: "850,000"}, {baslik: "1,5E+06"}]
    satirlari_coz(satirlar)
    assert [s[baslik] for s in satirlar[:3]] == ["1234.56", "12.5", "850"]
    assert BELIRSIZ_TUTAR_SUTUNU not in satirlar[1] and BELIRSIZ_TUTAR_SUTUNU not in satirlar[2]
    assert satirlar[3][BELIRSIZ_TUTAR_SUTUNU] == "1,5E+06"


def test_tarih_kaniti_hareket_olmayan_satirdan_gelmez() -> None:
    """Açılış/toplam satırı (atla) ne kanıt olur ne değişir; kanıt yalnız işlem tarihi sütunundan gelir."""
    from app.services.ingest.dosya_sinyalleri import BELIRSIZ_TARIH_SUTUNU, satirlari_coz

    satirlar = [{"islem tarihi": "25/01/2026", "aciklama": "Devreden Bakiye"}, {"islem tarihi": "03/01/2026", "aciklama": "R001"}]
    satirlari_coz(satirlar, frozenset({0}))
    assert satirlar[0]["islem tarihi"] == "25/01/2026"
    assert satirlar[1]["islem tarihi"] == "" and satirlar[1][BELIRSIZ_TARIH_SUTUNU] == "03/01/2026"
    # başka bir sütundaki (açıklama, referans, vb.) tarih benzeri metin kanıt değildir
    satirlar = [{"islem tarihi": "03/01/2026", "aciklama": "Oluşturma 25/01/2026", "referans": "25/01/2026"}]
    satirlari_coz(satirlar)
    assert satirlar[0][BELIRSIZ_TARIH_SUTUNU] == "03/01/2026"
    # sütunun kendi kanıtı karar verir
    satirlar = [{"islem tarihi": "25/01/2026"}, {"islem tarihi": "03/01/2026"}]
    satirlari_coz(satirlar)
    assert [s["islem tarihi"] for s in satirlar] == ["2026-01-25", "2026-01-03"]


def test_tablo_okuyucusu_baslik_ustu_metni_gun_ay_kaniti_olarak_sunmaz() -> None:
    from app.services.ingest.table import Tablo

    assert "donem_metni" not in Tablo.__dataclass_fields__


@pytest.mark.real_currency
@pytest.mark.parametrize("kimlik", ["para_alt_etiket_tl_csv", "para_alt_etiket_tl_xlsx"])
async def test_alttaki_tl_etiketi_taban_yokken_bekler(kimlik: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sonuc = await oku(kimlik, tmp_path, monkeypatch)
    hareketler = [r for r in sonuc["bekleyen"] if satir_ref(r) in {"R001", "R002", "R003", "R004"}]
    assert not sonuc["kabul"] and len(hareketler) == 4
    assert all("currency_unreadable" in r["hold_reasons"] for r in hareketler)


@pytest.mark.real_currency
@pytest.mark.parametrize("kimlik", azalt([k for k in FIXTURELER if k.startswith("para_adli_sutun_kismen_bos_")]))
async def test_adli_para_sutununda_bos_hucre_taban_yokken_de_bekler(kimlik: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sonuc = await oku(kimlik, tmp_path, monkeypatch)
    assert sorted(satir_ref(r) for r in sonuc["kabul"]) == ["R001", "R002", "R004"] and all(r["currency"] == "USD" for r in sonuc["kabul"])
    assert [satir_ref(r) for r in sonuc["bekleyen"]] == ["R003"] and "currency_unreadable" in sonuc["bekleyen"][0]["hold_reasons"]
    assert not sonuc["bekleyen"][0].get("currency")
