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
> açılan demo için **`docker-compose.demo-public.yml`** kullanılır (bölüm 8); bu dosyayı bir sunucuya koymayın.

`DEMO_MODE=true` iken `APP_ENV=production` ya da `staging` ise preflight **FATAL** verir (konuk girişi ve örnek veri,
gerçek şirketlerin imzaladığı yerde çalışmamalı). Bu bilerek böyledir. Demo için **ayrı bir yığın** kurun: kendi veritabanı,
kendi volume'leri, kendi alan adları, `APP_ENV=demo`.

- Yerel / hızlı deneme (yalnızca kendi makineniz): `docker compose -f docker-compose.demo.yml up --build -d` (APP_ENV=demo, frontend `NEXT_PUBLIC_DEMO_MODE=true`).
- Sunucuda (herkese açık): `docker-compose.demo-public.yml` + `.env.demo-public` (bölüm 8). Frontend `NEXT_PUBLIC_DEMO_MODE=true` ile
  **derleme zamanında** (`build.args`) derlenir: `NEXT_PUBLIC_*` değişkenleri tarayıcı paketine build sırasında gömülür
  (`frontend/Dockerfile`), çalışma zamanı `environment` ile değişmez. `docker-compose.demo.yml` bu değişkenleri yalnızca
  `environment` ile veriyordu, yani demo imajında banner ve örnek veri kapalı derleniyordu; iki demo compose dosyasında da
  `build.args` ile düzeltildi. Mevcut bir demo imajınız varsa `--build` ile yeniden derleyin.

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
3. **Belgeler** ekranındaki demo başlığı örnek analizi tek tıkla başlatır. Örnek ekstre dosyaları (TL ve USD, `/ornek-ekstre/*.csv`) elle yüklemek isteyenler için durur;
   "Örnek ekstre indir" bağlantıları yalnızca müşavir yükleme sayfasında (`/upload?client=`) görünür. İki hesap = iki ayrı iş.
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

## 7. Açık madde listesi (tarihsel): herkese açık demo yığını

Bu liste, yığın kurulmadan önceki eksikleri sayıyordu. **Bölüm 8 maddelerin çoğunu karşılar** (1, 2, 3, 4, 5 ve 6'nın bir kısmı: TLS, kapalı portlar, zorunlu sırlar, güvenilir vekil, derleme zamanı demo bayrağı, ayrı proje/volume/ağ). Karşılanmayanlar bölüm 8.7'de dürüstçe sayılır.

1. **TLS ve alan adı**: ters vekil (HTTPS), `NEXT_PUBLIC_API_URL` ve CORS'un gerçek alan adlarına göre ayarlanması.
2. **Postgres ve Redis portlarını kapatmak**: `5432` ve `6379` yayımı kaldırılmalı, `DEMO_POSTGRES_PASSWORD` güçlü ve gizli olmalı.
3. **Gizli anahtarlar**: JWT/oturum sırları ve diğer sırlar yerel varsayılanlarla bırakılamaz.
4. **Güvenilir vekil ayarı**: `TRUSTED_PROXY_CIDRS` ya da `TRUSTED_PROXY_COUNT`; aksi halde konuk hız sınırı vekil adresini sayar.
5. **Frontend derlemesi**: `NEXT_PUBLIC_DEMO_MODE=true` ile ayrı derleme (prod compose `false` gömer) ve ayrı proje adı/volume.
6. **Operasyon**: yedekleme/izleme, worker ve zamanlayıcı süreçlerinin çalıştığının doğrulanması (konuk temizliği ve golden
   yenilemesi zamanlayıcıdadır), `demo_golden_stale` uyarısına alarm bağlanması.
7. **Kötüye kullanım**: IP başına sınırın ötesinde (bot koruması, genel yük) bir koruma düşünülmedi.

## 8. Herkese açık demo kurulumu

> **Bu yığın birleştirilebilir ama kalan maddeler (8.7, 8.8) kapanmadan herkese açık paylaşılmamalı.** PR #193 (konuk kapsamı, sert silme, sayı/yükleme tavanları) ve ilk yayın hazırlığı PR'ı (Cloudflare, izleme, ARM denetimi, Oracle kurulum kılavuzu, aydınlatma taslağı) birçok maddeyi kapattı; **hangileri kapandı, hangileri açık kaldı 8.7'de işaretlidir.** Gizlilik metni yine de "24 saat sonra HER ŞEY silinir" diye mutlak bir vaat vermemelidir: sunucu günlükleri boyuta göre döner (8.7, madde 10).

Bu bölüm, LinkedIn'den gelen ziyaretçilerin kayıt olmadan konuk girebildiği internete açık demoyu anlatır. Altyapı:
`docker-compose.demo-public.yml` (kendi proje adı `aicfo-demo-public`, kendi imaj/volume/ağları), `deploy/Caddyfile.demo`,
`.env.demo-public.example`. Hedef barındırma **Oracle Cloud Always Free ARM (Ampere A1, Ubuntu 24.04)** ve önünde **Cloudflare**'dir; sıfırdan kurulum
adımları `docs/ops/demo-ilk-kurulum-oracle.md`'dedir (Türkçe, sırayla, komutlarıyla). Alan adı **henüz seçilmedi**: her şey değişkenlerle
ayarlanır, hiçbir PR bir şey dağıtmadı.

> **Bu yığın bir sunucuda baştan sona çalıştırılmadı (ne x86 ne ARM).** `docker compose config` ile yapısı doğrulandı (sırlar eksikse
> başlamaz, portlar, ağlar, build arg'ları); imaj derlenmedi, konteyner başlatılmadı, Caddyfile makinede doğrulanmadı.
> İlk kurulumda 8.3'teki kontrolleri sırayla yapın.

### 8.1 Önkoşullar

- Bir VPS: **önerilen 4 vCPU / 8 GB RAM / 40 GB disk**, asgari 2 vCPU / 4 GB (swap ile). Servis bellek tavanları toplamı
  yaklaşık 5,5 GB'dır (backend 1,5 GB, worker 1,5 GB, Postgres 0,75 GB, bakım worker'ı 0,5 GB, migrate geçici 0,5 GB, frontend 0,4 GB,
  Redis 0,2 GB, Caddy 0,1 GB); hepsi aynı anda tavana çıkmaz ama 4 GB'ta PDF yükleme sırasında sıkışabilir. Backend tavanı
  parser kuralının (800 MB çocuk + 350 MB süreç) altına inmemelidir (preflight FATAL/WARN verir).
- Docker Engine + Compose v2 (sunucuda), git, `python3` (sır üretmek için ya da `openssl`). Oracle A1 için **4 OCPU / 24 GB** önerilir
  (ücretsiz sınır içinde); ARM'a özgü riskler 8.9'da, Cloudflare ayarları 8.10'dadır.
- İki alan adı **aynı seviyede** olmalı (`demo.alanadi.com` + `demo-api.alanadi.com`); Cloudflare ücretsiz sertifikası `*.alanadi.com` kapsar,
  `api.demo.alanadi.com` gibi iki seviyeli adı kapsamaz (8.10).
- **İki DNS A kaydı** aynı sunucu IP'sine: `DEMO_DOMAIN` (frontend) ve `DEMO_API_DOMAIN` (backend API). İki ayrı ad
  gerekir: `/api/auth/*` frontend'in (NextAuth), `/api/v1/*` backend'indir; tek ad + yol yönlendirmesi girişi bozar (üretimle aynı).
- Sunucuda **80 ve 443 (tcp, 443/udp HTTP/3)** gelen trafiğe açık (bulut güvenlik grubu ve `ufw`). Başka hiçbir port açılmaz.
  Sertifika alınması için DNS yayılmış olmalıdır (Let's Encrypt hız sınırları var; sık sık `down -v` yapmayın, `caddy_data`
  sertifikaları tutar).
- Aynı sunucuda üretim yığını olmamalı; olsa bile bu yığın ayrı ad/volume/ağ/imaj kullanır, ama 80/443'ü ikisi birden alamaz.

### 8.2 Kurulum (komutlar)

```bash
git clone <depo-adresi> && cd agentic-cfo
cp .env.demo-public.example .env.demo-public
# Sırları ayrı ayrı üretip dosyaya yazın (her biri farklı olsun; çıktıyı kayda geçirmeyin):
python3 -c "import secrets; print(secrets.token_hex(32))"      # POSTGRES_PASSWORD, BACKEND_SECRET_KEY, NEXTAUTH_SECRET, ERASURE_PSEUDONYM_SECRET için dörder kez
nano .env.demo-public                                           # DEMO_DOMAIN, DEMO_API_DOMAIN, ACME_EMAIL ve sırlar; SMTP_* EKLEMEYİN
chmod 600 .env.demo-public

dc() { docker compose -f docker-compose.demo-public.yml --env-file .env.demo-public "$@"; }
dc config -q                                                    # eksik zorunlu değişken varsa burada hata verir
dc run --rm --no-deps caddy caddy validate --config /etc/caddy/Caddyfile   # Caddyfile.demo sözdizimi
dc up -d --build                                                # migrate -> backend -> worker -> caddy; derleme birkaç dakika sürer
dc ps                                                           # hepsi healthy; migrate "exited (0)" olmalı
```

Golden org'u doldurun (bölüm 2; yalnızca bir kez). `./demo` ve `demo_prefill.py` backend imajında YOK; bu yığında compose bunları depodan
backend konteynerine **salt-okunur bind mount** eder (`/demo` ve `/app/scripts/demo_prefill.py`). `dc cp` kullanılmaz: kopyalanan dosyalar
`up -d --build` konteyneri yeniden yaratınca kaybolurdu (sonra `--force` düşer, `./demo` yoksa betik sessizce 25 satırlık yedek CSV'ye
düşerdi). Mount sayesinde depo sunucuda durduğu sürece her yeniden yaratmada hazırdır; `./demo` yoksa konteyner başlamaz (sessiz yedek yok).

```bash
dc exec backend python scripts/demo_prefill.py           # ~2-3 dk
dc exec backend python scripts/demo_prefill.py --check   # hazırsa çıkış kodu 0
```

### 8.3 Doğrulama

| Ne | Komut / beklenen |
|---|---|
| Sağlık | `curl -fsS https://<DEMO_API_DOMAIN>/health` 200; `curl -fsSI https://<DEMO_DOMAIN>/` 200 ve geçerli sertifika |
| HTTP -> HTTPS | `curl -sI http://<DEMO_DOMAIN>/` 308 ile https'e yönlendirir |
| Konuk girişi | `curl -s -o /dev/null -w "%{http_code}\n" -X POST https://<DEMO_API_DOMAIN>/api/v1/demo/guest` 201 (golden hazır değilse 503). Tarayıcıda `https://<DEMO_DOMAIN>/` açıp konuk girişi yapın, panel dolu gelmeli |
| Demo banner'ı | Panelde demo banner'ı ve "Örnek veri" etiketi görünür (görünmüyorsa frontend imajı eski derlenmiştir: `dc build --no-cache frontend && dc up -d frontend`) |
| noindex | `curl -sI https://<DEMO_DOMAIN>/ \| grep -i x-robots-tag` -> `noindex, nofollow`; API adında da aynı; `curl -s https://<DEMO_DOMAIN>/robots.txt` -> `Disallow: /` |
| HSTS | `curl -sI https://<DEMO_DOMAIN>/ \| grep -i strict-transport` |
| DB/Redis dışarıdan kapalı | **Kendi bilgisayarınızdan**: `nc -zv <sunucu-ip> 5432` ve `nc -zv <sunucu-ip> 6379` reddedilmeli/zaman aşımı. Sunucuda `dc ps` çıktısında yalnızca caddy'de `0.0.0.0:80->80, 443` görünür; `ss -ltnp` yalnızca 22, 80, 443 dinlemeli |
| Preflight | `dc exec backend python -m app.core.preflight --db`: FATAL yok. **Beklenen (normal) uyarılar**: `demo_mode`, `outbox_noop` (posta bilerek kapalı), `no_llm_key` (anahtarsızsa), `no_error_tracking` (SENTRY_DSN yok), `no_field_key` (FIELD_ENCRYPTION_KEY yok), `no_operator` (PLATFORM_OPERATOR_EMAILS boş), `no_support_contact` (SUPPORT_CONTACT boş), `no_notice_url` (metin bağlantıları boşsa), `retention_dry_run`, golden doldurulmadan önce `demo_golden_missing`. `mail_required_no_sender` **beklenmez** (compose `EMAIL_VERIFICATION_REQUIRED=false` verir). Listede olmayan her uyarı yenidir: inceleyin. Not: liste kaynak koda göre yazıldı, çalışan yığında doğrulanmadı |
| Frontend -> API adı | NextAuth'un sunucu tarafı `authorize` çağrısı sunucunun kendi herkese açık API adına ulaşmasını ister: `dc exec frontend wget -qO- https://<DEMO_API_DOMAIN>/api/v1/system/health` yanıt vermeli. Yanıt yoksa konuk girişi tarayıcıda "giriş başarısız" olur: sağlayıcının hairpin NAT/DNS davranışını kontrol edin |
| Cron'lar | `dc logs worker \| grep -i "demo_guest_ttl_purge\|demo_golden_refresh"` (zamanlayıcı kayıtları; saat :25 ve :40'ta tetiklenir) |
| IP sınırı | `/demo/guest`'e art arda 6 istek: altıncı 429 dönmeli. Hepsi aynı IP'den geliyorsa ve herkes tek bucket'a düşüyorsa `TRUSTED_PROXY_COUNT=1` ve Caddy'nin `header_up X-Forwarded-For {client_ip}` ayarını kontrol edin. **Cloudflare önündeyse** `.env.demo-public` içinde `CLOUDFLARE_PROXY=on` olmalı ve **farklı bir ağdan** gelen ilk istek 201 almalı (8.10; adım adım: `demo-ilk-kurulum-oracle.md` adım 11) |
| Posta kapalı | `dc exec backend printenv OUTBOX_TRANSPORT` -> `noop`; `printenv \| grep SMTP` boş |

### 8.4 Günlük işletme

- Günlükler: `dc logs -f --tail=100 backend worker caddy` (dönen günlük: 10 MB x 3 dosya/servis). Caddy erişim günlüğü JSON'dur;
  sorgu dizesindeki `token`, `access_token`, `refresh_token`, `code`, `state` ve `Authorization`/`Cookie` başlıkları maskelenir.
- Golden bayatladı mı: `dc exec backend python -m app.core.preflight --db` içinde `demo_golden_stale` ve worker günlüğünde
  `Demo golden yenileme hatasi`. Bunun için `scripts/demo-watch.sh` (saatlik tam kontrol) uyarır (8.7 madde 5); cron kurulu değilse alarm yoktur.
- Güncelleme: `git pull && dc up -d --build` (migrate her seferinde çalışır; demo dosyaları bind mount olduğundan yeniden kopyalama gerekmez, depo sunucuda kalmalı). Geri alma: `IMAGE_TAG`'i önceki SHA'ya çevirip `dc up -d`.
- Yedek: demo verisi (konuk) geçicidir; golden `demo_prefill.py` ile yeniden üretilebilir. Yine de `postgres_data` hacmi
  `dc exec postgres pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB" > yedek.sql` ile alınabilir.

### 8.5 Sıfırlama ve kaldırma

```bash
dc exec backend python scripts/demo_prefill.py --force   # golden'ı baştan üretir (konuklara dokunmaz; dosyalar bind mount'tan gelir)
dc restart backend worker worker-maintenance             # yapılandırma değişikliğinden sonra
dc down                                                  # durdurur; veri (hacimler) kalır
dc down -v                                               # TÜM demo verisini siler: yalnızca bu yığının hacimleri
                                                         # (aicfo-demo-public_*); sertifikalar da gider, yeniden alınır
```

`dc down -v` yalnızca `aicfo-demo-public_*` adlı hacimleri siler; hacim adları sabittir, başka bir yığına dokunamaz. Yine de
komutu çalıştırmadan önce `docker volume ls` ile adları kontrol edin.

### 8.6 Bu yığın neyi sağlar

TLS ve HSTS, yalnızca 80/443 yayımı, Postgres/Redis'in iç ağda olması, varsayılan parolasız (eksikse başlamayan) sırlar,
`REGISTRATION_MODE=closed` (kimse gerçek hesap açamaz), `OUTBOX_TRANSPORT=noop` (hiçbir e-posta/WhatsApp/Slack çıkışı yok),
konuk LLM bütçe tavanları (`LLM_BUDGET_GUEST_*`), güvenilir vekil (`TRUSTED_PROXY_COUNT=1`), her yanıtta
`X-Robots-Tag: noindex, nofollow`, istek gövdesi sınırları (API 12 MB, frontend 2 MB), cron'ların worker'da çalışması
(konuk TTL temizliği ve golden yenileme), kaynak tavanları ve günlük döndürme.

### 8.7 Durum listesi: neyi kapattık, neyi dürüstçe açık bıraktık

Gösterim: **KAPANDI** = kodda/yapılandırmada karşılık var (kaynak okunarak ve testle; sunucuda denenmedi), **KISMEN**, **AÇIK**.
"PR #193" = konuk kapsamı + sert silme + tavanlar (`backend/app/services/demo_guest.py`, `scheduler._purge_expired_guests`).
"Bu PR" = ilk yayın hazırlığı (Cloudflare anahtarı, `scripts/demo-watch.sh`, ARM denetimi, Oracle kılavuzu, aydınlatma taslağı).

1. **Canlı konuk sayısı tavanı: KAPANDI (PR #193).** Aynı anda en çok `GUEST_MAX_ALIVE=50` süresi dolmamış konuk; dolunca `/demo/guest` nazik bir 503 verir.
   Konuk başına en çok 3 yükleme (`GUEST_MAX_UPLOADS`), istek başına 5 MB (`GUEST_MAX_UPLOAD_BYTES`): en kötü durumda yaşayan konukların yükleme
   hacmi 50 x 3 x 5 MB = yaklaşık 750 MB ile sınırlıdır ve silmede dosyalar da kalkar. **Sayılar sahibin kararıdır** (8.8, madde 3); koddaki değerler temkinli varsayılanlardır.
2. **Kötüye kullanım anahtarı yalnızca IP: AÇIK.** Oturum/cihaz/hesap bazlı sınır yok. Cloudflare hız sınırlama kuralı (8.10) kaba bir ek filtre sağlar; CGNAT arkasındaki
   gerçek ziyaretçilerin birbirini kilitleyebilmesi sürer.
3. **Konuk kendi org'unun OWNER'ı: BÜYÜK ÖLÇÜDE KAPANDI (PR #193).** Konuk yalnızca `GUEST_ALLOWED` listesindeki rotalara girebilir (okuma, kendi
   atılabilir alanındaki veriyi değiştirenler, yükleme, sohbet); e-posta/davet/webhook/entegrasyon/dışa aktarma/faturalama/kullanıcı-rol yönetimi
   listede yoktur, yeni eklenen rota varsayılan olarak konuğa kapalıdır (`tests/test_demo_guest_policy.py` her rotayı tarar). `OUTBOX_TRANSPORT=noop` ikinci katman olarak durur.
   Eski (d) bulgusu (konuğun entegrasyonlar/URL çekme yoluyla dışarı istek yaptırması) bu liste sayesinde kapanmış sayılır: **kod okunarak; canlıda denenmedi.**
4. **CAPTCHA / bot koruması: AÇIK.** Konuk girişi tek bir POST'tur; otomasyon IP sınırına ve tavana kadar serbesttir. Cloudflare'in "Bot Fight Mode"u tarayıcı
   `fetch` çağrılarını bozabilir (8.10), bu yüzden önerilmez; Turnstile eklemek uygulama kodu ister (8.8).
5. **`demo_golden_stale` için alarm: KAPANDI, koşullu (bu PR).** `scripts/demo-watch.sh` saatlik tam çalışmada preflight'in golden uyarısını okur
   (`demo_golden_missing` = kritik, `demo_golden_stale` = uyarı) ve `ALERT_WEBHOOK_URL` tanımlıysa webhook'a yazar. Cron kurulmadıysa ya da webhook'u kimse okumuyorsa alarm yoktur.
6. **Caddy'de IP başına hız sınırı yok: AÇIK; Cloudflare ile IP doğruluğu KAPANDI (bu PR).** Resmî `caddy` imajında `rate_limit` yoktur. Cloudflare önündeyken istemci IP'si artık
   doğru çözülür (`CLOUDFLARE_PROXY=on`, 8.10): `CF-Connecting-IP` yalnızca Cloudflare aralıklarından gelen bağlantıda okunur, backend ayarı `TRUSTED_PROXY_COUNT=1` olarak kalır.
   Genel istek seli koruması için Cloudflare kuralı önerilir (elle yapılır, repo bunu yapılandırmaz).
7. **Yedek / izleme / uptime: KISMEN.** `scripts/demo-watch.sh` disk (`/` ve Docker dizini, %80/%90), konteyner sağlığı, `/health` ve frontend 200, orijin sertifikası
   bitişi (14 gün) ve golden tazeliğini izler. **Hâlâ yok:** sunucu dışı uptime izleme (sunucu çökerse betik de susar), otomatik yedek (yalnızca elle `pg_dump`, 8.4),
   sunucu güncellemeleri (`unattended-upgrades` kurulmadı).
8. **Gizlilik metni ve kullanım koşulları: TASLAK VAR, YAYINLANMADI.** `docs/legal/demo-aydinlatma-taslak.md` kodun bugün yaptığı şeye göre yazıldı (çerezler, günlükler, 24 saat silme,
   kalıntılar); sonunda kodda doğrulanamayanlar listelidir. Hukukçu onayı ve `PRIVACY_NOTICE_URL`/`TERMS_URL` ayarı sahibe aittir; preflight `no_notice_url` uyarısı o zamana kadar sürer.
9. **ÇALIŞTIRILMADI: AÇIK.** Hiçbir şey bir sunucuda çalıştırılmadı: imaj derlemesi (x86 ya da ARM), `caddy validate` (yeni `client-ip` içe aktarması ve `trusted_proxies` satırı dahil),
   golden doldurma, konuk girişi, `REGISTRATION_MODE=closed` ile `/demo/guest`, Cloudflare arkasında SSE/WebSocket, Let's Encrypt yenilemesi, `demo-watch.sh`'in gerçek Docker/curl/openssl yolları
   (yalnızca `--dry-run` yolu test edildi). Ayrıntı: ilk kurulumda `docs/ops/demo-ilk-kurulum-oracle.md` adım 11.
10. **Günlüklerde IP kalır: AÇIK (taahhüt verilemez).** Caddy ve uygulama günlükleri (servis başına 10 MB x 3 dosya) süreye göre değil boyuta göre döner; IP adresi ve konuk
    kimlikleri sabit bir süre sonra silinmeyecektir. Aydınlatma metni bunu açıkça yazar.

**Yayın öncesi inceleme bulguları (eski liste; durum):**

- (a) Toplam konuk tavanı ve yükleme kotası: **KAPANDI** (madde 1). "Veri kaynağı dosyaları konuk temizliğinde hiç silinmez" bulgusu da eskidir: sert silme (`erase_org`, `HARD_DELETE`)
  işleri, raporları, veri kaynaklarını ve dışa aktarmaları dosyalarıyla planlar ve işlem tamamlanınca siler; **golden ile paylaşılan dosyalar silinmez** (`_files.kept_shared`).
- (b) Org'a bağlı diğer tablolarda artık satır: **KAPANDI (PR #193).** Silme yolu şirket silmenin kendisidir ve tabloları şema üzerinden türetir (org_id ya da FK zinciri taşıyan her tablo,
  konuk kullanıcıların güvenlik kayıtları dahil); bağlayıcı bağlantıları, LLM çağrı günlükleri, bildirimler, outbox, davetler bu kapsamdadır. **Canlıda denenmedi:** ilk kurulumdan sonra bir konuk silinip o org'a ait satır
  kalmadığı SQL ile sayılmalıdır. Kalanlar: kişisel veri içermeyecek şekilde tasarlanmış silme kanıt kaydı, günlük dosyaları, elle alınmış yedekler (madde 10).
- (c) Canlı güncellemeler (SSE) süreç başına 50 bağlantıyla sınırlı ve tek bir konuk hepsini tüketebilir: **AÇIK** (konuk başına bağlantı sınırı yok).
- (d) Giden istek / entegrasyon: **BÜYÜK ÖLÇÜDE KAPANDI** (madde 3).
- (e) Org silme bekleme süresi (7 gün) ile konuk ömrü (24 saat) arasındaki uyarı: **KAPANDI.** Konuk temizliği artık beklemeyi atlayan ayrı bir yol değil, paylaşılan dosyaları korumayı kendi içinde yapan
  `erase_org`'dur; yine de `DEMO_GUEST_TTL_HOURS` ya da org silme ayarı değişirse `tests/test_org_erasure.py` ve konuk silme testleri tekrar çalıştırılmalıdır.
- (f) Kenarda IP başına hız sınırı ve CAPTCHA: **AÇIK** (madde 4 ve 6; Cloudflare kuralı 8.10'da önerilir, elle kurulur).

### 8.8 Sahibin vermesi gereken kararlar

1. **Alan adı**: `DEMO_DOMAIN` ve `DEMO_API_DOMAIN` (iki ad) ve DNS erişimi.
2. **Barındırma**: hedef Oracle Always Free A1 + Cloudflare (8.9, 8.10). Sahibin yine de vermesi gereken: Oracle'ın boşta sunucu geri alma riskine karşı
   "Pay As You Go"ya yükseltme (Always Free kaynaklar ücretsiz kalır), sabit genel IP, bölge. Cloudflare önde olması **kararlaştırıldı**; IP çözümü `CLOUDFLARE_PROXY` anahtarıyla yapıldı.
3. **Konuk sayıları**: PR #193 varsayılanları (50 eşzamanlı konuk, konuk başına 3 yükleme, 5 MB, 24 saat içinde bir örnek analiz) sahibin onayını bekliyor; "demo şu an dolu" mesajı koddadır.
   Günlük toplam konuk sayısı için ayrı bir tavan yoktur (IP başına günde 30 + eşzamanlı 50).
4. **Konuklar davet edebilsin mi**: şimdilik hayır (posta kapalı). Açılacaksa alıcı kısıtı ya da konuk rolünün OWNER yerine daha dar bir rol
   olması gerekir (uygulama kodu değişikliği).
5. **LLM kullanılacak mı** ve günlük/aylık token bütçeleri (varsayılan örnekler `.env.demo-public.example` içinde; anahtarsız demo maliyetsizdir).
6. **Gizlilik/KVKK metni**: `docs/legal/demo-aydinlatma-taslak.md` hukukçuya gösterilmeli, onaylanınca yayınlanıp `PRIVACY_NOTICE_URL` / `TERMS_URL` ayarlanmalı; konuk verisinin 24 saat saklanmasının, günlüklerdeki IP'nin ve Cloudflare'in veri akışının kabulü hukukçuya aittir.
7. **CAPTCHA** (ör. Turnstile) eklensin mi; uygulama kodu ister.
8. **Alarm kanalı**: `scripts/demo-watch.sh` genel bir webhook'a yazar; hangi kanalın (Slack/Discord/ntfy/e-posta köprüsü) kullanılacağı ve kimin bakacağı sahibin kararıdır. Sunucu dışı uptime izleme ve yedek politikası da.
9. **Cloudflare plan/kurallar**: hız sınırlama kuralı için plan sınırları (ücretsiz planda kısa pencere), "Bot Fight Mode" kullanılıp kullanılmayacağı, orijini yalnızca Cloudflare aralıklarına kısıtlama (8.10).
10. **Oracle boşta politikası** ve hesabın "Pay As You Go"ya geçirilmesi (8.2 öncesi karar).

### 8.9 ARM64 (aarch64) hazırlık denetimi: Oracle Ampere A1

**Yöntem ve sınır:** ARM'da derleme yapılamadı (bu ortamda Docker/ARM yok). `backend/constraints.txt` içindeki **142 sürümün tamamı** için, tam sürümde ve
`pip download --only-binary=:all: --no-deps --python-version 312 --implementation cp --abi cp312 --platform manylinux2014_aarch64` (ve `manylinux_2_17/2_28/2_31/2_34/2_35/2_36_aarch64`) ile **gerçek bir aarch64 tekerleğinin (wheel) PyPI'de bulunduğu** 2026-12-06'da denendi.
Taban imaj `python:3.12-slim` (Debian bookworm, glibc 2.36) olduğundan en yüksek izin verilen etiket `manylinux_2_36`'dır. Bu bir **meta veri doğrulamasıdır**: tekerleğin arm64'te sorunsuz yüklendiğini/çalıştığını göstermez.

**Sonuç: 142 paketin 142'sinde ya aarch64 tekerleği ya da saf-Python (`py3-none-any`) tekerlek var; kaynaktan derlenecek ya da bulunamayan paket YOK.** Bu yüzden `backend/Dockerfile`'a dokunulmadı
(amd64 davranışı değişmedi); builder aşamasındaki `build-essential libpq-dev libffi-dev` yalnızca bir güvenlik ağı olarak kalır.

Yerel kod içeren (native) paketler ve bulunan aarch64 tekerlek etiketi (hepsi `cp312`, ya da `abi3`/`py3-none`):

| Etiket | Paketler |
|---|---|
| `manylinux2014` / `2_17` | asyncpg 0.29.0, bcrypt 5.0.0, brotli 1.2.1, cffi 2.1.1, cryptography 50.0.2, greenlet 3.0.3, jiter 0.19.0, lxml 6.1.2, numpy 1.26.4, orjson 3.13.0, ormsgpack 1.13.1, psycopg2-binary 2.9.9, pydantic-core 2.46.4, scipy 1.13.1, uuid-utils 0.19.0, watchfiles 1.3.0, zstandard 0.25.0, ast-serialize 0.13.1; `py3-none` aarch64: playwright 1.47.0, pypdfium2 5.15.2, ruff 0.16.4, sqlite-vec 0.1.9 |
| `manylinux_2_28` (bookworm'da uyumlu) | charset-normalizer 3.5.3, coverage 7.17.4, fonttools 4.68.0, hiredis 3.5.0, httptools 0.9.0, librt 0.17.0, markupsafe 3.0.4, mypy 2.3.1, pandas 3.0.6, pillow 13.0.0, psycopg-binary 3.3.9, pymupdf 1.28.2, pyyaml 6.0.3, regex 2026.11.19, scikit-learn 1.9.1, sqlalchemy 2.0.52, statsmodels 0.15.0, tiktoken 0.14.0, uvloop 0.23.0, websockets 17.4, wrapt 2.5.2, xxhash 4.1.0, zopfli 0.4.3 |

**Hâlâ risk olarak kalanlar (tekerlek var ama):**

- Sürüm numaraları (ör. `numpy 1.26.4` ile `pandas 3.0.6`/`scikit-learn 1.9.1`/`statsmodels 0.15.0`) birlikte bir arm64'te hiç çalıştırılmadı; ABI uyumu x86'daki CI'dan **varsayılır**. İlk `import` testi: `dc run --rm --no-deps backend python -c "import numpy, scipy, pandas, sklearn, statsmodels, fitz, lxml, weasyprint, asyncpg, psycopg, cryptography, tiktoken; print('ok')"`.
- `numpy==1.26.4` ve `scipy==1.13.1` eski (2024) sürümler; aarch64 tekerlekleri var ama OpenBLAS çekirdek seçimi Ampere'de yavaş olabilir (performans, doğruluk değil).
- `tiktoken` ilk kullanımda BPE sözlüklerini internetten indirir; sunucu dışarı çıkabildiği sürece sorun değil (mimariden bağımsız).
- Çalışma zamanı apt paketleri (`tesseract-ocr`, `tesseract-ocr-tur/eng`, `libpango-1.0-0`, `libpangoft2-1.0-0`, `libgdk-pixbuf-2.0-0`, `libpq5`, `curl`) Debian bookworm'un arm64 deposunda bulunur (tesseract'ın Türkçe veri paketi dahil); bu depoda **doğrulanmadı**, derleme sırasında görülür.
- Kaynak derleme gerekirse (ör. bir sürüm yükseltmesi aarch64 tekerleği düşürürse): builder aşamasında `build-essential libpq-dev libffi-dev` var; Rust/`cargo` ve `pkg-config` gerektiren paketler için (ör. `cryptography`, `pydantic-core`, `jiter`, `orjson`) **eksik olur** ve derleme düşer. Bugünkü sabitlemeyle gerekmiyor, bu yüzden eklenmedi.
- Dev/test paketleri (`mypy`, `ruff`, `playwright`, `pytest`...) `requirements.txt` yüzünden **çalışma imajına** da girer; hepsinin aarch64 tekerleği var ama imajı şişirir (ayrı bir temizlik işi, bu PR'da yapılmadı).

**Frontend (`node:20-alpine`, arm64 = musl):** `frontend/package-lock.json` Next 15.5.29 için `@next/swc-linux-arm64-musl@15.5.29` (2026-12-12'de 14.2.35'ten geçildi; Next 15 artık opsiyonel `sharp` bağımlılığını da lockfile'a koyar, `images.unoptimized` olduğu için kullanılmaz) (Next'in kendi opsiyonel bağımlılığı) ve `@rollup/rollup-linux-arm64-musl`, `@unrs/resolver-binding-linux-arm64-musl`, `@esbuild/linux-arm64`
içerir; `npm ci` platforma uygun olanı kurar, kaynaktan derleme gerekmez. **`sharp` lockfile'da yoktur** ve `next/image` hiçbir yerde kullanılmaz: resim optimizasyonu kullanılmadığından bir eksik yok (Next, `sharp` olmadan çalışır).
Kurulum betiği olan paketler (`esbuild`, `unrs-resolver`, `fsevents`) yalnızca önceden derlenmiş ikilileri doğrular/seçer. `next build` bellek isteği yüksektir (swap, bkz. kılavuz adım 4). Bu da arm64'te **çalıştırılmadı**.

**Taban imajlar** (`python:3.12-slim`, `node:20-alpine`, `caddy:2.8-alpine`, `redis:7-alpine`, `pgvector/pgvector:pg16`): hepsinin çok mimarili (multi-arch) olması beklenir; **manifestleri bu çalışmada okunamadı**. Kılavuz adım 5'teki `docker manifest inspect` döngüsü bunu doğrular. `pgvector` imajı en çok doğrulanması gereken olandır (arm64 yoksa Postgres kalkmaz).

### 8.10 Cloudflare önünde (vekilli DNS)

**Durum: yapılandırma yazıldı ve dosya düzeyinde test edildi (`tests/test_demo_public_compose.py`); gerçek bir Cloudflare + Caddy ile HİÇ denenmedi.**

**İstemci IP'si nasıl akar (tek anahtar: `.env.demo-public` içinde `CLOUDFLARE_PROXY=off|on`, varsayılan `off`):**

| | `off` (doğrudan) | `on` (Cloudflare turuncu bulut) |
|---|---|---|
| Caddy'ye bağlanan | gerçek ziyaretçi | Cloudflare kenar adresi |
| Caddy ne okur | TCP adresi (`{client_ip}` = bağlanan adres; hiçbir başlığa güvenilmez) | Bağlantı **yalnızca** `deploy/caddy/client-ip-on.caddy` içindeki Cloudflare aralıklarındansa `CF-Connecting-IP`; değilse yine TCP adresi (sahte başlık yoksayılır) |
| Backend'e giden | `X-Forwarded-For: <istemci IP>` (tek girdi; istemcinin kendi XFF'i atılır) | aynı |
| Backend ayarı | `TRUSTED_PROXY_COUNT=1` ("yalnızca Caddy") | **değişmez**; `TRUSTED_PROXY_CIDRS` kullanılmaz, Cloudflare aralıkları backend'e hiç tanıtılmaz |

Mekanizma: compose, `CLOUDFLARE_PROXY` değerine göre `deploy/caddy/client-ip-<değer>.caddy` dosyasını Caddy'ye `/etc/caddy/client-ip.caddy` olarak bağlar;
`deploy/Caddyfile.demo` bunu global `servers { }` bloğunda içe aktarır (`trusted_proxies static ...` + `client_ip_headers CF-Connecting-IP`) ve API adında
`header_up X-Forwarded-For {client_ip}` yazar. `off` ya da `on` dışında bir değer, dosya bulunamadığı için Caddy'yi başlatmaz (sessiz yanlış mod olmaz).
**Yanlış eşleşmeler:** DNS turuncuyken `CLOUDFLARE_PROXY=off` ise tüm ziyaretçiler tek IP görünür (bir kişinin 6. isteği herkese 429 verir); gri bulutta `on` zararsızdır.
Bu yüzden sıra: önce `on` + `dc up -d`, sonra turuncu bulut.

**Aralık listesini yenileme.** Liste Cloudflare'in yayımladığı `https://www.cloudflare.com/ips-v4` ve `https://www.cloudflare.com/ips-v6` listeleridir; dosyaya
2026-12-06'da elle yazıldı ve kaynaktan çekilip karşılaştırılmadı (yazıldığı ortamda ağ yoktu): **ilk kurulumda aşağıdaki karşılaştırmayı çalıştırın.** Cloudflare listeyi nadiren değiştirir;
`CLOUDFLARE_PROXY=on` iken `scripts/demo-watch.sh` saatlik tam çalışmada aynı karşılaştırmayı yapıp farkı uyarı verir (`cf_ranges`). Eski liste, yeni bir Cloudflare aralığından gelenleri tek IP gibi gösterir.

```bash
cd ~/agentic-cfo
{ curl -fsS https://www.cloudflare.com/ips-v4; echo; curl -fsS https://www.cloudflare.com/ips-v6; } | tr -d '\r' | grep -v '^$' | sort > /tmp/cf-new.txt
grep '^trusted_proxies static' deploy/caddy/client-ip-on.caddy | cut -d' ' -f3- | tr ' ' '\n' | sort > /tmp/cf-old.txt
diff /tmp/cf-old.txt /tmp/cf-new.txt && echo "liste aynı"
# Fark varsa: satırı yenile, dosyadaki tarih yorumunu güncelle, doğrula, Caddy'yi yeniden yükle
NEW="trusted_proxies static $(tr '\n' ' ' < /tmp/cf-new.txt | sed 's/ $//')"
sed -i "s|^trusted_proxies static .*|$NEW|" deploy/caddy/client-ip-on.caddy
dc exec caddy caddy validate --config /etc/caddy/Caddyfile && dc exec caddy caddy reload --config /etc/caddy/Caddyfile
```

(Değişikliği depoya da commit edin ki sonraki `git pull` onu ezmesin.)

**Cloudflare tarafı ayarları (panelden elle; repo bunları yapılandırmaz):**

1. **SSL/TLS > Overview: Full (strict).** Orijinde geçerli Let's Encrypt sertifikası vardır. Flexible/Full seçili kalırsa Caddy'nin https yönlendirmesiyle sonsuz yönlendirme olur.
   Ücretsiz Universal SSL yalnızca `alanadi.com` ve `*.alanadi.com` kapsar: iki ad aynı seviyede olmalı (`demo.` ve `demo-api.`), `api.demo.alanadi.com` kapsanmaz.
2. **Önbellek: API ve oturum gerektiren sayfalar ASLA önbelleğe alınmaz.** "Cache Everything" sayfa/önbellek kuralı OLUŞTURMAYIN (Cloudflare varsayılan olarak yalnızca statik dosya uzantılarını önbelleğe alır, HTML/JSON'u almaz).
   Güvenlik için açık kurallar (Caching > Cache Rules): (a) `http.host eq "<DEMO_API_DOMAIN>"` -> **Bypass cache**; (b) `http.host eq "<DEMO_DOMAIN>" and not starts_with(http.request.uri.path, "/_next/static/")` -> **Bypass cache**.
   Yalnızca `/_next/static/*` (içeriği özetli ve değişmez derleme dosyaları) önbelleğe alınabilir. Doğrulama: `curl -sI https://<API>/api/v1/system/health | grep -i cf-cache-status` -> `DYNAMIC` ya da `BYPASS`, asla `HIT`.
3. **Kapatın:** Rocket Loader, Email Address Obfuscation, Web Analytics (RUM) ve Auto Minify (varsa). Hepsi HTML'e betik/değişiklik enjekte eder; uygulamanın istek-başına nonce'lu CSP'siyle (`frontend/src/lib/csp.ts`) çakışır ve aydınlatma metnindeki çerez/betik açıklamasını geçersiz kılar.
   **Bot Fight Mode / "Under Attack" / Managed Challenge'ı tüm sitede AÇMAYIN:** tarayıcıdaki cross-origin `fetch` (frontend -> API adı) JS challenge'ı çözemez ve konuk girişi bozulur. Gerekirse yalnızca belirli kurallara uygulayın.
4. **WebSocket ve SSE.** Network > WebSockets açık (varsayılan). Uygulama iki canlı kanal kullanır: **SSE** (`/api/v1/stream/{job_id}`, sohbet akışı; yanıt `text/event-stream`, `Cache-Control: no-cache`, `X-Accel-Buffering: no`) ve **WebSocket** (`/api/v1/ws/...`, sohbet/uyarılar).
   TAMPONLANMAMALI: `flush_interval -1` Caddy tarafında zaten vardır; Cloudflare'in `text/event-stream` yanıtlarını tamponlamadan ilettiğini hatırlıyoruz (belgeden doğrulayın), ama **orijin yanıtı sıkıştırırsa** (Caddy'de `encode zstd gzip` açık) kenarda tamponlanabilir.
   Bu kombinasyon denenmedi; SSE akışı canlı güncellemeyi parça parça değil toplu gösteriyorsa Caddy `encode` bloğundan `text/event-stream` yanıtlarını çıkarın. Zaman aşımları: Cloudflare, orijinden **100 saniye içinde yanıt başlığı gelmezse 524** döner
   (ücretsiz/Pro/Business planlarında ayarlanamaz); Caddy'deki `response_header_timeout 300s` bu yüzden Cloudflare arkasında fiilen 100 sn'dir, analizler zaten worker'dadır ve HTTP isteği kısa kalır. Boşta kalan bağlantılar da yaklaşık 100 sn sonra kapatılabilir (süre belgeden hatırlanandır, doğrulanmadı):
   uygulamanın ping aralığı bunun altında olmalı (Caddy Caddyfile yorumu "uygulama ping atar" diyor; aralık bu çalışmada ölçülmedi, ilk kurulumda doğrulayın).
5. **Hız sınırlama kuralı (`/api/v1/demo/guest` için; Security > WAF > Rate limiting rules).** Öneri: ifade `(http.host eq "<DEMO_API_DOMAIN>" and http.request.uri.path eq "/api/v1/demo/guest" and http.request.method eq "POST")`,
   karakteristik **IP**, eşik **10 istek / 10 saniye** (ya da planınızın izin verdiği en yakın pencere), eylem **Block**, süre planın izin verdiği kadar. Ücretsiz planda tek kural ve çok kısa pencere/süre seçenekleri vardır (panelde görün); bu kural yalnızca **kaba bir sel filtresidir**.
   Asıl sınır uygulamadaki IP başına dakikada 5 / günde 30'dur (Redis'te ortak); Cloudflare'de bu sınırlar ücretli plana göre değişir.
6. **Let's Encrypt, Cloudflare arkasında (seçilen yol):** ilk sertifikayı **gri bulutla** (yalnızca DNS) alın; Caddy HTTP-01'i doğrudan 80 üzerinden çözer (en basit, en güvenilir). İki sertifika alınınca DNS'i turuncuya çevirin.
   Yenilemeler (60 günde bir) HTTP-01'i bu kez Cloudflare üzerinden dener; Cloudflare'in `/.well-known/acme-challenge/` isteklerini "Always Use HTTPS" yönlendirmesinden muaf tuttuğunu hatırlıyoruz (Cloudflare belgesinden doğrulayın), bu yüzden çalışması beklenir,
   **ama bu kurulumda denenmedi.** TLS-ALPN-01 vekil arkasında çalışmaz (Caddy HTTP-01'e düşer). Yenileme başarısız olursa `demo-watch.sh` `cert_*` satırı bitişe 14 gün kala uyarır; çözüm: DNS'i bir süre griye çevirip `dc restart caddy`.
   Bu yüzden `/.well-known/acme-challenge/*` için WAF/challenge kuralı yazmayın. Alternatif (uygulanmadı): Cloudflare Origin CA sertifikası (15 yıl) ile Caddy'ye `tls <cert> <key>` vermek; gri bulutta tarayıcı güvenmez.
7. **İsteğe bağlı sıkılaştırma (uygulanmadı):** sertifika alındıktan sonra Oracle güvenlik listesinde 80/443 kaynağını yalnızca Cloudflare aralıklarına kısıtlamak (orijine doğrudan erişimi keser); gri bulut geri dönüşü o zaman çalışmaz. "Authenticated Origin Pulls" Caddyfile'da yapılandırılmadı.
   Orijin IP'si Cloudflare dışından bulunabilir (sertifika şeffaflık kayıtları, eski DNS geçmişi); bu yüzden `{client_ip}` kuralı (Cloudflare dışından gelen başlığı yoksayma) asıl korumadır, ağ kısıtı ek katmandır.
8. Frontend sunucusunun API adına çağrısı (NextAuth `authorize`) artık Cloudflare üzerinden döner (hairpin); 8.3'teki "Frontend -> API adı" kontrolü turuncu bulutta da yapılmalıdır.
