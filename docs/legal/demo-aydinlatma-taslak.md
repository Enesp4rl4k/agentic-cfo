> **TASLAK: hukukçu onayı olmadan yayınlanmaz.**
> Bu metin teknik ekip tarafından, kodun bugün gerçekten yaptığına bakılarak yazılmış bir **ön taslaktır**; hukuki görüş değildir.
> İçinde mevzuata uygunluk iddiası yoktur ve olmamalıdır (ör. "KVKK uyumlu" gibi bir ifade eklenmemelidir). Köşeli parantezli
> `[…]` alanlar sahibin/hukukçunun dolduracağı yerlerdir. Metin yayınlanınca bağlantısı `.env.demo-public` içindeki
> `PRIVACY_NOTICE_URL` (ve kullanım koşulları için `TERMS_URL`) değişkenlerine yazılır. Sayfanın sonundaki
> "Kodda doğrulanamayanlar" bölümü yayından ÖNCE silinecek bir iç nottur.

# Demo Hakkında Bilgilendirme (Aydınlatma) Metni: Taslak

**Veri sorumlusu:** [UNVAN / ŞAHIS: doldurulacak]  
**İletişim:** [E-POSTA ADRESİ: doldurulacak]  
**Barındırma yeri:** [Oracle Cloud bölgesi ve ülkesi: doldurulacak]; alan adı ve ağ geçidi hizmeti Cloudflare tarafından sağlanır [kuruluş ve konum: hukukçu doldurur]

## 1. Bu demo nedir?

Bu site, ürünün tanıtımı için hazırlanmış bir **demo ortamıdır**. İçinde gördüğünüz şirket ("Örnek Ticaret A.Ş."), banka ekstreleri, faturalar
ve rakamlar **uydurulmuş örnek verilerdir**; gerçek bir şirkete ait değildir. Gösterilen analizler ve öneriler tanıtım amaçlıdır;
mali, hukuki ya da yatırım tavsiyesi değildir.

Demoya kayıt olmadan, tek tıkla **konuk** olarak girersiniz. Sizden ad, e-posta, telefon ya da parola istenmez.

## 2. Lütfen yüklemeyin

**Gerçek şirket verisi, müşteri/personel bilgisi, parola, API anahtarı, banka ya da kart bilgisi yüklemeyin ve yazmayın.**
Demoya dosya yüklemek zorunda değilsiniz; isterseniz örnek verilerle gezebilirsiniz. Yükleyeceğiniz her şey için aşağıdaki
silme süresi dışında bir güvence verilmemektedir.

## 3. Hangi veriler işlenir?

| Veri | Neden | Nerede / ne kadar |
|---|---|---|
| **IP adresiniz** | Konuk girişini kötüye kullanıma karşı sınırlamak (dakikada 5, günde 30 giriş) ve güvenlik | Sınır sayaçları kısa ömürlü bir önbellekte (Redis) IP ile birlikte tutulur (pencere süresi kadar: 1 dakika ve 24 saat). Ayrıca sunucu erişim günlüklerinde (bkz. 5) |
| **Konuk çalışma alanı** | Demoyu size özel bir kopyada gösterebilmek | Girişte rastgele üretilen bir hesap ve çalışma alanı oluşturulur (uydurma bir `demo-…@demo.local` adresi, rastgele parola); örnek veri bu çalışma alanına kopyalanır |
| **Yüklediğiniz dosyalar** (en fazla 3 dosya, her istek en fazla 5 MB) | Dosyanızı analiz edip sonucu size göstermek | Sunucudaki yükleme dizininde ve veritabanında, konuk çalışma alanınızın içinde |
| **Sohbet/analiz içeriği, düzeltmeleriniz, işlem kayıtları** | Demonun çalışması | Konuk çalışma alanınızın içinde |
| **Yapılan değiştirici işlemlerin kaydı** (kim, ne zaman, hangi IP'den) | Güvenlik kaydı | Konuk çalışma alanınızla birlikte tutulur |

- **E-posta gönderilmez.** Demo sunucusunda e-posta, WhatsApp, Slack ya da benzeri giden mesaj gönderimi kapalıdır; sizden e-posta adresi de alınmaz.
- **Yapay zekâ hizmeti:** Demo, varsayılan olarak harici bir yapay zekâ hizmetine **bağlanmayacak** şekilde kurulur (anahtar tanımlanmaz;
  yanıtlar yerel kurallarla ve şablonlarla üretilir). [Sahip bir yapay zekâ anahtarı tanımlarsa bu satır DEĞİŞMELİ: hangi sağlayıcı,
  hangi ülke, hangi veri gönderilir (kod varsayılanı: maskelenmiş) buraya yazılmalıdır.]
- Açık rıza ya da pazarlama amacı **yoktur**; verileriniz reklam için kullanılmaz ve satılmaz.

## 4. Ne kadar süre saklanır?

- **Konuk çalışma alanı, oluşturulmasından 24 saat sonra silinir.** Silme saatlik bir zamanlayıcıyla (her saatin 25. dakikası) yapılır;
  bu yüzden fiilen 24 ile yaklaşık 25 saat arasında gerçekleşir. Silinen: çalışma alanı, konuk hesabı, yüklediğiniz dosyalar, analiz/işlem/sohbet
  kayıtları, bildirimler, sayaçlar ve bu hesaba bağlı güvenlik kayıtları (kalıcı silme: "anonimleştirme" değil, satırların kaldırılması).
- Silme zamanlayıcıya bağlıdır; zamanlayıcı çalışmıyorsa silme gecikebilir. [Bu bir taahhüt değil, tasarımın tarifidir; hukukçu ifadeyi belirlesin.]
- **Silmeden sonra kalabilecekler (aşağıdakileri gizlemeyin):**
  1. **Sunucu günlükleri:** erişim günlüğünde IP adresiniz, zamanı, istek yolu ve tarayıcı bilgisi yer alır (giriş jetonları gibi değerler günlükte maskelenir; `Authorization`/`Cookie` başlıkları yazılmaz). Günlükler **süreye göre değil, dosya boyutuna göre** dönerek silinir (servis başına 10 MB x 3 dosya); yani saklama süresi trafiğe bağlıdır ve sabit bir gün sayısı vaat edilemez. Uygulama günlüklerinde de (ör. hız sınırı aşımı) IP ve konuk kimlik numarası görünebilir. [Sahip: günlük saklama süresini belirleyecekse sabitlemek için ek bir ayar gerekir.]
  2. **Silme kanıt kaydı:** silindiğini göstermek için kişisel veri içermeyecek şekilde tasarlanmış bir kayıt (özet değerleri ve sayaçlar) tutulur.
  3. **Yedekler ve veritabanı artıkları:** operatör elle yedek alırsa (ör. güncelleme öncesi) o yedekte silinmemiş konuk verisi bulunabilir; veritabanı da silinen satırları bir süre fiziksel olarak tutabilir. [Sahip: yedek saklama/silme kuralını yazacak.]
  4. **Cloudflare:** ağ geçidi sağlayıcısı kendi günlüklerini kendi koşullarıyla tutabilir; bu bizim denetimimizde değildir. [Hukukçu: sağlayıcı koşullarına atıf.]
  5. **Örnek (golden) şirketin dosyaları** konuk çalışma alanınızla paylaşılıyorsa silinmez; bunlar herkese aynı gösterilen örnek verilerdir, sizin verinizi içermez.

## 5. Çerezler ve tarayıcı depolaması

Reklam ya da analiz amaçlı bir betik **bulunmuyor** (kaynak kod taraması; Cloudflare tarafında açılabilecek analiz/bot koruma özellikleri ayrıca kendi çerezlerini ekleyebilir, bkz. aşağıdaki iç not). Kullanılanlar:

- **Oturum çerezi** (giriş için, `HttpOnly` ve `Secure`): kimlik doğrulama jetonunu tutar. Tarayıcı kapanınca silinen türden **değildir**: uygulamada 7 gün geçerlilik süresiyle ayarlıdır (konuk çalışma alanı bundan önce, 24 saatte silindiği için fiilen işe yaramaz hale gelir).
- **Dil tercihi çerezi** (`clevelai_locale`): giriş yapılan çalışma alanının diline göre yazılır, **1 yıl** geçerlidir. Kişisel veri içermez.
- **Tarayıcı yerel depolaması (localStorage):** tema seçimi, demo bandının kapatıldığı bilgisi, ürün turu ve ipuçlarının görüldüğü, komut paletinin son kullanılanları, çalışma alanı bağlamı ve uyarı tercihleri gibi arayüz ayarları. Bunlar yalnızca sizin tarayıcınızda durur; tarayıcı ayarlarından silebilirsiniz.

## 6. Üçüncü taraflar ve yurt dışı

- Barındırma: [Oracle Cloud, bölge/ülke].
- Ağ geçidi ve güvenlik: Cloudflare (trafik onun üzerinden geçer; IP adresiniz ve istekleriniz onun sistemlerinden de geçer). [Konum ve aktarım: hukukçu yazar.]
- Yukarıda sayılanlar dışında verileriniz kimseyle paylaşılmaz. [Doğrulanacak: yapay zekâ anahtarı tanımlanırsa sağlayıcı da eklenir.]

## 7. Haklarınız ve başvuru

[Hukukçu yazar: başvuru yöntemi ve süreler.] Pratik not: konuk hesabı kimliksizdir (e-posta yok); bir silme talebinde hangi çalışma alanının size ait olduğu
yalnızca o oturumun tarayıcısından bilinebilir. Zaten 24 saat sonra silinecektir; erken silme istiyorsanız [İLETİŞİM] adresine konuk oturum bilgisini (giriş zamanı ve IP'niz) yazın.

## 8. Değişiklik ve iletişim

Bu metin değişebilir; güncel sürüm bu adrestedir. Sorular için: [İLETİŞİM].

---

## İÇ NOT (yayından önce silin): kodda doğrulanamayanlar ve sahibin kararları

Bu bölüm taslağı yazarken **koddan doğrulayamadığımız** ya da "evet" diyemediğimiz noktaları listeler.

1. **"Yalnızca oturum çerezi" DOĞRU DEĞİL.** NextAuth oturum çerezi 7 gün (`maxAge`, `frontend/src/lib/auth.ts`), dil çerezi 1 yıl (`frontend/src/hooks/useI18n.ts`, giriş sonrası her yüklemede yazılır) ve localStorage kullanımı var. Yukarıdaki metin bunu söylüyor; "yalnızca oturum çerezleri" cümlesini eklemeyin. Çerez rızası/bildirimi gerekip gerekmediği hukukçunun kararı.
2. **Cloudflare'in kendi çerezleri/betikleri:** Bot Fight Mode `__cf_bm` çerezi ekleyebilir; Web Analytics, Rocket Loader, e-posta gizleme betik enjekte eder (ayrıca uygulamanın CSP'siyle çakışır). Bunları kapalı tutarsanız metin geçerlidir; açarsanız çerez/betik listesini güncelleyin.
3. **Cloudflare ve Oracle'ın kendi günlük/saklama süreleri** koddan bilinemez; sözleşme/panel ayarlarına bakılmalı.
4. **Günlük saklama süresi sabit değildir** (boyuta göre döner). Sabit bir gün sayısı vaat edilecekse yapılandırma değişikliği gerekir (kod/compose). Erişim günlüğünde IP'nin tutulması bu yüzden metinde açıkça yazıldı.
5. **Redis'teki IP sayaçlarının tam yaşam süresi** pencere süresi (60 sn ve 86400 sn) olarak okundu (`backend/app/api/demo.py` `KONUK_LIMITLERI` + `middleware/rate_limit.py consume`); Redis'in kalıcı (AOF) dosyasında süresi dolan anahtarların ne zaman fiziksel olarak silindiği çalışan bir sistemde doğrulanmadı.
6. **Yedekler:** `docs/ops/demo-ilk-kurulum-oracle.md` güncelleme öncesi `pg_dump` alıyor ve dosyayı sunucuda bırakıyor; bu dosyalar konuk verisi içerebilir ve hiçbir yerde otomatik silinmez. Ya yedek silme kuralı eklenmeli ya da metin yedekleri açıkça belirtmeli (4.3).
7. **Silmenin tamlığı yalnızca testlerle okundu, canlıda doğrulanmadı.** Konuk temizliği şirket silmenin kalıcı silme (`HARD_DELETE`) yoludur (`scheduler._purge_expired_guests` → `org_erasure.erase_org`); tabloları şemadan türetir (yeni bir tablo otomatik kapsanır). Bu yol demo yığınında bir sunucuda hiç çalıştırılmadı. İlk kurulumdan sonra bir konuk oluşturup `usage_events`, `audit_logs`, `outbox_messages`, `notifications`, `llm_call_logs` vb. tablolarda o org'a ait satır kalıp kalmadığını SQL ile sayın.
8. **Silme gecikmesi:** zamanlayıcı yalnızca `worker` servisinde çalışır; o durursa silme durur. `scripts/demo-watch.sh` worker'ın sağlığını izler ama "silme çalıştı mı" diye bakmaz.
9. **Yapay zekâ anahtarı:** demoda anahtarsız varsayıldı. Sahip anahtar eklerse metnin 3. ve 6. bölümü yanlış kalır.
10. **Yurt dışına aktarım, veri sorumlusu unvanı, saklama gerekçeleri, ilgili kişi hakları, çerez rızası**: tamamen hukukçuya aittir; bu taslak bunlar hakkında hüküm kurmaz.
11. **Kullanım koşulları** (`TERMS_URL`) bu taslakta yok; ayrı bir metindir.
