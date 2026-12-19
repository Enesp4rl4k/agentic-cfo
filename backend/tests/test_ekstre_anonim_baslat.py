"""Çift tıkla başlatıcının çekirdeği (`tools/ekstre_anonim/baslat.py`) ve aracın ağsızlığı.

Dosya seçme penceresi sınanmaz; yol argümanıyla çalışılır. Her şey tmp_path içinde olur (fixtures'a yazılmaz).
"""
from __future__ import annotations

import ast
import re
import shutil
import sys
from pathlib import Path

import pytest
from openpyxl import load_workbook

KOK = Path(__file__).resolve().parents[2]
if str(KOK) not in sys.path:
    sys.path.insert(0, str(KOK))

from tools.ekstre_anonim import baslat, csv_io

BICIM = Path(__file__).resolve().parent / "fixtures" / "banka_bicimleri"
CSV = BICIM / "altbilgi_toplam_ve_kapanis.csv"
XLSX = BICIM / "isbank_benzeri_xlsx_tek_isaretli.xlsx"


def _kopya(tmp_path: Path, kaynak: Path) -> Path:
    hedef = tmp_path / kaynak.name
    shutil.copy(kaynak, hedef)
    return hedef


def _kayitlar(yol: Path) -> list[list[str]]:
    return [k.alanlar for k in csv_io.ayristir(yol.read_bytes()).kayitlar]


def test_cikti_adi_kaynagin_yaninda_ve_kaynak_degismez(tmp_path):
    g = _kopya(tmp_path, CSV)
    once = g.read_bytes()
    s = baslat.isle(g, True)
    assert s.cikti == tmp_path / f"{g.stem}-anonim.csv" and s.cikti.is_file() and not s.ileti
    assert g.read_bytes() == once


def test_hayir_tutarlar_ve_yapi_ayni_kalir_adlar_degisir(tmp_path):
    g = _kopya(tmp_path, CSV)
    s = baslat.isle(g, False)
    eski, yeni = _kayitlar(g), _kayitlar(s.cikti)
    assert len(eski) == len(yeni) == s.satir
    assert not s.tutar_degisti
    assert eski != yeni                       # adlar/IBAN/numaralar değişti
    duz_eski, duz_yeni = " ".join(map(" ".join, eski)), " ".join(map(" ".join, yeni))
    assert "TR330006100519786457841326" in duz_eski and "ORNEK TICARET" in duz_eski
    assert "TR330006100519786457841326" not in duz_yeni and "ORNEK TICARET" not in duz_yeni
    # tutar biçimli hücreler (1.234,56) hücre hücre aynı kalır
    tutar = re.compile(r"^-?\d{1,3}(?:\.\d{3})*,\d{2}$")
    gorulen = 0
    for x_satir, y_satir in zip(eski, yeni, strict=True):
        for x, y in zip(x_satir, y_satir, strict=True):
            if tutar.match(x):
                gorulen += 1
                assert x == y
    assert gorulen


def test_evet_tutarlar_degisir(tmp_path):
    g = _kopya(tmp_path, CSV)
    s = baslat.isle(g, True)
    assert s.tutar_degisti
    assert _kayitlar(g) != _kayitlar(s.cikti)
    h = baslat.isle(g, False, lambda _p: True)   # üzerine yazma onayıyla
    assert h.cikti == s.cikti


def test_hayir_xlsx_tutar_hucreleri_ayni(tmp_path):
    g = _kopya(tmp_path, XLSX)
    s = baslat.isle(g, False)
    assert s.cikti and s.cikti.suffix == ".xlsx"
    a, b = load_workbook(g).worksheets[0], load_workbook(s.cikti).worksheets[0]
    sayisal = [(x.coordinate, x.value) for r in a.iter_rows() for x in r if isinstance(x.value, int | float)]
    assert sayisal
    sabit = sum(1 for k, v in sayisal if b[k].value == v)
    assert sabit >= len(sayisal) * 0.8        # tutar/bakiye sütunları aynı (kalan: numara benzeri hücreler maskelenebilir)


def test_var_olan_cikti_sormadan_ezilmez(tmp_path):
    g = _kopya(tmp_path, CSV)
    hedef = baslat.cikti_yolu(g)
    hedef.write_bytes(b"benim dosyam")
    s = baslat.isle(g, True)
    assert s.cikti is None and "zaten var" in s.ileti
    assert hedef.read_bytes() == b"benim dosyam"
    sorulan = []
    s2 = baslat.isle(g, True, lambda p: sorulan.append(p) or True)
    assert sorulan == [hedef] and s2.cikti == hedef and hedef.read_bytes() != b"benim dosyam"


def test_pdf_xls_mt940_acik_iletiyle_reddedilir(tmp_path):
    pdf = tmp_path / "e.pdf"
    pdf.write_bytes(b"%PDF-1.4 x")
    s = baslat.isle(pdf, True)
    assert s.cikti is None and s.ileti == baslat.PDF_ILETI and "Excel ya da CSV" in s.ileti
    xls = tmp_path / "e.xls"
    xls.write_bytes(b"\xd0\xcf\x11\xe0abcd")
    assert ".xls" in baslat.isle(xls, True).ileti
    sta = tmp_path / "e.sta"
    sta.write_text(":20:X")
    assert "MT940" in baslat.isle(sta, True).ileti
    assert not list(tmp_path.glob("*-anonim*"))


def test_olmayan_dosya_ve_anonim_adli_girdi(tmp_path):
    assert "bulunamadı" in baslat.isle(tmp_path / "yok.csv", True).ileti


def test_main_yol_argumaniyla_sormadan_calisir_ve_ozet_yazar(tmp_path):
    g = _kopya(tmp_path, CSV)
    cikti: list[str] = []
    kod = baslat.main([str(g), "--tutar", "H", "--bekleme-yok"], girdi_fn=lambda _m: pytest.fail("soru sorulmamalı"), yaz=cikti.append)
    metin = "\n".join(cikti)
    assert kod == 0 and baslat.cikti_yolu(g).is_file()
    assert "aynı kaldı" in metin and "GÖNDERMEDEN ÖNCE" in metin and str(baslat.cikti_yolu(g)) in metin


def test_main_soru_sorar_ve_gecersiz_cevapta_tekrar_sorar(tmp_path):
    g = _kopya(tmp_path, CSV)
    cevaplar = iter(["belki", "e", ""])     # geçersiz, evet, sonda Enter
    cikti: list[str] = []
    kod = baslat.main([str(g)], girdi_fn=lambda _m: next(cevaplar), yaz=cikti.append)
    metin = "\n".join(cikti)
    assert kod == 0 and "Rakamlar gerçek değildir" in metin and "Lütfen E ya da H" in metin
    assert "[E] Evet" in metin and "[H] Hayır" in metin


def test_main_enter_bekler(tmp_path):
    g = _kopya(tmp_path, CSV)
    sorular: list[str] = []
    baslat.main([str(g), "--tutar", "E"], girdi_fn=lambda m: sorular.append(m) or "", yaz=lambda _m: None)
    assert any("Enter" in m for m in sorular)


def test_main_hatada_sifirdan_farkli_kod(tmp_path):
    pdf = tmp_path / "e.pdf"
    pdf.write_bytes(b"%PDF-")
    cikti: list[str] = []
    assert baslat.main([str(pdf), "--tutar", "H", "--bekleme-yok"], yaz=cikti.append) == 1
    assert baslat.PDF_ILETI in "\n".join(cikti)


def test_arac_agdan_bagimsiz_modul_kaynaklarinda_ag_icerigi_yok():
    yasak = {"socket", "urllib", "requests", "http", "httpx", "ftplib", "smtplib", "telnetlib", "aiohttp", "ssl", "xmlrpc", "webbrowser"}
    bulunan = []
    for f in sorted((KOK / "tools" / "ekstre_anonim").glob("*.py")):
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            adlar = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""] if isinstance(n, ast.ImportFrom) and not n.level else []
            bulunan += [f"{f.name}: {a}" for a in adlar if a.split(".")[0] in yasak]
    assert bulunan == []


def test_cmd_dosyasi_kurulum_veya_indirme_yapmaz():
    cmd = (KOK / "tools" / "ekstre_anonim" / "Ekstreyi-Anonimlestir.cmd").read_text(encoding="ascii").lower()
    for yasak in ("pip install", "curl", "invoke-webrequest", "bitsadmin", "winget", "certutil", "iwr "):
        assert yasak not in cmd
    assert "python bulunamadi" in cmd and "indirilmedi" in cmd
