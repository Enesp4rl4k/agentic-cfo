# Demo modu: konuk girişi, örnek şirket, golden org

LinkedIn bağlantısından gelen test kullanıcıları tek tıkla bir **konuk çalışma alanı** alır (`POST /api/v1/demo/guest`).
Konuk, önceden hesaplanmış "golden" org'un (`slug=demo-golden`) kopyasıdır. Golden org şunları taşır:

- **Örnek Ticaret A.Ş.** (kurgusal): iki banka ekstresi, TL ve USD hesap, Ağustos-Kasım 2026, maaş, kira, vergi/SGK, kredi
  taksiti, tedarikçi ödemeleri, müşteri tahsilatları, POS aktarımları. Üretici `backend/app/services/demo_ornek_ekstre.py`
  (sabit tohum: aynı bitiş tarihi her seferinde aynı baytları verir; CLI: `backend/scripts/ornek_ekstre_uret.py`).
  **Golden org'a giren ekstreler çalışma tarihine göre üretilir** (son gün = o günün İstanbul takvimindeki dünü, bkz. bölüm 5).
  `demo/ornek_sirket/` içindeki dosyalar ise 30 Kasım 2026'da biten, sabit tarihli kanonik örnektir ve yalnızca
  "Örnek ekstre indir" bağlantısının kaynağıdır. Ad, IBAN ve karşı taraflar uydurmadır;
  IBAN'lar `TR00` sağlama hanesiyle yazılmıştır, hiçbir gerçek hesap olamaz.
- Ekstreler **gerçek yükleme yolundan** geçer (yükleme kapısı, worker, defter): el yazması sonuç yoktur. Nakit radarı,
  bekleyen kayıtlar ve nakit pisti sistemin kendi hesabıdır. Eksik olan eksik görünür.
- Logo Tiger 2024 örnek CSV'si (eskisi gibi) ve altı rol ajanının örnek girdileri.

Sistemin bu veriden hesapladığı değerler tarihe bağlıdır (rakamlar bitiş tarihiyle değişir). Testler saati sabitler:
2 Aralık 2026 için kasa ₺307.395,00 (1 Aralık 2026 bakiyesi; dayanak "varsayım": blokaj satırları bakiye zincirinin dışında
kalıyor), USD hesap 193.518,00 USD (TRY'ye çevrilmez, ayrı gösterilir), **4 bekleyen kayıt**: 3 provizyon/blokaj satırı
(bakiye sütunu boş, `balance_outside_chain`) ve 1 sıfır tutarlı satır (`amount_zero`). Parser değişirse test düşer, demo
sessizce değişmez.

## 1. Demo asla gerçek şirketlerin olduğu yığında çalışmaz

> **`docker-compose.demo.yml` yalnızca localhost içindir; herkese açık bir dağıtım DEĞİLDİR.** Düz HTTP çalışır, Postgres
> (5432) ve Redis (6379) portları ana makineye yayımlanır (varsayılan parola `demo-local-only`), sırlar `.env.demo.example` örnek dosyasından gelir, CORS sabittir
> (`http://localhost:3000,http://127.0.0.1:3000`) ve frontend API adresi `http://localhost:8000` olarak derlenir. İnternete
> açılan bir demo için bölüm 7'deki açık maddeler tamamlanmadan bu dosyayı bir sunucuya koymayın.

`DEMO_MODE=true` iken `APP_ENV=production` ya da `staging` ise preflight **FATAL** verir (konuk girişi ve örnek veri,
gerçek şirketlerin imzaladığı yerde çalışmamalı). Bu bilerek böyledir. Demo için **ayrı bir yığın** kurun: kendi veritabanı,
kendi volume'leri, kendi alan adları, `APP_ENV=demo`.

- Yerel / hızlı deneme (yalnızca kendi makineniz): `docker compose -f docker-compose.demo.yml up --build -d` (APP_ENV=demo, frontend `NEXT_PUBLIC_DEMO_MODE=true`).
- Sunucuda (henüz hazır değil, bölüm 7): `docker-compose.prod.yml`'in ayrı bir proje adıyla (`-p aicfo-demo`) ve ayrı `.env` ile kopyası. Dikkat:
  prod compose frontend'i `NEXT_PUBLIC_DEMO_MODE: "false"` ile **derler** (tarayıcı paketine gömülür); demo yığınında bunun
  `"true"` olduğu bir override dosyasıyla derleyin. Bu override'ı ve ayrı proje adıyla kurulumu bu PR'da çalıştırıp
  **doğrulamadım**; ilk kurulumda elle doğrulayın.

`.env` (demo yığını):

```
APP_ENV=demo
DEMO_MODE=true
DEMO_COMPANY_NAME=Örnek Ticaret A.Ş.     # golden org, konuklar ve ekstrelerdeki hesap sahibi aynı ad olsun
DEMO_GUEST_TTL_HOURS=24                  # konuk çalışma alanı 24 saat sonra silinir (saatlik cron)
```

LLM anahtarı **gerekmez**: yol deterministiktir, anlatım metinleri şablon yedeğine düşer (preflight `no_llm_key` uyarısı normaldir).

## 2. Golden org'u doldur (bir kez; imaj `demo/` ve `scripts/demo_prefill.py` içermez)

Backend imajı yalnızca `app/`, `alembic/` ve iki operatör betiğini taşır; demo betiği ve örnek dosyalar imajda yoktur. Çalışan
backend konteynerine kopyalayıp orada çalıştırın (repo kökünden; `dc` = `docker compose -f <demo-compose-dosyası>`):

```bash
dc cp ./demo backend:/demo                                                    # /demo/ornek_sirket ve /demo/data/logo_tiger_2024.csv
dc cp ./backend/scripts/demo_prefill.py backend:/app/scripts/demo_prefill.py
dc exec backend python scripts/demo_prefill.py          # ~2-3 dk; idempotent: eksik parçayı tamamlar
dc exec backend python scripts/demo_prefill.py --check  # yazmaz; hazır değilse çıkış kodu 1
```

(Kopyalar kök yetkisiyle yazılır, uygulama kullanıcısı okuyabilir. `/demo` yolu kod tarafından `parents[3]` ile bulunur: imajda `/`.)

Çıktının sonunda `nakit_radari:` satırı sistemin hesabını verir (`golden_nakit_tam: True` olmalı). Betik, nakit verisi yoksa
ya da kasa bilinmiyorsa **çıkış kodu 1** verir.

Yenileme (`--force`): golden'ın işlerini, defterini ve bekleyen satırlarını siler, her şeyi baştan üretir. Ekstre tarihi
ilerlediğinde bunu kullanın (aşağıda).

## 3. Doğrulama

```bash
dc exec backend python -m app.core.preflight --db       # DEMO_MODE açıkken golden hazır değilse WARN [demo_golden_missing]
curl -s -o /dev/null -w "%{http_code}\n" -X POST https://<api-alan-adı>/api/v1/demo/guest    # 201 beklenir
```

Golden yoksa ya da boşsa `/demo/guest` **503** döner ve hiçbir org/kullanıcı oluşturmaz (eskiden boş bir konuk org'u verirdi).
Operatör logunda `Demo konuğu verilemedi (neden=...)` satırı bu betiğe yönlendirir. Golden'da yalnızca Logo verisi varsa
(eski biçim) konuk açılır ama log `nakit radarı ekstreleri eksik` uyarısı verir: `demo_prefill.py`'yi yeniden çalıştırın.

## 4. Test kullanıcısı ne görür

1. Tek tık konuk girişi, dolu panel. **Nakit Radarı**: kasa ₺399.648,00 (varsayım olarak işaretli), 13 haftalık düzenli
   ödemeler ve vergi/SGK tahminleri, USD hesap ayrı satırda, nakit pisti 2,9 ay (uyarı seviyesi). Radarın "dahil değil"
   satırlarında "4 kayıt incelemenizi bekliyor", "Çek ve senetler" ve şirket para birimi sorusu da görünür.
2. **Bekleyen kayıtlar** ekranı: 4 gerçek soru (neden kodlarıyla). Karar kullanıcıdadır; sistem kendi başına varsayım yapmaz.
3. **Yükle** ekranında "Örnek ekstre indir": iki CSV (TL ve USD). Kendi verisini yüklemek istemeyen davetli kullanıcı bunları
   birer birer yükler (iki hesap = iki ayrı iş).
4. Konuk, kendi org'unda çalışır; başka konuğu ve golden'ı göremez. 24 saat sonra silinir.

Logo Tiger 2024 örnek analizinin satırları golden'da para birimi belirsiz olduğu için hep bekler (163 satır); bunlar konuğa
**klonlanmaz** (eskiden de klonlanmıyordu), "Bekleyen kayıtlar" yalnızca ekstre sorularını gösterir.

## 5. Bakiye bayatlaması: ekstreler çalışma tarihine göre üretilir

Radar, ekstre bakiyesini `RADAR_BALANCE_STALE_AFTER_DAYS` (varsayılan 7) günden eskiyse "bayat" sayar, "son bilinen" diye
etiketler ve nakit pistinde varsayım diye işaretler. Sabit tarihli ekstreler bu yüzden vitrinde bayatlar. Çözüm:

- **Prefill**: `demo_prefill.py` ekstreleri bellekte üretir (`ekstreleri_yukle(..., bitis=dün)`); dosya okumaz. Aynı bitiş tarihi
  aynı baytları verir (sabit tohum). Ekstre bitişten sonraki hareketleri içermez ve son satır son iş gününe düşer.
- **Otomatik yenileme**: zamanlayıcı (`demo_golden_refresh`, saatlik, yalnızca `DEMO_MODE=true`) golden'ın kanıtlı bakiyesi
  `RADAR_BALANCE_STALE_AFTER_DAYS - 3` günden (varsayılanda 4) eskiyse ekstreleri yeniden üretip yükler. Eşik radarın
  bayatlık sabitinden türer, onun altında kalır. Yenilemeden önce eski ekstreler **silinmez**: yeniler başarıyla tamamlanınca
  eskiler (satırları, bekleyen soruları, defter kayıtlarıyla) silinir; yenileme düşerse yarım yeniler geri alınır ve eski golden
  olduğu gibi kalır. Zamanlayıcı yalnızca ekstre kısmını yeniler; Logo analizi ve rol ajanları için `demo_prefill.py` gerekir.
- **Yenileme düşerse**: `/demo/guest` eski golden'ı sunmaya devam eder (asla boş org vermez), radar bakiyeyi bayat etiketiyle
  gösterir (çökmez) ve preflight `WARN [demo_golden_stale]` verir. Operatör worker logunda `Demo golden yenileme hatasi` satırını
  arar; çözülmezse `demo_prefill.py --force` çalıştırır.
- Konuklar golden'dan kopyalanır; golden o gün taze ise konuk da taze görür. Konuk ekranlarında "Örnek veri — Örnek Ticaret
  A.Ş. (kurgusal şirket)" etiketi kalıcıdır (Nakit Radarı ve Bekleyen kayıtlar) ve USD ekstresinin güven kapısını
  sistemin değil demo kurulumunun onayladığını söyler.

`demo/ornek_sirket/` ve `frontend/public/ornek-ekstre/` hâlâ 30 Kasım 2026'da biten kanonik örnektir; indirme metni bunun
sabit tarihli olduğunu söyler. Başka bir örnek dönem isterseniz:
`cd backend && python scripts/ornek_ekstre_uret.py --bitis 2027-02-28` ve çıktıyı iki klasöre de kopyalayın (testler ikisinin
birebir aynı olmasını ve üreticiyle eşleşmesini kilitler).

## 6. Bilinen sınırlar

- Bu doküman bir sunucuda baştan sona **koşturulmadı**: komutlar yerel SQLite üzerinde (`demo_prefill.py` tam koşu,
  `--check`, `--force` yolu testte) doğrulandı; `docker cp`/`exec` adımları ve demo yığınının prod compose'tan türetilmesi
  elle doğrulanmalıdır.
- Ücretsiz planın yükleme sınırı (ayda 3) yükleme kapısında uygulanır. Golden'a yazılan 2 yükleme sayaca girer; `--force` ve
  otomatik yenileme sayacı sıfırlar (golden'ın sahibi yoktur). Konuklara klon yazılırken sayaç artmaz, her konuk kendi 3 yüklemesini kullanır.
- Prefill'in Logo adımı `demo/data/logo_tiger_2024.csv` bulunamazsa 25 satırlık yedek CSV'ye düşer (logda uyarı): `/demo`
  kopyalamasını atlamayın.
- `/demo/guest` IP başına dakikada 5 ve günde 30 konukla sınırlıdır (mevcut limitleyici: Redis'te ortak; güvenilir vekil
  kurallarıyla istemci IP'si). Aşılınca düz Türkçe bir 429 döner. Vekil arkasında `TRUSTED_PROXY_CIDRS`/`TRUSTED_PROXY_COUNT`
  doğru ayarlanmazsa herkes tek IP görünür.
- 24 saatlik temizlik konuğun tüm işlerini (hangi dosya adıyla yüklenmiş olursa olsun), bekleyen satırlarını, defterini,
  kullanım sayacını ve yalnızca demo'ya ait kimlik satırlarını (`@demo.local` kullanıcı ve konuk org'u) siler. Kimlik satırları
  `/demo/guest`'in ürettiği, rastgele parolalı, başka kimsenin bağlanmadığı satırlardır; konuk parmak izi taşımayan bir org'a
  dokunulmaz.

## 7. Açık madde: herkese açık demo yığını (bu PR'da kurulmadı)

Aşağıdakiler yapılmadan demo internete açılmamalıdır; hiçbiri bu PR'da inşa edilmedi:

1. **TLS ve alan adı**: ters vekil (HTTPS), `NEXT_PUBLIC_API_URL` ve CORS'un gerçek alan adlarına göre ayarlanması.
2. **Postgres ve Redis portlarını kapatmak**: `5432` ve `6379` yayımı kaldırılmalı, `DEMO_POSTGRES_PASSWORD` güçlü ve gizli olmalı.
3. **Gizli anahtarlar**: JWT/oturum sırları ve diğer sırlar yerel varsayılanlarla bırakılamaz.
4. **Güvenilir vekil ayarı**: `TRUSTED_PROXY_CIDRS` ya da `TRUSTED_PROXY_COUNT`; aksi halde konuk hız sınırı vekil adresini sayar.
5. **Frontend derlemesi**: `NEXT_PUBLIC_DEMO_MODE=true` ile ayrı derleme (prod compose `false` gömer) ve ayrı proje adı/volume.
6. **Operasyon**: yedekleme/izleme, worker ve zamanlayıcı süreçlerinin çalıştığının doğrulanması (konuk temizliği ve golden
   yenilemesi zamanlayıcıdadır), `demo_golden_stale` uyarısına alarm bağlanması.
7. **Kötüye kullanım**: IP başına sınırın ötesinde (bot koruması, genel yük) bir koruma düşünülmedi.
