"""XLSX: değerler dönüştürülür, biçim (sayı biçimi, birleştirmeler, sütun genişlikleri) aynen kalır; üstveri ve kimlik taşıyan ekler temizlenir.

Temizlenenler: belge özellikleri (yazar, başlık...), hücre notları, bağlantılar, üst/alt bilgi, resim ve grafikler (logo olabilir),
tanımlı adlar. Sayfa adları metin kurallarıyla maskelenir. Formül hücreleri DEĞİŞTİRİLEMEZ: olduğu gibi kalır ve listelenir.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from openpyxl.cell.cell import MergedCell

from .metin import Maskeleyici
from .tablo import Sonuc, donustur


def isle(girdi: Path, cikti: Path, m: Maskeleyici) -> list[tuple[str, Sonuc, int]]:
    """(sayfa adı, sonuç, satır sayısı) listesi. Çıktıyı yazar."""
    wb = load_workbook(girdi)            # formüller korunur; veri_only DEĞİL
    rapor = m.rapor
    sonuclar: list[tuple[str, Sonuc, int]] = []
    for sira, ws in enumerate(wb.worksheets, start=1):
        ad = f"sayfa {sira}"          # gerçek sayfa adı (firma adı olabilir) özete ve şüpheli listesine yazılmaz
        satir_say = ws.max_row or 0
        sutun_say = ws.max_column or 0
        hucreler = [[ws.cell(r, c) for c in range(1, sutun_say + 1)] for r in range(1, satir_say + 1)]
        degerler: list[list[Any]] = []
        formul: set[tuple[int, int]] = set()
        for r, satir in enumerate(hucreler):
            row = []
            for c, h in enumerate(satir):
                if isinstance(h, MergedCell):
                    row.append(None)
                elif h.data_type == "f":
                    formul.add((r, c))
                    row.append(None)
                    rapor.supheli_ekle(ad, r + 1, c + 1, "formül hücresi OLDUĞU GİBİ bırakıldı (içeriği kontrol edin)")
                else:
                    row.append(h.value)
            degerler.append(row)
        sonuc = donustur(degerler, m, ad)
        for r, satir in enumerate(hucreler):
            for c, h in enumerate(satir):
                if isinstance(h, MergedCell) or (r, c) in formul:
                    continue
                yeni = sonuc.satirlar[r][c]
                if yeni != h.value or type(yeni) is not type(h.value):
                    h.value = yeni
                if h.comment is not None:
                    h.comment = None
                    rapor.say("not_silinen")
                if h.hyperlink is not None:
                    h.hyperlink = None
                    rapor.say("baglanti_silinen")
        ws._images = []
        ws._charts = []
        for parca in (ws.oddHeader, ws.oddFooter, ws.evenHeader, ws.evenFooter, ws.firstHeader, ws.firstFooter):
            for yer in (parca.left, parca.center, parca.right):
                yer.text = None
        sonuclar.append((ad, sonuc, satir_say))
    # sayfa adları
    kullanilan: set[str] = set()
    for sira, ws in enumerate(wb.worksheets, start=1):
        m.konum = (f"sayfa {sira}", 0, "sayfa adı")
        yeni = (m.metin(ws.title) or "Sayfa")[:31]
        taban, n = yeni, 1
        while yeni.lower() in kullanilan:
            n += 1
            yeni = f"{taban[: 31 - len(str(n)) - 1]}_{n}"
        kullanilan.add(yeni.lower())
        ws.title = yeni
    for ad in list(wb.defined_names):
        del wb.defined_names[ad]
    p = wb.properties
    for alan in ("title", "subject", "description", "keywords", "category", "lastModifiedBy", "identifier", "contentStatus", "language", "version"):
        setattr(p, alan, None)
    p.creator = "anonim"
    p.created = p.modified = datetime(2000, 1, 1)
    p.lastPrinted = None
    try:
        from openpyxl.packaging.custom import CustomPropertyList

        wb.custom_doc_props = CustomPropertyList()
    except ImportError:    # pragma: no cover
        pass
    wb.save(cikti)
    return sonuclar
