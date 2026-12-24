# Ekstre okuma karnesi

Banka ekstresi okumanın doğruluğunu sayıyla ölçer. Okuma kodunu değiştirmez.

## Koşmak

`backend/` klasöründen:

```bash
python -m tests.karne                      # tablo ekrana, karne.json + karne.md .gecici/karne altına
python -m tests.karne --dosyalar           # üretilen kurgu ekstreleri de yazar (elle açıp bakmak için)
python -m tests.karne --vaka csv_ters_sirali
python -m pytest tests/karne -q            # CI'da koşan hâli
```

Ağ, model ve geliştirici veritabanı kullanılmaz. Dosyalar yükleme sayfasının önizleme kapısından
(`app/api/veri_onizleme.onizle`) geçer; hiçbir şey kaydedilmez.

`tests/karne` testleri her dosyayı gerçek okuma hattından geçirir; yüklü bir geliştirici makinesinde yaklaşık 7 dakika sürdü
(CI süresi ölçülmedi).

## Sayılar ne demek

| Sınıf | Anlamı | Sessiz mi |
|---|---|---|
| doğru | kabul edildi; tarih, tutar, yön, para birimi doğru | |
| yanlış kabul | toplamlara giriyor ama bu dörtten biri yanlış (ya da sorulmalıydı) | **evet** |
| kayıp | ne kabulde ne beklemede | **evet** |
| uydurma | dosyada hareket olmayan bir satır kabul edildi | **evet** |
| varsayım yanlış | kabul edildi; dosya para birimi yazmadığı için şirketinki varsayıldı (etiketli) ve yanlış | hayır, ama toplamda |
| bekleyen uydurma | toplam/devir satırı hareket gibi soru listesinde; onaylanırsa girer | hayır, ama riskli |
| soruldu, yanlış | insana soruluyor ama ekranda yanlış bir değer duruyor | hayır, ama riskli |
| soruldu | insana soruluyor (ya da dosya açıkça reddedildi) | hayır |

Sıra önemlidir: sessiz yanlış, "emin değilim"den çok daha kötüdür.

"Bakiye kontrolü": `yakaladi` (sorun vardı, "tutmuyor" dendi), `kacirdi` (sorun vardı, "tutuyor" dendi),
`soylemedi` (sorun vardı, bakiye için bir şey denmedi), `yanlis_alarm`, `dogru_tutuyor`, `kontrol_yok`.

Açıklama ve bakiye sütunu "alan doğruluğu"nda sayılır ama bir satırı "yanlış" yapmaz.

## Testler nasıl davranır

`tests/karne/test_ekstre_karnesi.py` her vaka için iki şeyi ayrı ayrı sınar: **sessiz yanlış yok** ve **tam okunuyor**.
Bugün geçmeyenler `BILINEN` sözlüğünde nedenleriyle `xfail(strict=True)`dir. Okuma düzeltilince test "beklenmedik
biçimde geçti" diye kırmızı olur: o satırı `BILINEN`den silin.

## Gerçek ekstre eklemek

Gerçek dosya depoya **yalnız anonimleştirilmiş** girer. Her vaka bir klasör:

```
backend/tests/karne/gercek/<ad>/
    ekstre.xlsx          # anonimleştirilmiş dosya
    beklenen.json        # doğru cevap, ELLE yazılır
```

```json
{
  "dosya": "ekstre.xlsx",
  "zorluk": "Banka C, vadesiz TL, internet şubesi dışa aktarımı",
  "taban": "TRY",
  "acilis_kurus": 10000000,
  "kapanis_kurus": 10250000,
  "satirlar": [
    {"tarih": "2026-03-02", "tutar_kurus": 250000, "yon": "income", "para": "TRY",
     "aciklama": "MUSTERI A HAVALE", "bakiye_kurus": 10250000}
  ],
  "bilinen_hata": {"sessiz": "yalnız bugün geçmiyorsa: nedeni", "tam": "nedeni"}
}
```

- `beklenen.json`, sistemin çıktısından kopyalanmaz. Dosyayı açıp elle yazın; yoksa karne hatayı doğru sayar.
- `tutar_kurus` her zaman pozitiftir; yönü `yon` söyler. `bakiye_kurus` dosyada yoksa yazmayın.
- Dosyada okunamayacak kadar bozuk bir hücre varsa o satıra `"sorulmali": true` koyun.
- Açılış/kapanış bilinmiyorsa `null` bırakın; tahmin yazmayın.
- Klasör ve dosya adında banka, kişi ya da şirket adı olmasın.

## Anonimleştirme kuralları

1. **Biçim aynen kalır:** sütun sırası ve adları, ayraç, kodlama, tarih ve sayı yazımı, boş satırlar, üst/alt
   bilgi satırlarının yeri. Karnenin ölçtüğü budur.
2. **Kimlik değişir:** kişi ve şirket adları (`MUSTERI A`, `TEDARIKCI B`), IBAN ve hesap numarası (aynı uzunlukta
   sıfırlar), VKN/TCKN, telefon, e-posta, adres, şube, müşteri numarası, dekont/referans numaraları (aynı uzunlukta
   uydurma rakam), banka adı ve logosu.
3. **Tutarlar değişir:** her tutarı yeni bir değerle değiştirin; basamak sayısı ve kuruş yazımı benzer kalsın, sonra
   bakiye sütununu, açılış/kapanış ve toplam satırlarını yeni tutarlara göre yeniden hesaplayın (zincir tutmalı).
4. **Açıklama kalıbı kalır:** "EFT", "POS", "DEVİR" gibi işlem sözcükleri ve satır sonları korunur; Türkçe
   karakterli ad yerine Türkçe karakterli uydurma ad yazın.
5. **Dosyanın gizli yerleri:** XLSX/XLS'te gizli sayfa, yorum, belge özellikleri (yazar, şirket), gizli sütun ve
   satırlar temizlenir. Emin değilseniz değerleri yeni bir dosyaya taşıyın (biçim değişiyorsa vakayı ona göre adlandırın).
6. Commit'ten önce dosyayı metin olarak açıp gerçek ad, IBAN ve tutar arayın; ikinci bir kişi de baksın.

Anonimleştirilemiyorsa dosya depoya girmez: depo dışında bir klasörde tutun ve geçici olarak `gercek/` altına
kopyalayıp `python -m tests.karne` ile ölçün, commit etmeden silin.

## Sınırlar

- Kurgu dosyalar gerçek banka düzenlerinin yerine geçmez; hiçbir gerçek dışa aktarım görülmedi.
- PDF ve eski ikili `.xls` varyantı karnede yok.
- Ekran metinleri ölçülmez; yalnız önizleme yanıtındaki kodlar (uyarı, bekleme nedeni, mutabakat) kaydedilir.
