# Tiphys pilotu: başlatma rehberi (1 sayfa)

Tiphys bu bilgisayarda çalışır. Pilot kipinde Tiphys verilerinizi kendisi dışarı göndermez: yapay zekâ servisi, e-posta, hata izleme ve kur servisi kapalıdır; veritabanı bu bilgisayardaki dosyadır. İki küçük istisna: (1) ilk kurulumda programlar internetten indirilir; (2) tarayıcınız bazı ekranlardaki küçük animasyonları lottie.host sitesinden indirir (verileriniz gitmez, ama o site bilgisayarınızın internet adresini görür). Ayarlar'dan Slack, GİB, banka gibi bir bağlantıyı siz kurmazsanız başka hiçbir yere bağlanmaz. Terminal açmanız gerekmez.

## Pilottan bir gün önce (yaklaşık 30 dakika, internet gerekir)

1. **Python 3.12** kurun: python.org/downloads. Kurarken "Add python.exe to PATH" kutusunu işaretleyin. (3.13 ve eski sürümler olmaz.)
2. **Node.js LTS** kurun: nodejs.org.
3. Tiphys klasöründeki **Tiphys-Baslat** dosyasına çift tıklayın. İlk seferde gerekli paketleri indirir ve ekranı hazırlar: **10-15 dakika** sürebilir, pencereyi kapatmayın. Sonunda tarayıcı açılır ve "HAZIR" yazar.
4. Tarayıcıda hesabınızı açın (davetiye ve e-posta onayı gerekmez), şirket adınızı yazın. Bu kadar.
5. **Tiphys-Durdur** dosyasına çift tıklayın. Ertesi gün için hazırsınız.

Bir kırmızı "HATA" satırı görürseniz neyin eksik olduğunu ve ne yapacağınızı yanında yazar. Çözemezseniz pencerenin ekran görüntüsünü gönderin.

## Pilot günü

1. **Tiphys-Baslat** dosyasına çift tıklayın. Kurulu olduğu için yaklaşık yarım dakikada açılır; tarayıcı kendiliğinden açılır. Giriş yapın.
2. **Belgeler** sayfasından (menüdeki tek yükleme yeri) banka ekstrenizi (Excel ya da CSV) ve açık alacak/borç listenizi yükleyin.
3. **Bekleyen kayıtlar** sayfasında bir soru çıkabilir: "Bu dosyadaki 27 satır TRY mi?". Doğruysa **bir kez** "Evet" deyin; o dosyanın bütün satırları birlikte kabul edilir, kararınız adınızla kaydedilir. Dosya birden fazla para birimi anıyorsa Tiphys sormaya devam eder; bu bilerek böyledir.
4. Son satır karara bağlanınca ayrıca onay istenmez; **Nakit rotası** sayfasında bakiye görünür (örnek ekstrede ₺362.299,50).

## Pilot sonrası

1. **Tiphys-Durdur** dosyasına çift tıklayın. Verileriniz bu bilgisayarda kalır; Tiphys-Baslat ile kaldığınız yerden devam edersiniz.
2. Her şeyi kaldırmak isterseniz **Tiphys-Pilot-Verisini-Sil** dosyasına çift tıklayın. Neyi sileceğini listeler; büyük harflerle **SIL** yazıp Enter'a basarsanız siler. Geri alınamaz. Yalnızca Tiphys'in pilot veri klasörünü siler (hesabınız, yüklediğiniz dosyaların kopyaları, rakamlar); bankadan indirdiğiniz asıl dosyalara ve başka hiçbir klasöre dokunmaz.
3. Şirket kaydını Tiphys içinden silerseniz, izlenen dosyalardaki (yapay zekâ hafızası dahil) şirket verisi de silinir; hukuken tutulması gereken denetim satırları e-posta ve IP bilgisi silinmiş olarak kalır.

Not: Ekranda "Şirket para birimi henüz onaylanmadı" uyarısı çıkarsa Ayarlar'dan bir kez onaylayabilirsiniz; dosya sorusu şirket para birimini sizin yerinize seçmez.
