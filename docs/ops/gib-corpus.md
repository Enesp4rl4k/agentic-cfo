# GİB korpusu (`scripts/fetch_gib_corpus.py`)

GİB'in kendi yayımladığı üç paket (UBL-TR 1.2.1 örnek belgeleri, e-Defter paketi, e-Arşiv paketi)
`backend/tests/fixtures/gib_corpus/` altına indirilir. Repoya **konmaz** (`.gitignore`): GİB paketleri
sürümler, tree içindeki kopya standarttan sessizce sapar. Depoda yeniden dağıtım izni veren bir not yok.

## Ağ davranışı

- İstek başına 60 sn zaman aşımı; ağ hatasında (zaman aşımı, bağlantı reddi/kopması, HTTP 408/429/5xx)
  en çok 5 deneme, 3-6-12-24 sn üstel bekleme + rastgele sapma, toplam 300 sn bütçe. Her deneme Türkçe loglanır.
- Tekrar denenmeyen kalıcı hatalar: HTTP 404/403, bozuk zip, SHA-256 uyuşmazlığı. Bunlar hemen exit 1.
- `ubl_tr` ve `e_arsiv` (adında sürüm olan arşivler) SHA-256 ile sabitlenir. `e_defter` sürümsüz adlı olduğu
  için sabitlenmez; indirilen hash'i loga yazılır. GİB bir paketi gerçekten yeniden yayımlarsa:
  yeni arşivi incele, `PACKAGES` içindeki hash'i bilerek güncelle.
- 2026-12-24: `ubl_tr` sabiti güncellendi (GİB iki örnek belge ekledi: `TMC_eArsiv.xml`, `TMC_eFatura.xml`;
  43 → 45 belge, diğer 67 dosya bayt bayt aynı).
- Mevcut paket yeniden indirilmez (`--force` hariç). Paket dizinindeki `.sha256` dosyası hangi arşivden
  çıkarıldığını tutar; sabitlenen hash'ten farklıysa paket yenilenir.
- **Çıkış kodu:** tüm retry'lar bittikten sonra ağ hatası da exit 1'dir. Korpus testleri paket yoksa
  *atlanır*; CI'da sessizce atlanan bir uygunluk kapısı yeşil görünür, bunu istemiyoruz. Log sonunda
  `Özet` tablosu ve `Paket alınamadı: ...` satırı hangi paketin eksik olduğunu söyler. Geçici GİB kesintisinde
  job'u yeniden çalıştırmak yeterlidir.

## Yerelde önceden yükleme (çevrimdışı / GİB erişilemezken)

Üç arşivi (adresler `PACKAGES` içinde) bir tarayıcıyla indirip her birini kendi dizinine açın:

```
backend/tests/fixtures/gib_corpus/ubl_tr/     <- UBL-TR1.2.1_Paketi.zip içeriği
backend/tests/fixtures/gib_corpus/e_defter/   <- e-Defter_Paketi.zip içeriği
backend/tests/fixtures/gib_corpus/e_arsiv/    <- earsiv_paket_v1.1_8.zip içeriği
```

`.sha256` işaretçisi olmayan, içinde `.xml`/`.xsd` bulunan dizin geçerli sayılır ve atlanır.
Testler: `cd backend && python -m pytest tests/test_fetch_gib_corpus.py` (ağ gerektirmez).
