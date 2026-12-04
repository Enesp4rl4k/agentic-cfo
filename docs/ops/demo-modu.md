# Demo modu: konuk girişi, örnek şirket, golden org

LinkedIn bağlantısından gelen test kullanıcıları tek tıkla bir **konuk çalışma alanı** alır (`POST /api/v1/demo/guest`).
Konuk, önceden hesaplanmış "golden" org'un (`slug=demo-golden`) kopyasıdır. Golden org şunları taşır:

- **Örnek Ticaret A.Ş.** (kurgusal): iki banka ekstresi, TL ve USD hesap, Ağustos-Kasım 2026, maaş, kira, vergi/SGK, kredi
  taksiti, tedarikçi ödemeleri, müşteri tahsilatları, POS aktarımları. Dosyalar `demo/ornek_sirket/`, üretici
  `backend/scripts/ornek_ekstre_uret.py` (sabit tohum: her seferinde aynı baytlar). Ad, IBAN ve karşı taraflar uydurmadır;
  IBAN'lar `TR00` sağlama hanesiyle yazılmıştır, hiçbir gerçek hesap olamaz.
- Ekstreler **gerçek yükleme yolundan** geçer (yükleme kapısı, worker, defter): el yazması sonuç yoktur. Nakit radarı,
  bekleyen kayıtlar ve nakit pisti sistemin kendi hesabıdır. Eksik olan eksik görünür.
- Logo Tiger 2024 örnek CSV'si (eskisi gibi) ve altı rol ajanının örnek girdileri.

Sistemin bu veriden bugün hesapladığı değerler (`tests/test_demo_nakit.py` kilitler; parser değişirse test düşer, demo
sessizce değişmez): kasa ₺399.648,00 (30 Kasım 2026; dayanak "varsayım": iki satır bakiye zincirinin dışında kalıyor),
USD hesap 183.905,00 USD (TRY'ye çevrilmez, ayrı gösterilir), nakit pisti 2,9 ay, **4 bekleyen kayıt**: 3 provizyon/blokaj
satırı (bakiye sütunu boş, `balance_outside_chain`) ve 1 sıfır tutarlı satır (`amount_zero`).

## 1. Demo asla gerçek şirketlerin olduğu yığında çalışmaz

`DEMO_MODE=true` iken `APP_ENV=production` ya da `staging` ise preflight **FATAL** verir (konuk girişi ve örnek veri,
gerçek şirketlerin imzaladığı yerde çalışmamalı). Bu bilerek böyledir. Demo için **ayrı bir yığın** kurun: kendi veritabanı,
kendi volume'leri, kendi alan adları, `APP_ENV=demo`.

- Yerel / hızlı deneme: `docker compose -f docker-compose.demo.yml up --build -d` (APP_ENV=demo, frontend `NEXT_PUBLIC_DEMO_MODE=true`).
- Sunucuda: `docker-compose.prod.yml`'in ayrı bir proje adıyla (`-p aicfo-demo`) ve ayrı `.env` ile kopyası. Dikkat:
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

## 5. Bakiye bayatlaması (önemli)

Radar, ekstre bakiyesini `RADAR_BALANCE_STALE_AFTER_DAYS` (varsayılan 7) günden eskiyse "bayat" sayar ve bunu söyler.
Committed ekstreler 30 Kasım 2026'da biter: demo, bu tarihten bir hafta sonra "bakiye eski" uyarısıyla görünür (dürüst, ama
vitrin için istenmeyen). Lansmandan önce dönemi kaydırın:

```bash
cd backend && python scripts/ornek_ekstre_uret.py --bitis 2027-02-28     # son 4 ay; ../demo/ornek_sirket/ içine yazar
cp ../demo/ornek_sirket/*.csv ../frontend/public/ornek-ekstre/           # indirme kopyaları aynı kalmalı (test kilitler)
```

Sonra `demo_prefill.py --force` (yukarıdaki kopyalama adımlarıyla). `--bitis` verilmeden üretilen dosyalar committed olanla
birebir aynıdır; farklı `--bitis` ile commit edilmiş dosyaları da güncelleyin (aksi halde
`test_committed_fixtures_are_exactly_what_the_generator_writes` düşer). Rakamlar tarihe göre değişir; testteki sabit
değerleri de güncelleyin.

## 6. Bilinen sınırlar

- Bu doküman bir sunucuda baştan sona **koşturulmadı**: komutlar yerel SQLite üzerinde (`demo_prefill.py` tam koşu,
  `--check`, `--force` yolu testte) doğrulandı; `docker cp`/`exec` adımları ve demo yığınının prod compose'tan türetilmesi
  elle doğrulanmalıdır.
- Ücretsiz planın yükleme sınırı (ayda 3) yükleme kapısında uygulanır. Golden'a yazılan 2 yükleme sayaca girer; `--force`
  sayacı sıfırlar. Konuklara klon yazılırken sayaç artmaz, her konuk kendi 3 yüklemesini kullanır.
- Prefill'in Logo adımı `demo/data/logo_tiger_2024.csv` bulunamazsa 25 satırlık yedek CSV'ye düşer (logda uyarı): `/demo`
  kopyalamasını atlamayın.
