# Banka hareketlerini yükleme (xlsx, xls, CSV, MT940)

Yeni bir şirketin ilk işi banka hareketlerini içeri almaktır. Bu sayfa, **Verilerimi Bağla** (`/baglan`) sayfasına hangi dosyaların
bırakılabileceğini, bırakınca ne gördüğünüzü ve işaretli satırlarla ne yapacağınızı anlatır.

İlke: sistem önerir, siz onaylarsınız. Emin olmadığı satırı saymaz, atmaz, uydurmaz; **bekleyen** diye ayırıp size gösterir. Para
birimi dosyada yazmıyorsa tahmin etmez. Farklı para birimlerini asla toplamaz.

## Hangi dosyalar okunur

| Dosya | Not |
|---|---|
| `.xlsx` (Excel) | Birden çok sayfa varsa her görünür sayfa ayrı okunur; gizli sayfa okunmaz ve söylenir. |
| `.xls` (eski Excel) | Gerçek eski Excel dosyası ve içinde tablo olan "`.xls`" (aslında HTML) dosyası okunur. |
| `.csv`, `.txt` | Ayraç `;` `,` sekme `|` olabilir; kodlama UTF-8 (BOM'lu ya da BOM'suz), Windows-1254 ya da ISO-8859-9 olabilir. Başta açıklama satırları, sonda toplam satırları olabilir. |
| `.sta`, `.mt940`, `.940`, `.txt` | MT940 müşteri ekstresi (`:20:`, `:60F:`, `:61:`, `:86:`, `:62F:`...). Bir dosyada birden çok ekstre olabilir. |

Okunmayanlar: PDF ekstreler önizlemesiz, eski yolla işlenir (taranmış PDF güvenilir değildir; mümkünse Excel ya da CSV alın).
OFX ve CAMT.053 desteklenmez.

## Bankadan nasıl indirilir (genel)

Bankaların ekranları farklıdır; adlar değişebilir. Genel yol: internet şubesi, hesap hareketleri ya da hesap ekstresi, tarih aralığı
seçin, dışa aktarma ya da "Excel'e aktar" / "CSV" / "MT940" seçeneği. Kurumsal müşterilere MT940 sunan bankalar vardır.
Tarih aralığını açılış ve kapanış bakiyesi dosyada görünecek şekilde seçmeniz bakiye kontrolünü mümkün kılar.

## Dosyayı bırakınca: önizleme

Dosya bırakıldığında **hiçbir şey kaydedilmez**. Önce şunları görürsünüz:

- **Dosya biçimi:** tür, karakter kodlaması, ayraç, sayfa, başlık satırı.
- **Sütunlar nasıl anlaşıldı:** hangi sütun tarih, açıklama, borç, alacak, bakiye sayıldı. Tanınmayan sütunlar silinmez, olduğu gibi saklanır.
- **Satır sayıları:** okunan, kabul edilen, bekleyen, daha önce yüklenmiş (aynı hareket tekrar yüklenirse yeni kayıt eklenmez), yeni eklenecek.
- **Atlanan satırlar ve nedeni:** boş satır, tekrarlanan başlık, toplam/özet satırı.
- **Bekleyen satırlar:** nedeni ve dosyadaki satır numarasıyla, örneğin "3 satırda tutar okunamadı (satır 14, 27, 31)".
- **Para birimi:** hangi para birimlerinden kaç satır; yazmıyorsa bunun söylenmesi.
- **Tarih aralığı** ve birkaç örnek satır.
- **Bakiye kontrolü:** dosyada açılış ve kapanış bakiyesi varsa, para birimi başına açılış + hareketler = kapanış denenir. Tutmuyorsa **fark gösterilir**, satırlar değiştirilmez.

Doğruysa **Onayla ve yükle**; değilse **Vazgeç**. Onay, önizlemede gördüğünüz dosyanın aynısını yükler: dosya o arada değiştiyse sistem
yüklemeyi reddeder ve yeniden bırakmanızı ister.

Önizleme olmayan dosya türleri (insan kaynakları listesi, fatura vb.) eskisi gibi doğrudan eklenir. E-posta kutusu, bağlayıcılar ve
`/upload` sayfası da tek adımlı kalır (önizleme yoktur).

## İşaretli (bekleyen) satırlarla ne yapılır

Bekleyen satırlar yüklenir ama siz karar verene kadar hiçbir toplama girmez. **Bekleyen kayıtlar** sayfasında görünürler.

| Neden | Ne yapmalı |
|---|---|
| Tutar okunamadı | Dosyada o satırın tutarına bakın (satır numarası önizlemede yazar); düzeltip yeniden yükleyin ya da satırı elle girin. |
| Tarih belirsiz (gün/ay sırası) | `03/04/2026` gibi tarihlerde sıra dosyadan anlaşılamıyorsa satır bekler; dosyada tarihi `gg.aa.yyyy` ya da `yyyy-aa-gg` yazdırın. |
| Para birimi yazmıyor | Şirketinizin para birimini **Bekleyen kayıtlar** sayfasında onaylayın; satırlar serbest kalır ve "varsayıldı" diye işaretlenir. |
| Giriş mi çıkış mı belli değil | Sayfada tek bir soruyla cevaplanır ("bu dosyada tutarlar ...") ve tüm satırlara uygulanır. |
| Bakiye ile uyuşmuyor | Satır ya da bakiye sütunu hatalı olabilir; bakiye zincirini bankadaki ekstreyle karşılaştırın. |

## Bakiye kontrolü tutmuyorsa

Sistem farkı **düzeltmez**. Olası nedenler: dosyada eksik gün, atlanan bir satır, bekleyen satır, ya da başka para birimindeki hareket.
Aynı dönemi bankadan yeniden indirip karşılaştırın.

## Güvenlik

Dosyalar bellekte ya da mevcut depolama yolunda tutulur; önizleme geçici bir kopya üzerinde çalışır ve işi bitince siler. Excel ve CSV
dosyaları yalıtılmış bir alt süreçte okunur (boyut, satır, sütun, hücre ve zip şişirme sınırları vardır). Makro çalıştırılmaz, formül
hesaplanmaz; `=`, `+`, `-`, `@` ile başlayan metin veridir. Dışa aktarımlarda bu tür hücreler kaçırılır.

## Bilinen sınırlar (dürüst durum)

- **Gerçek bir banka dosyasıyla sınanmadı.** Tüm test dosyaları sentetiktir ve belirli bir bankanın biçimini taklit etmez; genel düzenlerdir.
  Hiçbir bankaya "destekleniyor" denmez. İlk gerçek dosyada önizlemeyi dikkatle kontrol edin.
- **MT940**, yayımlanmış SWIFT alan tanımlarına göre yazıldı ve gerçek bir banka MT940 dosyasıyla denenmedi. Bankaya özgü `:86:` düzenleri
  (özel alt alan kodları) yalnız `?20`–`?29` (açıklama) ve `?32`/`?33` (isim) için yorumlanır; gerisi olduğu gibi saklanır. İki haneli yıl 20YY okunur.
- **PDF** ekstre için önizleme yoktur ve MT940/Excel kadar güvenilir okunmaz.
- **Olası mükerrer** (aynı hareketin farklı biçimde tekrarı) önizlemede sayılmaz; yalnız birebir aynı satırlar "daha önce yüklenmiş" görünür.
- Bakiye kontrolü yalnız dosya açılış ve kapanış bakiyesini açıkça yazıyorsa yapılır; yazmıyorsa "yapılamadı" der.
- `.xls` için biçim bilgisi (renk, formül) okunmaz; yalnız değerler.
- `/upload` sayfası MT940 kabul etmez; MT940 yalnız **Verilerimi Bağla** sayfasından yüklenir.
- Arayüz tarayıcıda gözle denenmedi; testler bileşen düzeyindedir.
