# İlk gerçek ekstre kontrol listesi

Amaç: sahibi ilk gerçek banka dosyalarını verdiği gün, ürünün çekirdek değerini (nakit durumu ve nakit pisti) ilk kez
GERÇEK veriyle sınamak; bulunan her uyuşmazlığı kayıp ya da sessiz yanlış sayı olmadan, tekrarlanabilir biçimde
raporlamak. Arka plan: `ekstre-destek-matrisi.md` (neyin sentetik sınandığı, hangi tahminlerin kaldığı).

## 0. Önce (dosyayı koda göstermeden)

- [ ] Dosya yalnız sahibin makinesinde ve bu depo DIŞINDA bir klasörde tutulur. Depoya, PR'a, sohbete, ekran
      görüntüsüne GİRMEZ. Aşağıdaki "kırpılmış örnek" dışında hiçbir gerçek veri commit edilmez.
- [ ] Sahibe sor: hangi banka, hesap türü (vadesiz TL / döviz), hangi dışa aktarım ekranı (Excel, CSV, PDF),
      hangi dönem, dosyada görünen son bakiye ve DÖNEM BAŞI bakiye (bankanın kendi ekranından).
- [ ] Kontrol için sahipten iki sayı al: bankanın gösterdiği **kapanış bakiyesi** ve dönem toplam **giriş** ile
      **çıkış** (bankanın "hesap özeti" ekranında genelde vardır). Dosyayı yüklemeden ÖNCE yazılı olsun.

## 1. Kırpılmış (redakte) örneği fixture yapmak (güvenli yol)

Gerçek dosyayı olduğu gibi KOPYALAMA. Aşağıdaki sırayla, sahibin kendi makinesinde ve elle:

1. Dosyayı Excel/Not Defteri'nde aç, **yapıyı bozmadan** kişisel veriyi değiştir:
   - hesap sahibi, IBAN, hesap no, VKN/TCKN, adres, telefon -> sabit uydurma değerler (IBAN yerine `TR33 0006 1005 1978 6457 8413 26`);
   - karşı taraf adları -> `FIRMA-01`, `FIRMA-02`... (her gerçek ad hep AYNI yeni adla; "ş/ğ/İ/ı" içeren adlar
     Türkçe karakteri koruyan uydurma adlara dönüşsün: kodlama hataları gerçek adlarda ortaya çıkar);
   - açıklamadaki fatura/sipariş/ref numaraları -> `R001`, `R002` (her satır için benzersiz, ground truth eşleştirmesi için);
   - **tutarları, işaretleri, tarihleri, bakiyeleri, sütun adlarını, sütun sırasını, ayracı, kodlamayı DEĞİŞTİRME.**
     Tutarı değiştirmek, test ettiğimiz şeyi (sayı okuma) bozar. Tutarlar hassassa: sahip kararı; o zaman tüm tutarları
     AYNI sabit çarpanla (örn. 0,37) çarp ve bakiyeleri aynen yeniden hesapla, böylece zincir ve yön korunur.
2. Dosyayı AYNI biçimde kaydet (Excel'den CSV'ye çevirme: tek başına kodlama ve ayraç değiştirir; yapıyı korumak için
   bankanın verdiği biçimde bırak). Kodlamayı bilmiyorsan bir bayt görüntüleyicide ilk 4 baytı not et
   (`EF BB BF` = UTF-8 BOM, `FF FE` = UTF-16, yoksa büyük olasılıkla Windows-1254).
3. `backend/tests/fixtures/gercek_redakte/` altına `<banka>_<hesap-turu>_<yil-ay>.<uzanti>` adıyla koy ve yanına
   `<ad>.beklenen.json` yaz: `{"acilis_kurus": ..., "kapanis_kurus": ..., "toplam_giris_kurus": ..., "toplam_cikis_kurus": ...,
   "satir_sayisi": ..., "kaynak": "bankanın kendi ekranı", "redakte": true}`. Sentetik derlemin manifestindeki
   satır alanları (ref, tarih, tutar_kurus, yon) bu dosya için de doldurulabilir.
4. Sahibin onayını al: "bu dosya, kırpıldıktan sonra depoda durabilir." Onay yoksa dosya depoya GİRMEZ; yalnızca
   yerelde çalıştırılır.
5. Dosyayı `.gitattributes` ile `-text` yap (satır sonu bozulmasın; `ekstre_sentetik/.gitattributes` örnek).
6. Gerçek dosyada ham ve düzenlenmemiş SADECE sahibin yerelinde kalır.

## 2. Neyi karşılaştırmalı (her dosya için)

Dosyayı yükle, sonra şunları bankanın kendi sayılarıyla karşılaştır:

- [ ] **Satır sayısı:** dosyadaki veri satırı = kabul + bekleyen + "özet satırı atlandı" (özet ekranındaki sayımlar).
      Eksik varsa asıl bulgu budur.
- [ ] **Kapanış bakiyesi:** ürünün gösterdiği = bankanın kapanış bakiyesi (kuruşuna kadar). `balance_proof.state`
      "verified" mı, "weak" mı, "unverified" mı, nedeni ne yazıyor?
- [ ] **Açılış bakiyesi:** dönem başı bakiye = ilk bakiye - ilk hareket.
- [ ] **Toplam giriş / toplam çıkış:** kabul edilenlerin toplamı + bekleyenlerin toplamı = bankanın toplamı.
- [ ] **Bekleyen satırlar:** hepsinin NEDENİ okunuyor mu (`yön belirsiz`, `tarih belirsiz`, `tutar belirsiz`, `para
      birimi bilinmiyor`...)? Beklememesi gerekirdi diyorsan hangi satır ve neden.
- [ ] **Yön:** 5 rastgele satırı bankadaki gerçek işlemle karşılaştır (giriş mi çıkış mı). İşaret ve sütun sözcüğü
      (Giren/Çıkan, Borç/Alacak) hesap sahibi açısından mı bankanın mı? (Tahmin T5.)
- [ ] **Tarih:** ay sınırındaki 3 satır ve gün<=12 olan 3 satır: ay/gün yer değiştirmiş mi? Valör mü işlem tarihi mi?
- [ ] **Para birimi:** dosya kendi başına belirtiyor mu, yoksa "varsayılan" (`currency_assumed`) mı? Kuruluşun taban para
      biriminin ONAYLI olduğunu doğrula (onaysızsa her satır bekler).
- [ ] **Karakter:** karşı taraf adlarında İ/ı/ş/ğ/ü/ö/ç bozulmuş mu (örn. `Ý`, `Þ`, `Ð`, `Ã¼`)?
- [ ] **Nakit pisti:** en az 3 tam ay yüklendiyse hesaplanan nakit pisti = elle hesaplanan (son 3 tam ayın ortalama
      net çıkışı; bakiye / ortalama). Aylık net toplamlar tutuyor mu?
- [ ] **Tekrar yükleme:** aynı dosyayı bir kez daha yükle: toplamlar DEĞİŞMEMELİ ("olası kopya" ve "zaten var" sayılır).
- [ ] **Çakışan dönemler:** ocak-şubat ve şubat-mart iki dosyası: şubat iki kez sayılmıyor.

### Gün/ay sırası kanıtlanamayan dosyada kullanıcı ne görür (T2/T23, mevcut davranış)

Eğik çizgili ya da tireli tarihler (`02/03/2026`) için dosyada gün/ay sırasını gösteren bir kanıt yoksa (tarih sütununda
12'yi aşan bir gün ya da ay yok; başlıktaki "Dönem/Tarih Aralığı" gibi üst satırlar kanıt SAYILMAZ) HİÇBİR satır
kabul edilmez: her satır `bekleyen-kayitlar` ekranında "tarih belirsiz (gün/ay sırası)" nedeniyle bekler, satırın ham
tarih metni satırın ham metninde (`[tarih] belirsiz: 02/03/2026`) görünür ve kullanıcı tarihi satır satır girer. Dosya
düzeyinde tek soru ("gün/ay sırası varsayıldı: doğrula / çevir") YOK; bu ayrı bir iş olarak bekliyor. Başlık üstündeki
satırlar (dönem, oluşturma, müşteri no, saat, yazdırma zamanı) ve açılış/devreden bakiye satırı bu kararı etkilemez.
Gerçek dosyada bunu görürseniz: İŞLEM TARİHİ SÜTUNUNDA 12'den büyük bir gün olan bir tarih var mı? Varsa neden çözülmediği bir
hatadır; yoksa beklenen davranıştır (üst satırdaki "Dönem" tarihi kanıt olmadığı için bekleme doğrudur).

## 3. Uyuşmazlık nasıl raporlanır

Her uyuşmazlık için bir satır, şu alanlarla (kişisel veri YOK, tutar ve tarih serbest):

```
dosya: <banka>_<tür>_<dönem>   (redakte fixture adı ya da "yerel, depoda değil")
beklenen: <bankanın sayısı / satırı>
okunan:   <ürünün gösterdiği>
nerede:   satır no (dosyadaki), sütun adı, ham hücre metni (tutar/tarih hücresinin AYNEN yazılışı)
sınıf:    SESSİZ yanlış sayı | KAYIP satır | AŞIRI KATI (gereksiz bekletme) | ETİKET (neden metni yanlış)
tahmin:   matristeki T numarası varsa
```

Öncelik: SESSİZ yanlış sayı > KAYIP satır > AŞIRI KATI > ETİKET.

Tekrar üretmek için: aynı hücre metnini içeren en küçük sentetik dosyayı `backend/scripts/sentetik_ekstre_uret.py` içinde
bir fixture olarak ekle (yeni `_csv(...)` satırı), `python backend/scripts/sentetik_ekstre_uret.py` çalıştır,
`backend/tests/test_ekstre_dayaniklilik.py` önce KIRMIZI olsun (`BILINEN_ACIK` boş olmalı; geçici olarak
`BILINEN_ACIK[kimlik] = "neden"` yazmak yalnız düzeltme PR'ında kalkacaksa), sonra düzelt. Gerçek veri sentetik
fixture'a taşınmaz: yalnız hücrenin BİÇİMİ taşınır.

## 4. Yalnız gerçek dosyaların çözebileceği ilk bilinmeyenler

1. **Gerçek sütun adları ve sırası.** Tablo okuyucu sınırlı bir başlık eşanlamlısı listesi biliyor (`services/ingest/schemas.py`); bir bankanın kendi adı ("Tutar (TL)",
   "İşlem Açıklaması", "Hareket Tutarı"...) listede yoksa dosya "tanınmadı". Çözüm: eşanlamlı eklemek.
2. **Yön kuralı:** Giren/Çıkan ve Borç/Alacak hesap sahibi açısından mı (T5)? Bakiyesiz dosya (örn. hareket listesi) tek
   başına karar verdiremez: sahibin bir "kapanış bakiyesi" vermesi gerekebilir.
3. **Kodlama:** UTF-8 mi, Windows-1254 mü, UTF-16 mı? Gerçek bankaların dosyaları bazen yazıldığı kodlamayla
   BOM'suzdur; NUL örüntüsünü gerçek bir UTF-16'da doğrula.
4. **Tarih:** noktalı mı eğik çizgili mi, saatli mi? Eğik çizgili ve hepsi <=12 ise dosya TÜM satırlarıyla bekler (T2/T23):
   gerçek dosyada bu sık çıkarsa dosya başına tek soru ("gün/ay sırası?") eklenmeli.
5. **Binlik/ondalık:** tutar sütunu kuruşlu mu ("1.234,56"), kuruşsuz mu ("1.234") yoksa metin mi? Kuruşsuz ise T4 devrede.
6. **Bakiye sütunu her satırda mı?** Yalnız gün sonunda yazan bankalar var (sentetik fixture var; gerçek yok).
7. **Para birimi:** hesap TL mi? Satırın para birimini yalnız AÇIK bir ifade koyar, sırayla: tutar hücresinde sayıya bitişik
   yazan, adlı bir para sütunu (`Para Birimi`, `Para Cinsi`, `Döviz Kodu`, `Currency`, ...), tutar/bakiye sütununun adındaki kod
   ("Giden (USD)"), başlıktaki SIKI etiketli satır ("Para Birimi: USD": etiket + tek kod, satırda başka kod ya da rakam yok). Tablonun altındaki ya
   da hareketlerin arasındaki satır para birimi koymaz. Kaynaklar tutmazsa satır bekler. Serbest metin, kur notu, açıklama,
   ikinci tablo ve adı para sütunu olmayan sütun para birimi KOYMAZ; ama sayfada (hareket hücreleri dışında) varsayılandan farklı
   bir para kodu/simgesi anılıyorsa taban para birimi VARSAYILMAZ, satır bekler (kur kutusu olan lira ekstresi dahil). Sayfa açıkça söylemiyorsa onaylı taban para birimi konur ve işaretlenir. Döviz hesabı dosyasında "TL" simgesi
   başlıkta geçiyorsa yanlış belge para birimi (T15).
8. **Üst/alt satırlar:** gerçek dosyada firma/IBAN/dönem satırları ve toplam/devir satırlarının biçimi (T19/T20).
9. **Sayfa yapısı:** XLSX'te her ay ayrı sayfa mı, açıklamada satır sonu var mı, birleştirilmiş hücre var mı?
10. **PDF ekstreler:** PDF ayrıştırıcıları (Ziraat, İş, Garanti, Akbank, Yapı Kredi, QNB, Enpara) gerçek PDF metniyle hiç
    sınanmadı; sahibin elindeki dosya PDF ise bu ayrı bir turdur (OCR dahil).
11. **Büyük tutar ve eksi bakiye:** kredili hesap (eksi bakiye) ve milyonluk tutarlar sentetik sınandı, gerçekte sınanmadı.

## 5. Bittiğinde

- [ ] Redakte fixture ve `.beklenen.json` eklendi (onayla), harness yeşil.
- [ ] Bulunan her SESSİZ/KAYIP uyuşmazlık için düzeltme + regresyon fixture'ı.
- [ ] `ekstre-destek-matrisi.md` bankanın satırı "HAYIR" yerine "gerçek dosyayla doğrulandı (tarih, dönem)" oldu.
