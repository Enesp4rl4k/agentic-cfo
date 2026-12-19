# ekstre_anonim: gerçek bir banka ekstresini paylaşılabilir hale getirir

Amaç: ürünü gerçek ekstrelerle denemek; ama kimse gerçek ekstresini açık haliyle vermez. Bu araç dosyanın **yapısını** aynen
korur (sütunlar, başlık satırları, tarih ve sayı yazımı, devir/toplam satırları, satır sırası, ayraç, kodlama, boş satırlar,
bakiye zinciri), **kişiyi ve işi ele veren her şeyi** değiştirir. Yalnız yerel dosya okur/yazar; ağa hiçbir şey göndermez.

```
python -m tools.ekstre_anonim girdi.csv -o cikti.csv
python -m tools.ekstre_anonim girdi.xlsx -o cikti.xlsx
```

## Çift tıkla (teknik olmayan kullanıcı için)

`Ekstreyi-Anonimlestir.cmd` dosyasına çift tıklayın (ya da ekstre dosyasını bu dosyanın üstüne sürükleyip bırakın). Dosya seçme penceresi
açılır; sonra tek soru sorulur: tutarlar da değişsin mi? **E**: gizli katsayıyla ölçeklenir (daha gizli, rakamlar gerçek değil).
**H**: tutarlar ve bakiye aynı kalır (bankadaki bakiyeyle karşılaştırılabilir); adlar, IBAN ve numaralar yine değişir
(`--tutar-olcegi 1` ile aynı şey). Çıktı kaynağın yanına `<ad>-anonim.<uzantı>` yazılır; kaynak dosyaya yazılmaz, var olan çıktının
üzerine sormadan yazılmaz. Gerekli olan tek şey bilgisayarda kurulu Python 3'tür (+ XLSX için `openpyxl`); başlatıcı hiçbir şey indirmez
ya da kurmaz, Python yoksa bunu söyler. Çekirdek: `baslat.py` (`python tools/ekstre_anonim/baslat.py dosya.csv --tutar H`).

Depo kökünden çalıştırılır. CSV ve XLSX desteklenir. **PDF, eski .xls ve MT940 açıkça reddedilir** (nedeniyle birlikte).
Çalışması için yalnız standart kütüphane + `openpyxl` (depoda zaten kurulu) gerekir; ürün okuyucusuyla karşılaştırma için
`backend/` bağımlılıkları da kuruluysa o da yapılır (aşağıda).

## Ne yapar

| Girdi | Çıktı |
|---|---|
| Kişi/şirket adı, yer, her tanınmayan sözcük | Tutarlı takma sözcük (aynı ad dosya boyunca aynı takma adı alır; uzunluk ve BÜYÜK/Küçük harf düzeni korunur) |
| IBAN | Aynı uzunluk ve boşluk düzeninde, gerçek olmayan IBAN (banka kodu `00000`; kontrol hanesi geçerli, çünkü ürünün metin okuyucusu yalnız geçerli IBAN'ı satırdan ayıklar) |
| Hesap/kart/müşteri/vergi/TC numarası, telefon, e-posta, web adresi, referans ve dekont numarası | Aynı uzunlukta tutarlı başka numara / `ornek.invalid` adresi |
| `HAVALE`, `EFT`, `FAST`, `POS`, `MAAŞ`, `KDV`, `SGK`, `Devir`, `Açılış bakiyesi`, `Toplam` ... | **Aynen kalır** (`sozluk.py`) |
| Hesap planı kodu (`102.01`, `320.xxx`) | Ana hesap (ilk 3 hane) **aynen** (ürünün okuyucusu yönü ona bakarak belirler), alt hesap haneleri maskelenir |
| Tutarlar | Tek bir çarpanla ölçeklenir (varsayılan rastgele), kuruşa yuvarlanır; **bakiye zinciri yeniden kurulur** (açılış + hareketler = kapanış, kuruşu kuruşuna), toplam satırları ve başlıktaki açılış/kapanış aynı değerlere çekilir. Sayı yazımı (binlik/ondalık ayraç, eksi işareti, parantez, sondaki eksi, `B`/`A` eki, para birimi eki) kaynakla aynı |
| Tarihler | İstenirse sabit gün kaydırılır (`--gun-kaydir N`), yazım biçimi aynı kalır. Varsayılan: kaydırma yok |
| Başlık bölümü (hesap sahibi, şube, adres, IBAN satırları) | Maskelenir; satır sayısı ve yerleşim korunur |
| XLSX üstverisi | Yazar/başlık gibi belge özellikleri, hücre notları, bağlantılar, üst/alt bilgi, resim ve grafikler (logo) temizlenir; sayfa adları maskelenir |

## Seçenekler

- `--tutar-olcegi X`: sabit çarpan. `1` tutarları olduğu gibi bırakır. Verilmezse rastgele tek çarpan (0,55 ile 1,85 arası, 1'e %10'dan yakın değil); çarpan ekrana yazılmaz.
- `--gun-kaydir N`: tüm tarihleri N gün kaydırır. Gün/ay sırası BELİRSİZ bir dosyada (hep 1-12 arası gün) kaydırma belirsizliği kaldırabilir; ürün okuyucusu o dosyada farklı davranır (`tarih_gun_ay_belirsiz.csv`). Ürünün okuyucusu gelecekteki tarihleri bekletebilir; kaydırmak istenirse geriye (negatif) tercih edin.
- `--tohum METIN`: aynı girdi + aynı tohum = aynı çıktı. Tohumu paylaşmayın.
- `--koru SÖZCÜK`: bu sözcük ad sayılmaz, aynen kalır (örn. dosyada hep geçen bir işlem adı).
- `--ayrintili`: şüpheli hücrelerin hepsini listeler (varsayılan ilk 40).
- `--kontrol-yok`: ürün okuyucusuyla karşılaştırmayı atlar. `--ustune-yaz`: var olan çıktının üstüne yazar (varsayılan: reddeder).

## Karar kuralı: emin olunamayan maskelenir

Açıklama metinlerinde yalnız `sozluk.py` içindeki sözcükler (işlem türü, banka, özet sözcükleri, aylar) aynen kalır; **geri kalan her
harf dizisi ad sayılır ve değişir**. 5+ haneli her rakam dizisi, 4 haneli (yıl olmayan) sayılar, okunamayan tarih/tutar hücreleri
maskelenir ve **şüpheli listesinde satır numarasıyla** yazılır. Araç yalnız şu durumda bir şeyi olduğu gibi bırakır ve "olduğu gibi" diye
listeler: XLSX formül hücreleri.

## Kendi denetimi

Çıktı, ürünün kendi okuyucusundan (`run_data_ingestion`; ağ yok, model yok, Redis yok) girdiyle birlikte geçirilir ve şunlar
karşılaştırılır: satır sayısı, kabul/bekleyen sayısı, yön (giriş/çıkış) dağılımı, bekletme nedenleri, satır sayımı kovaları, bakiye
kanıtı (var/yok, açılış + hareketler = kapanış). `--tutar-olcegi 1` iken açılış/kapanış bakiyesi ve gelir/gider toplamları da aynı olmalı. Fark varsa
araç bunu yazar ve çıkış kodu 3 olur. Backend bağımlılıkları kurulu değilse karşılaştırma **yapılamadı** diye söylenir (sessiz geçilmez).

## Bilinen sınırlar (neyi maskeleyemez)

- **Tutarların oranları korunur**: çarpan tek olduğu için biri gerçek bir tutarı biliyorsa çarpanı bulabilir. Yuvarlak tutar örüntüleri (ör. aylık kira) ölçeklenmiş halde de tekrar eder.
- **Takvim ve sıra yapısı**: tarih kaydırmadan sonra bile hareketlerin ritmi (maaş günü, ay sonu) aynı kalır; hangi işletme türü olduğu buradan sezilebilir.
- **Sözlükteki sözcükler aynen kalır**: "kira", "maaş", "kredi" gibi işlem sözcükleri bir işletmenin ne yaptığını anlatabilir. Bir sözcük aynen kalmasın istenirse `sozluk.py`'den çıkarılır.
- **Tek harfli sözcükler** (baş harfler, "A. Yılmaz") aynen kalır.
- **Tablo dışı serbest metin** da aynı kurallarla taranır; ama bir ad sözlükteki bir sözcükle aynıysa (ör. "Kira" soyadı) maskelenmez.
- **XLSX**: formül hücreleri değiştirilemez; bir formülün içine gömülü ad/numara kalabilir (listelenir). Gizli sayfalar, grafik/resim temizlenir ama dosyadaki başka gömülü nesneler (makro, OLE) taranmaz: makrolu dosya vermeyin.
- **PDF, .xls, MT940** desteklenmez.
- Bilinçli olarak bozuk sayı yazımları (`1.234.5`, `12..50`, `1,5E+06`) onarılmaz: rakamları maskelenir, ürün okuyucusu onları yine okuyamaz. 
- Tanınmayan bir sütun düzeni (başlık satırı bulunamazsa) yalnız hücre-hücre genel maskeleme yapılır, bakiye zinciri yeniden kurulmaz (araç bunu UYARI olarak yazar).

Çıktıyı göndermeden önce özet listesine ve dosyaya gözle bakın: `docs`/sahip rehberi: `GERCEK-EKSTRE-NASIL-ALINIR.md`.

## Geliştirme

Testler: `backend/tests/test_ekstre_anonim.py` (yalnız yeni test dosyası + okuyucu karşılaştırması; Redis gerekmez):

```
cd backend
python -m pytest tests/test_ekstre_anonim.py
```

Dosyalar: `cli.py` (komut), `csv_io.py` (kodlama/ayraç/tırnak korumalı CSV), `xlsx_io.py`, `tablo.py` (başlık, rol, satır sınıfı, bakiye zinciri),
`metin.py` (serbest metin maskeleme), `sayi.py` (tutar/tarih yazımı), `sozluk.py` (aynen kalan sözcükler), `kontrol.py` (ürün okuyucusu karşılaştırması), `ozet.py`.
