# AI CFO Suite — Demo Kurulum Kılavuzu

**TechNova Yazılım A.Ş.** için hazırlanmış 12 aylık gerçekçi finansal veriyle uçtan uca demo.

---

## Ön Koşullar

- Docker Desktop (v24+)
- Python 3.11+ (seed script için)
- 4GB boş RAM

---

## 🚀 Tek Komutla Başlat

```bash
# 1. Repoyu klonla
git clone <repo-url>
cd agentic-cfo

# 2. Demo ortamını başlat (ilk çalıştırmada ~3-5 dakika)
docker-compose -f docker-compose.demo.yml up --build -d
```

Tarayıcıda `http://localhost:3000` adresini açın.

`python demo/seed.py` artık tek başına çalışmaz: API oturumsuz yüklemeyi 401 ile reddeder, betik bu yüzden
`--email` ve `DEMO_SAHIP_PAROLA` ister (aşağıdaki Docker'sız bölümün 4. adımı). Betiğin Docker yığınına karşı
kullanımı bu belgede denenmiş bir yol değildir.

---

## 🇹🇷 Türkçe pilot demosu: Örnek Ticaret A.Ş. (tr-TR, TRY) — Docker'sız, yerel SQLite

Pilot görüşmesi için ana ekranları dolu açan **tek yol** budur. Şirket kurgusaldır (ad, IBAN, müşteri ve tedarikçiler
uydurma). Kurduğu şey, hepsi gerçek yükleme/hesap yolundan geçer (elle yazılmış sonuç yok):

| Ekran | Dolduran |
|-------|----------|
| `/baglan` son yüklemeler, `/bekleyen-kayitlar` | `demo/ornek_sirket/` ile aynı üreticiden (`app/services/demo_ornek_ekstre.py`) iki ekstre: TL vadesiz + USD döviz; ekstre sonu = dün |
| `/nakit-radari`, `/takvim`, `/bu-hafta` | ekstre bakiyesi + açık alacak/borç faturaları (biri vadesi geçmiş, biri USD ihracat alacağı) |
| `/cek-senet`, `/bu-hafta` çek satırı | sahibin beyanı olarak girilmiş 3 çek/senet |
| `/kararlar` | her çek/senet beyanının karar kaydı |

`demo/seed.py` farklı bir iştir: Logo Tiger CSV'sini yükleme API'sinden geçirip analizi başlatır (4. adım).
`backend/scripts/demo_prefill.py` ise konuk demosunun golden şablonunu doldurur (`docs/ops/demo-modu.md`). Bu bölüm ikisine bağlı değildir.

**1. Backend (8000) — tabloları SQLite'a kendisi kurar**

```bash
cd backend
python -m venv .venv
source .venv/Scripts/activate        # Windows (Git Bash); Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt -c constraints.txt
export USE_SQLITE=true
uvicorn app.main:app --port 8000
```

**2. Demo şirketini kur** (ikinci bir terminal; backend çalışırken, tablolar oluştuktan sonra)

```bash
cd backend
source .venv/Scripts/activate
export USE_SQLITE=true
export DEMO_SAHIP_PAROLA='en-az-12-karakterlik-bir-parola'   # yalnızca kullanıcı yoksa oluşturmak için okunur; yazdırılmaz
python scripts/seed_demo_org.py --sahip sahip@ornek-ticaret.com
```

Betik tekrar çalıştırılabilir: bulunan kayıt çoğaltılmaz. `--sahip` zaten kayıtlı bir kullanıcıysa onu şirkete sahip olarak bağlar
(parola gerekmez). Veritabanı `backend/aicfo_dev.db`, yüklenen dosyalar `backend/uploads/`.

**3. Frontend (3000)**

```bash
cd frontend
npm ci
export NEXT_PUBLIC_API_URL=http://localhost:8000
export NEXTAUTH_URL=http://localhost:3000
export NEXTAUTH_SECRET='yerel-gelistirme-icin-rastgele-bir-metin'
npm run dev
```

`http://localhost:3000` adresinden `--sahip` e-postası ve parolasıyla girin; ekranlar yukarıdaki tablodadır.
Ekstreler çalıştırma gününe göre üretilir. Demoyu başka bir gün göstermeden önce 2. adımdaki komutu yeniden koşun: betik aynı şirketi bulur, hiçbir kaydı ikilemez ve bayatlamış ekstre bakiyelerini bugüne göre yeniler. Her şeyi sıfırlamak isterseniz backend durdurulup `backend/aicfo_dev.db` ve `backend/uploads/` silinir, adımlar baştan koşulur.

**4. (İsteğe bağlı) Logo Tiger örneğini yükle** (depo kökünden; backend sanal ortamı etkin, `DEMO_SAHIP_PAROLA` hâlâ tanımlı)

```bash
pip install rich
python demo/seed.py --email sahip@ornek-ticaret.com
```

Betik bu kullanıcıyla giriş yapar, `demo/data/logo_tiger_2024.csv` dosyasını (163 satır) yükler, analizi bekler ve K/Z özetiyle
`/pnl?job=<id>` bağlantısını yazar. LLM anahtarı gerekmez (`LLM_DATA_MODE=off` varsayılanında rakamlar model çağrısı olmadan hesaplanır).
Dosya kurgusal başka bir şirketin (TechNova) verisidir ve Örnek Ticaret'in analizleri arasına eklenir.

Örnek şirket ücretsiz pakettedir: ayda 3 yükleme. 2. adım ikisini, bu betik üçüncüsünü kullanır; sonraki yüklemeyi API 402 ile
reddeder (kota ay başında yenilenir ya da veritabanı sıfırlanır).

**Doğrulama:** `cd backend && USE_SQLITE=true python -m pytest tests/test_seed_demo_org.py -q` — şirketin tr-TR/TRY olduğunu ve
yukarıdaki ekranların API'lerinin dolu döndüğünü denetler. Müşavir aylık paketi (`POST /api/v1/musavir-paketi/indir`) bu şirket için
de üretilebilir; ay sayfa içinde seçilir.

---

## 🔑 LLM API Key (Opsiyonel ama Önerilen)

API key olmadan uygulama çalışır — finansal hesaplamalar, grafikler ve anomali tespiti
gerçek veriyle çalışır. Sadece AI narratifleri ve CFO Chat devre dışı kalır.

**DeepSeek (önerilen — ~$0.001/analiz):**
```bash
# .env.demo dosyasında şu satırı düzenleyin:
OPENAI_API_KEY=your-deepseek-api-key-here
LLM_MODEL=deepseek-chat
LLM_BASE_URL=https://api.deepseek.com
```

**OpenAI GPT-4o:**
```bash
OPENAI_API_KEY=your-openai-api-key-here
LLM_MODEL=gpt-4o
LLM_BASE_URL=
```

Key ekledikten sonra `docker-compose -f docker-compose.demo.yml restart backend worker`

---

## 📊 Demo İçeriği

### TechNova Yazılım A.Ş. — 2024 Finansal Özet

| Metrik | Değer |
|--------|-------|
| Yıllık Gelir | ~₺4.8M |
| Brüt Marj | ~%72 |
| Net Gelir | ~₺1.2M |
| Büyüme (YoY) | ~%38 |
| İşlem Sayısı | 163 |
| Analiz Dönemi | Ocak–Aralık 2024 |

### Öne Çıkan Analizler

- **P&L**: Aylık gelir trendi, EBITDA marjı, gider kategorileri
- **Nakit Akışı**: 12 aylık seri, mevsimsellik tespiti
- **Tahmin**: 3 senaryo (iyimser/baz/kötümser) + Monte Carlo
- **Bütçe Karşılaştırması**: Kategori bazında sapma analizi
- **Vergi Takvimi**: KDV, stopaj, kurumlar vergisi hesaplamaları
- **Anomali Tespiti**: Duplicate ödeme, olağandışı tutarlar
- **CEO Dashboard**: Çapraz risk analizi, stratejik öncelikler

---

## 🌐 Servis URL'leri

| Servis | URL |
|--------|-----|
| Frontend Dashboard | http://localhost:3000 |
| Backend API | http://localhost:8000 |
| API Docs (Swagger) | not served in the demo stack (DEMO_MODE hides /docs); use a local dev server |
| Health Check | http://localhost:8000/health |

---

## 📁 Demo Veri Yapısı

```
demo/
├── data/
│   ├── logo_tiger_2024.csv     ← Ana finansal veri (Logo Tiger formatı)
│   └── ...
└── seed.py                     ← Otomatik yükleme scripti
```

### Farklı Senaryo Yüklemek

```bash
# Her çağrı --email ister; parola DEMO_SAHIP_PAROLA ortam değişkeninden okunur.

# Sadece yükleme (analizin bitmesini beklemez):
python demo/seed.py --email sahip@ornek-ticaret.com --skip-analysis

# Farklı dosya (demo/data/ altında):
python demo/seed.py --email sahip@ornek-ticaret.com --file logo_tiger_2024.csv

# Farklı adres ya da port:
python demo/seed.py --email sahip@ornek-ticaret.com --api http://localhost:8001/api/v1
```

---

## 🛑 Durdurma ve Temizleme

```bash
# Durdur
docker-compose -f docker-compose.demo.yml down

# Durdur + veriyi sil (sıfırdan başlamak için)
docker-compose -f docker-compose.demo.yml down -v
```

---

## 🐛 Sorun Giderme

**Backend başlamıyor:**
```bash
docker-compose -f docker-compose.demo.yml logs backend
```

**"Connection refused" hatası:**
```bash
# Backend hazır olana kadar bekleyin (~30 saniye)
docker-compose -f docker-compose.demo.yml ps
```

**Seed script bulunamıyor:**
```bash
# Reponun kökünden çalıştırın
cd /path/to/agentic-cfo
python demo/seed.py --email sahip@ornek-ticaret.com
```

**Port çakışması:**
```bash
# 3000 veya 8000 portları kullanımda ise:
lsof -i :3000
lsof -i :8000
```

---

## 🏗️ Production'a Geçiş

Demo'dan production'a geçmek için:

1. `.env.demo` → `.env` kopyalayın
2. PostgreSQL şifresini değiştirin
3. `BACKEND_SECRET_KEY` gerçek bir secret ile değiştirin
4. `docker-compose.yml` (ana) kullanın
5. Reverse proxy (Nginx/Traefik) ekleyin

```bash
# Production
cp .env.demo .env
# .env içinde OPENAI_API_KEY, POSTGRES_PASSWORD, BACKEND_SECRET_KEY değiştirin
docker-compose up --build -d
```

---

*AI CFO Suite — Agentic Financial Intelligence Platform*
