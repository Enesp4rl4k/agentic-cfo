# Sessiz hatalar — geniş `except` envanteri ve düzeltmeler (2026-12)

Üç kez bir özelliğin **hiç çalışmadığı** geniş bir `except` yüzünden ortaya çıktı: `ReasoningLoop` her zaman şablona düşüyordu (yanlış kwarg, `TypeError`), `record_analysis` Postgres'te hiç satır yazmıyordu (tip uyuşmazlığı), ölçüm hatası "0 kullanım" okundu. Bu belge sınıfın geri kalanını envanterler, tehlikeli olanları düzeltir ve yenisinin eklenmesini bir testle engeller.

## Özet

`origin/master` (`4584927f`, bu dalın merge tabanı) üzerinde `backend/app` içinde **546 geniş işleyici** (`except Exception`, çıplak `except`, `except BaseException`, `contextlib.suppress(Exception)`; yeniden fırlatan veya `degraded.soft_fail` çağıranlar sayılmaz).

| Sınıf | Adet | Anlamı |
|---|---:|---|
| A, düzeltildi | 48 | Programlama hatasını "kullanılamıyor / veri yok / 0 / boş liste / şablon" gibi gösteriyordu; bu PR'da düzeltildi |
| A, ertelendi | 219 | Aynı kusur; bu PR'da dokunulmadı, aşağıda öncelik sırasıyla (allow-list'te `DEFERRED_A`, yalnız azalabilir) |
| A/B?, kapsam dışı | 32 | Başka ajanın değiştirdiği dosyalar (`privacy/*`, `llm_egress/*`, `temporal_intelligence.py`, `usage_meter.py`); bulgular aşağıda, düzeltilmedi |
| B | 184 | Dış bağımlılığın (ağ, sağlayıcı, Redis, tehlikeli girdi) yumuşak başarısızlığı; loglanıyor ve çağırana açık bir sonuç (`ok=False`, `error`, `delivered=False`, `failed:<Tür>`) dönüyor |
| C | 63 | Temizlik / en iyi çaba; başarısızlığı zararsız (önbellek, soket kapatma, izleme özniteliği) |

Nasıl sayıldı: `backend/scripts/broad_handlers.py` (AST; `python backend/scripts/broad_handlers.py [--summary|--json]`). Her işleyici `dosya::işlev#sıra` anahtarıyla izlenir (satır numarasıyla değil). **Sınıflandırma yöntemi:** düzeltilen 48 yer ve ertelenen öncelik kümelerinden yaklaşık 70 yer kod okunarak karara bağlandı; kalan işleyicilerde sınıf, dosya rolü + işlev adı + gövde biçimi + log seviyesinden kurallarla atandı (kurallar bu PR'ın üreticisinde, sonuç `tests/silent_failure_allowlist.py` içinde gerekçesiyle). Ertelenen A listesi bu yüzden "kesin" değil, "kuşkulu ve öncelikli" olarak okunmalıdır; bir satırı düzeltirken sınıfı yeniden doğrulayın.

## Düzeltmenin kalıbı

`backend/app/core/degraded.py` (`llm_egress/refusals.py` sayaç kalıbının aynısı):

- `is_programming_error(exc)`: `TypeError`, `AttributeError`, `NameError`, `KeyError`, `IndexError`, `ImportError`, `AssertionError`, `NotImplementedError` ve SQLAlchemy `ProgrammingError`, `DataError`, `InterfaceError`, `ArgumentError`, `InvalidRequestError`. Düşen veritabanı (`OperationalError`) beklenen durumdur.
- `soft_fail(site, exc)`: programlama hatasını **yeniden fırlatır**; diğerini sayar ve ERROR'a yazar; çağıran açık bir bozulma durumu gösterir (503 + mesaj, `evidence_unavailable`, `preferences_unavailable`, `failed_orgs`). Çökmemesi gereken akışlar `propagate_programming=False` ile hatayı yutmaz, **sayar ve ERROR yazar**.
- Log satırı yalnız site ve **istisna türünü** taşır (mesaj değil: rakam, ad veya istem içerebilir).
- Sayaç `/ready` operatör yanıtında `degraded_since_start` olarak görünür.

## Uçtan uca doğrulama

`backend/tests/test_features_do_not_fall_back_silently.py`: her özellik deposunun kendi fixture'larıyla (SQLite dosya veritabanı, sahte uyarı taşıyıcısı, LLM anahtarı yok) çalışır; çıktıyı doğrular ve `degraded` sayaçlarının **boş** kalmasını şart koşar.

| Özellik | Kanıt | Sonuç |
|---|---|---|
| Belge alımı -> işlem (e-Fatura UBL) | `_try_parse_ubl_xml` + `run_data_ingestion`; satır UBL okuyucusundan geliyor, 120.000,00 TL, VKN bilinmediği için **inceleme bekletmesine** (`held_transactions`) düşüyor | çalışıyor (bekletme dürüst cevap, geri düşüş değil) |
| Belge alımı -> işlem (banka CSV) | `run_data_ingestion`, 3 satır, tutarlar kuruşa doğru | çalışıyor |
| Anomali tespiti | kural tabanlı ajan: yinelenen ödeme bulunuyor, kanıtla; ML (Isolation Forest + DBSCAN + kurallar) 900.000 TL'lik aykırı işlemi işaretliyor | çalışıyor |
| Runway / nakit | `run_cashflow`: yanan şirkette kritik uyarı, kanıt eklenmiş; tahmin modelleri (`stl`, `arima`) kendi adlarıyla sonuç veriyor, doğrusala düşmüyor | çalışıyor |
| Uyum kontrolleri | `/compliance/sox/status`, `/compliance/gdpr/breaches` gerçek veritabanından 200 | çalışıyor |
| Dışa aktarma | `PDFEngine.render('cfo_summary')` -> `%PDF-` | **bu makinede çalıştırılamadı** (yerel PDF motoru kütüphaneleri yok, test atlandı); CI'da koşar. 503 yolu (`_load_dashboard_for_job`) test edildi |
| Bildirim / uyarı | `NotificationService.deliver`: pano satırı + e-posta çıkış kutusu satırı yazıldı, `preferences_unavailable` yok; `AlertDispatcher.dispatch_slack` sahte taşıyıcıyla `delivered=True` | çalışıyor |

**Yalnızca geri düşüşle "çalışan" özellik bulunmadı.** Bu, 48 düzeltilen yerin gerçek bir arıza olduğunu değil, gizlenebilecek riskler olduğunu söyler; sınanan altı yolda sayaçlar sıfır kaldı. Not edilenler:

- LLM anahtarı olmayan her ortamda anlatılar deterministik şablondur (tasarım gereği; `_is_placeholder_key`), `llm_structured` artık yalnız model yolunun kendi durumlarını (`LLMUnavailable`, `LLMBudgetExceeded`, `PolicyOff`) INFO'ya indirir.
- Bir API testinde `audit.write` sayacı artıyor: denetim ara katmanı uygulamanın kendi motoruna yazıyor, test veritabanına değil (test düzeneği); sayaç tasarlandığı gibi çalışıyor.
- Yerelde langgraph eski (`JsonPlusSerializer(allowed_msgpack_modules=...)` `TypeError`): denetim noktası kaydedici yerelde bellek taslağına düşüyor; sabitlenmiş sürümde (CI) çalışır. Bu bir ortam farkıdır, kod kusuru değil.
- Düzeltilen okumaların Postgres'te gerçekten çalıştığı `tests/test_silent_failures_postgres.py` ile **yalnız CI'da** kanıtlanır ("Migrations on Postgres" işi, yeni adım); aynı gövde SQLite'ta yerelde koşuldu.

## Düzeltilenler (sınıf A)

Her satır için `tests/test_silent_failures_fixed.py` içinde (a) araya `TypeError` sokulduğunda sonucun **yayıldığını / işaretlendiğini** ve (b) beklenen hatanın hâlâ açık bozulma durumu verdiğini ve sayıldığını doğrulayan test var. Yan etki: bu uçlar artık eskiden 200 + boş veri döndüğü yerde **503** döner; arayüzün bu yanıtı "okunamadı" olarak göstermesi gerekir (bkz. Riskler).

| origin/master konumu | Eskiden çağıranın gördüğü | Şimdi |
|---|---|---|
| `agents/anomaly_agent.py:493` | kanıt zinciri sessizce yok; anomaliler kanıtsız | kanıt eklenemezse `evidence_unavailable=true` işareti + ERROR + sayaç (programlama hatası log'da kalmaz) |
| `agents/cashflow_agent.py:333` | nakit akışı rakamları kanıt zincirsiz | `evidence_unavailable=true` + ERROR + sayaç |
| `agents/orchestration/anomaly_ml_service.py:138` | tarih ayrıştırma hatası (ValueError) ile programlama hatası aynı | yalnız ValueError yakalanır |
| `agents/orchestration/anomaly_ml_service.py:235` | `[]` = "anomali yok" | yalnız model girdi hataları (ValueError/ArithmeticError/MemoryError); hata sayılır; TypeError vb. yayılır |
| `agents/orchestration/anomaly_ml_service.py:275` | `[]` = "anomali yok" | aynı |
| `agents/orchestration/anomaly_ml_service.py:381` | kural oyları topluluktan sessizce düşer | `degraded.soft_fail`: sayılır, ERROR; programlama hatası yayılır |
| `agents/orchestration/proactive_alerts.py:505` | soğuma yok sayılır (uyarı tekrarlar) | `soft_fail`: Redis kesintisi sayılır, hata yayılır |
| `agents/orchestration/proactive_alerts.py:514` | soğuma yazılmaz | aynı |
| `agents/orchestration/proactive_alerts.py:528` | `None` = "kanal tanımsız": kritik uyarı yalnız uygulama içinde kalır | `soft_fail` + `failed_orgs` (tarama "bakamadı" diye işaretlenir); hata yayılır |
| `agents/orchestration/scan_support.py:71` | `[]` = "aktif şirket yok"; tarama sağlıklı görünür | `soft_fail` + yeniden fırlatma: `run_scheduled_scan` hatayı kaydeder (`failed_orgs=['*']`) |
| `agents/pnl_agent.py:253` | K&Z rakamları kanıt zincirsiz | `evidence_unavailable=true` + ERROR + sayaç |
| `agents/risk/cross_correlation.py:114` | hesaplanamayan Pearson r `0.0` (= "ilişkisiz") | yalnız ValueError/FloatingPointError |
| `agents/risk/cross_correlation.py:159` | gecikme sessizce atlanır | aynı |
| `api/advanced_intelligence.py:188` | boş uyarı geçmişi, `error: null` | 503 + açık mesaj; TypeError vb. yayılır |
| `api/analytics.py:75` | `[]` → uç "işlem verisi bulunamadı" (404) | 503 + açık mesaj |
| `api/analytics.py:114` | `([], [])` → "veri yok" | 503 + açık mesaj |
| `api/compliance_extended.py:188` | `last_cert=None` = "hiç sertifika yok" | 503 + açık mesaj |
| `api/compliance_extended.py:495` | boş liste = "kayıtlı ihlal yok" (72 saat sayacı) | 503 + açık mesaj |
| `api/negotiation.py:171` | `count: 0` = "ajanlar hemfikir" | 503 + açık mesaj |
| `api/reports_pdf.py:81` | `{}` → "rapor verisi bulunamadı" (404) | 503 + açık mesaj |
| `api/smmm_onay.py:521` | `canonical_count = 0` = "hiçbir şey kaydedilmedi" | 503 + açık mesaj |
| `api/ws_alerts.py:193` | boş geçmiş, `error: null` | 503 + açık mesaj |
| `api/ws_alerts.py:333` | boş kural listesi | 503 + açık mesaj |
| `middleware/audit.py:166` | veriyi değiştiren istek denetim satırsız (DEBUG) | `degraded.report`: ERROR + sayaç; istek yine bozulmaz |
| `parsers/accounting/logo_tiger.py:110` | `[]` = "satır yok" | yalnız `csv.Error` |
| `parsers/accounting/mikro.py:80` | `[]` = "satır yok" | yalnız `csv.Error` |
| `parsers/accounting/netsis.py:87` | `[]` = "satır yok" | yalnız `csv.Error` |
| `parsers/accounting/parasut.py:158` | `[]` = "satır yok" | yalnız `csv.Error` |
| `parsers/accounting/parasut.py:232` | `[]` = "satır yok" | yalnız `csv.Error` |
| `parsers/accounting/parasut.py:286` | `[]` = "satır yok" | yalnız `csv.Error` |
| `parsers/invoice/ubl_tr.py:139` | her hata `0.0` tutar | yalnız `InvalidOperation` |
| `parsers/registry.py:90` | bozuk `can_parse` = "bu banka değil", sonsuza dek | `soft_fail(propagate_programming=False)`: sayılır, ERROR; diğer ayrıştırıcılar denenir |
| `services/forecasting_service.py:281` | sessiz doğrusal tahmin | yalnız ValueError/ArithmeticError; `method` alanı zaten "linear" der; sayılır |
| `services/forecasting_service.py:358` | sessiz STL'e düşüş | aynı |
| `services/forecasting_service.py:317` | sessiz STL'e düşüş | aynı |
| `services/ingest/ebelge.py:133` | `None` = "işlem yok": yüklenen her e-Fatura sessizce düşer (NameError olayı) | yalnız bozuk belge (ParseError/ValueError/ArithmeticError); hata yayılır |
| `services/ingest/ebelge.py:198` | aynı (e-Müstahsil / e-SMM) | aynı |
| `services/ingest/recognize.py:149` | `None` = "e-Defter değil" | yalnız bozuk/güvensiz XML |
| `services/llm_structured.py:462` | `''` = "model yok" | `_template_or_raise`: model yolunun kendi durumları INFO; diğer hata ERROR+sayaç; programlama hatası yayılır |
| `services/llm_structured.py:534` | şablon "yapay zekâ yorumu" gibi sunulur | aynı |
| `services/llm_structured.py:579` | aynı | aynı |
| `services/llm_structured.py:618` | aynı | aynı |
| `services/notification_service.py:294` | `0` = "kaydedilecek yok": uyarı hiç saklanmaz | `soft_fail` + yeniden fırlatma (zamanlayıcı işi başarısız işaretler) |
| `services/notification_service.py:325` | seçilen e-posta/Slack/WhatsApp kanalları sessizce düşer (yalnız pano) | pano tabanı kalır ama `preferences_unavailable` işareti sonuçta; programlama hatası yayılır |
| `services/scheduled_sync.py:1131` | `[]`: hiçbir senkron çalışmaz, DEBUG | `soft_fail` + yeniden fırlatma |
| `services/semantic/conflicts.py:132` | `0` | `soft_fail` (depolama kaybı sayılır; çelişkiler bellekte yine anlık görüntüye girer) |
| `services/semantic/conflicts.py:225` | `[]` = "açık çelişki yok" | `soft_fail` + yeniden fırlatma |
| `services/semantic/rebuild.py:114` | boş toplam, DEBUG (metrikler sonsuza dek yok) | `soft_fail`: eksik rakam eksik kalır ama sayılır/ERROR; hata yayılır |

## Ertelenen sınıf A: öneri sırası

Sıra, kullanıcının karar verdiği rakamlara (nakit/runway, anomali, uyum, alım/ayrıştırma, limit/kota, dışa aktarma, bildirim) ve gizlilik yollarına yakınlığa göredir. Dağılım: orchestration P3: 55, narrative-fallback P3: 29, api-misc P3: 25, uncategorised P3: 22, context-plumbing P2: 19, csv-row-skip P1: 14, numbers P2: 11, context-loaders P2: 9, worker-sidesteps P3: 8, semantic P2: 5, limits P1: 4, post-completion P2: 4, audit P1: 3, privacy-dead-code P2: 3, lists P2: 2, ingestion P1: 2, compliance P1: 1, compliance P2: 1, ingestion P2: 1, limits-auth P2: 1.

1. **csv-row-skip P1** — Alan ajanlarının CSV ayrıştırıcıları (denetim, İK, risk, uyum): satır başına `except Exception: pass` — satır kodundaki bir hata dosyayı "hiç kontrol/ayrılma/politika/KRI yok" gösterir. Öneri: atlanan satırı say, özet metne "N satır atlandı" yaz; yalnız ValueError/IndexError yakala.
2. **limits P1** — `model_gateway._org_month_spend_usd` (LLM aylık bütçe) DEBUG'da süreç-içi deftere düşer; Stripe plan eşleme / abonelik yazımı sessiz `pass`. Bunlar kota yolları: bilinmeyen fiyat kimliği varsayılan plan gibi okunur.
3. **audit P1** — `middleware/audit.py`: gövde ayrıştırma ve kullanıcı çıkarma DEBUG'da (denetim kaydı yazımı bu PR'da düzeltildi). Gövde-redaksiyon hatası sessizce gövdesiz satır bırakır.
4. **ingestion P1** — `parsers/invoice/__init__.py` (`can_parse_file`, `parse`): PDF metin sondası ve ayarlar okuması her hatada "fatura değil / VKN yok".
5. **compliance P1** — `api/compliance_extended._get_anomalies_for_sox`: SOX anomali istatistikleri DEBUG'da `None` (bilinmiyor) olur.
6. **numbers P2** — Rakam üreten yardımcılar: tahmin mevsimselliği `{}`, Monte-Carlo `{}`, Granger -> korelasyon vekili, kıdem/ücret açığı varsayılanı, dönüşüm oranı, CAGR, vergi takvimi. Öneri: yalnız beklenen sayısal hataları yakala; hata sayacı.
7. **context-loaders P2 / context-plumbing P2 / semantic P2 / post-completion P2** — Bağlam yükleyicileri ve çalışma-sonrası yan adımlar `{}`/`None`/DEBUG: analiz "bağlam yok" ile çalışır. Öneri: `degraded.soft_fail` ile sayaç; "bağlam alınamadı" işareti çıktıda.
8. **lists P2, limits-auth P2, privacy-dead-code P2** — `api/sync_schedules` liste/sözlük, `services/auth.verify_password` (her hata = yanlış parola), ölü `field_encryption` / `core.crypto` (çağıranı yok; `decrypt_field` hatada şifreli metni döndürür — kullanılırsa düzeltilmeli).
9. **narrative-fallback P3** — 29 yer: `_generate_*_narrative` ve LLM zenginleştirme `except Exception` -> deterministik metin. Rakamlar etkilenmez ama ReasoningLoop olayıyla aynı şekil. Öneri: `llm_structured._template_or_raise` kalıbını paylaşılan yardımcıya taşı ve hepsine uygula.
10. **orchestration P3 / worker-sidesteps P3 / api-misc P3 / uncategorised P3** — Boru hattı aşama hataları WARNING/DEBUG (alan sentezden eksik kalır = "eksik veri eksik gösterilir" ilkesine uygun ama sayılmıyor), worker yan adımları, uç noktaların isteğe bağlı yan adımları. Öneri: önce `degraded.report` ile sayaç ekle (davranış değişmez), sonra tek tek daralt.

Hepsinde aynı çözüm: yalnız beklenen istisnaları yakala (`csv.Error`, `ValueError`, `OperationalError`, sağlayıcı hataları) veya `degraded.soft_fail(site, exc)`; her biri için `TypeError` enjekte eden bir test ve `tests/silent_failure_allowlist.py` içindeki `DEFERRED_A` satırının silinmesi (tavan sabiti `DEFERRED_A_CEILING` düşürülür).

## Dokunulmayan dosyalar (başka ajan değiştiriyor): bulgular

Düzeltilmedi; sahibi PR'ını indirdikten sonra aynı kalıpla ele alınmalı. İzleme: allow-list'te `OFF_LIMITS`.

- `services/usage_meter.py` (4): `record_usage_event` hatada DEBUG ve olay **kaydedilmez**; `get_org_plan` hatada **"free"**; `get_monthly_usage` hatada **0** (kota "hiç kullanılmamış" okunur: sınırsız yükleme); `prune_old_usage_events` 0. Üçü de bu PR'ın konusu olan türden. Postgres'te sorgu hatası işlemi iptal eder; SAVEPOINT bunu hafifletti ama hata yine DEBUG'da yutuluyor.
- `services/privacy/tombstone.py:126` `org_erased_now`: hatada **`False`** ("silinmemiş") döner: silinen bir şirkete yazma/okuma, tombstone okunamadığında serbest kalır (WARNING). Gizlilik yolu; en önemli bulgu. Öneri: hatada `True`'ya (kapalı kalma) veya yeniden fırlatma.
- `services/privacy/export_flow.py` (3): `build_export` hatada `fresh`/`'missing'`; `enqueue` `False`. `services/privacy/ephemeral.py` (2): süpürme hatası değer olarak döner. `erasure_flow.py` (3), `retention.py` (2), `jobs.py` (4): ERROR'a yazılıyor ama sayılmıyor; silme/tutma işi başarısız olduğunda operatör uyarısı yok.
- `platform/llm_egress/*` (7): `audit.persist_call_log._write` ve `refusals.refuse` denetim satırı yazımını DEBUG'da yutuyor (red kaydı yazılamazsa sayaç artıyor ama defter boş kalır); `dictionary._load` hatada `False`; `policy.effective_mode` hatada geri düşüş modu (WARNING); `session.restore_obj` hatada ayrıştırılmış nesne olduğu gibi (maskeli ad geri konmadan).
- `services/temporal_intelligence.py` (5): `_read_from_db` / `_read_from_redis` hatada `[]` ("geçmiş analiz yok" — ajan önceki dönemi hatırlamaz), `_persist_to_db` DEBUG.

## Regresyon koruması

`tests/test_silent_failure_guard.py`: yeni geniş işleyici ya daraltılmalı, programlama hatasını yeniden fırlatmalı / `degraded` çağırmalı ya da gerekçeli bir B/C girdisi almalı; allow-list'te artık var olmayan işleyici kalırsa ve ertelenen A borcu artarsa kırmızı olur. Tarayıcının kendisi örnek kaynakla test edilir.

## Riskler / dikkat

- Eskiden 200 + boş veri döndüren uçlar (uyarı geçmişi/kuralları, çelişkiler, ihlaller, SOX durumu, SMMM onay paketi, analitik, PDF raporu) artık veritabanı okunamazsa **503** döner. Arayüz 503'ü "okunamadı" olarak göstermeli (bu PR arayüze dokunmadı; denetlenmedi).
- Programlama hatası artık yayıldığı için bu yollardaki gerçek, o güne dek gizli hatalar 500 olarak görünür hale gelir. Postgres'te çalıştığı `test_silent_failures_postgres.py` ile CI'da kanıtlanır.
- `scheduled_sync._load_active_schedules`, `scan_support.active_orgs`, `notification._save_in_app` ve `semantic.load_open_conflicts` hatayı çağırana yayar: zamanlayıcı işi "başarısız" işaretler (önceden "tamam"). Yeniden deneme davranışı `schedule_runner` defterine bağlı.

## Tam envanter

Satır numaraları `origin/master` (merge tabanı) üzerindedir. "Yutulan" her satırda `Exception` ailesidir (programlama hataları dahil); sütun, çağıranın **gördüğünü** ve eylemi anlatır.

| dosya:satır | Çağıranın gördüğü (yutulunca) | Sınıf | Eylem |
|---|---|---|---|
| `agents/alert_agent.py:327` | döner: `SkillResult(ok=False, detail=f'Alert err` (log: exception) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `agents/anomaly_agent.py:444` | döner: `f'Toplam {len(anomalies)} adet anomali t` (log: debug) | A (ertelendi) | narrative-fallback P3: a bug in the AI-narrative step silently becomes the deterministic text (same shape as the ReasoningLoop incident); the figures themselves are not affected |
| `agents/anomaly_agent.py:519` | döner: `SkillResult(ok=False, detail=f'Anomaly d` (log: exception) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `agents/audit/controls_agent.py:91` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | csv-row-skip P1: a per-row `except Exception: pass` drops every row if the row code has a bug: the file reads as 'no controls / departures / policies / KRIs' |
| `agents/audit/controls_agent.py:196` | kısmi sonuç / hata alanı (log yok) | B | Kalır (allow-list): sets result['error'] and writes a failed step log: the failure is in the result |
| `agents/audit/coverage_agent.py:100` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | csv-row-skip P1: a per-row `except Exception: pass` drops every row if the row code has a bug: the file reads as 'no controls / departures / policies / KRIs' |
| `agents/audit/coverage_agent.py:197` | kısmi sonuç / hata alanı (log yok) | B | Kalır (allow-list): sets result['error'] and writes a failed step log: the failure is in the result |
| `agents/audit/findings_agent.py:88` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | csv-row-skip P1: a per-row `except Exception: pass` drops every row if the row code has a bug: the file reads as 'no controls / departures / policies / KRIs' |
| `agents/audit/findings_agent.py:201` | kısmi sonuç / hata alanı (log yok) | B | Kalır (allow-list): sets result['error'] and writes a failed step log: the failure is in the result |
| `agents/audit/orchestrator.py:368` | adım atlanır, yalnız log (log: warning) | A (ertelendi) | orchestration P3: pipeline summary/enrichment step swallowed |
| `agents/audit/orchestrator.py:513` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | orchestration P3: pipeline summary/enrichment step swallowed |
| `agents/budget_agent.py:200` | döner: `f"Total variance is {budget.get('total_v` (log: debug) | A (ertelendi) | narrative-fallback P3: a bug in the AI-narrative step silently becomes the deterministic text (same shape as the ReasoningLoop incident); the figures themselves are not affected |
| `agents/budget_agent.py:266` | döner: `SkillResult(ok=False, detail=f'Budget er` (log: exception) | A (ertelendi) | narrative-fallback P3: narrative placeholder on any error |
| `agents/cashflow_agent.py:347` | döner: `SkillResult(ok=False, detail=f'Cash flow` (log: exception) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `agents/causal_agent.py:147` | döner: `_correlation_causality_proxy(cause_serie` (log: warning) | A (ertelendi) | numbers P2: Granger test failure silently becomes the correlation proxy / the pair is skipped |
| `agents/causal_agent.py:173` | öğe atlanır (log yok) | A (ertelendi) | numbers P2: Granger test failure silently becomes the correlation proxy / the pair is skipped |
| `agents/causal_agent.py:221` | öğe atlanır (log yok) | A (ertelendi) | numbers P2: Granger test failure silently becomes the correlation proxy / the pair is skipped |
| `agents/ceo/board_deck_agent.py:193` | döner: `None` (log: debug) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/ceo/board_deck_agent.py:594` | döner: `CEOSkillResult(ok=False, detail=f'BoardD` (log: exception) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/ceo/okr_agent.py:457` | döner: `' '.join(parts)` (log: warning) | A (ertelendi) | narrative-fallback P3: a bug in the AI-narrative step silently becomes the deterministic text (same shape as the ReasoningLoop incident); the figures themselves are not affected |
| `agents/ceo/okr_agent.py:504` | döner: `None` (log: warning) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/ceo/okr_agent.py:576` | döner: `{**state, 'logs': logs}` (log: exception) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/ceo/orchestrator.py:121` | adım atlanır, yalnız log (log: warning) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/ceo/orchestrator.py:139` | adım atlanır, yalnız log (log: warning) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/ceo/orchestrator.py:156` | adım atlanır, yalnız log (log: warning) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/ceo/orchestrator.py:173` | adım atlanır, yalnız log (log: warning) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/ceo/orchestrator.py:189` | adım atlanır, yalnız log (log: warning) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/ceo/orchestrator.py:417` | adım atlanır, yalnız log (log: warning) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/ceo/strategic_priorities_agent.py:203` | döner: `CEOSkillResult(ok=False, detail=f'Strate` (log: exception) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/ceo/strategic_priorities_agent.py:187` | adım atlanır, yalnız log (log: warning) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/ceo/swot_agent.py:387` | döner: `fallback` (log: debug) | A (ertelendi) | narrative-fallback P3: LLM enrichment failure -> fallback text at DEBUG |
| `agents/ceo/swot_agent.py:419` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | narrative-fallback P3: a bug in the AI-narrative step silently becomes an empty / default narrative |
| `agents/ceo/synthesis_agent.py:781` | döner: `CEOSkillResult(ok=False, detail=f'Synthe` (log: exception) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/checkpointer.py:79` | döner: `False` (log yok) | B | Kalır (allow-list): backend probe; falls back to the memory/sqlite saver (preflight flags it in production) |
| `agents/checkpointer.py:237` | döner: `saver` (log: warning) | B | Kalır (allow-list): backend probe; falls back to the memory/sqlite saver (preflight flags it in production) |
| `agents/checkpointer.py:306` | döner: `_StubMemorySaver()` (log: warning) | B | Kalır (allow-list): backend probe; falls back to the memory/sqlite saver (preflight flags it in production) |
| `agents/checkpointer.py:423` | döner: `'sqlite'` (log yok) | B | Kalır (allow-list): backend probe; falls back to the memory/sqlite saver (preflight flags it in production) |
| `agents/checkpointer.py:451` | varsayılan: `exc` (log: warning) | B | Kalır (allow-list): backend probe; falls back to the memory/sqlite saver (preflight flags it in production) |
| `agents/chro/attrition_agent.py:35` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | csv-row-skip P1: date parse failure -> None |
| `agents/chro/attrition_agent.py:114` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | csv-row-skip P1: a per-row `except Exception: pass` drops every row if the row code has a bug: the file reads as 'no controls / departures / policies / KRIs' |
| `agents/chro/attrition_agent.py:265` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | narrative-fallback P3: a bug in the AI-narrative step silently becomes the deterministic text (same shape as the ReasoningLoop incident); the figures themselves are not affected |
| `agents/chro/attrition_agent.py:343` | kısmi sonuç / hata alanı (log yok) | B | Kalır (allow-list): sets result['error'] and writes a failed step log: the failure is in the result |
| `agents/chro/attrition_agent.py:321` | adım atlanır, yalnız log (log: warning) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `agents/chro/compensation_agent.py:112` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | csv-row-skip P1: a per-row `except Exception: pass` drops every row if the row code has a bug: the file reads as 'no controls / departures / policies / KRIs' |
| `agents/chro/compensation_agent.py:239` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | narrative-fallback P3: a bug in the AI-narrative step silently becomes the deterministic text (same shape as the ReasoningLoop incident); the figures themselves are not affected |
| `agents/chro/compensation_agent.py:299` | kısmi sonuç / hata alanı (log yok) | B | Kalır (allow-list): sets result['error'] and writes a failed step log: the failure is in the result |
| `agents/chro/headcount_agent.py:96` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | csv-row-skip P1: a per-row `except Exception: pass` drops every row if the row code has a bug: the file reads as 'no controls / departures / policies / KRIs' |
| `agents/chro/headcount_agent.py:220` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | narrative-fallback P3: a bug in the AI-narrative step silently becomes the deterministic text (same shape as the ReasoningLoop incident); the figures themselves are not affected |
| `agents/chro/headcount_agent.py:279` | kısmi sonuç / hata alanı (log yok) | B | Kalır (allow-list): sets result['error'] and writes a failed step log: the failure is in the result |
| `agents/chro/orchestrator.py:206` | kısmi sonuç / hata alanı (log yok) | A (ertelendi) | orchestration P3: pipeline summary/enrichment step swallowed |
| `agents/chro/orchestrator.py:296` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | orchestration P3: pipeline summary/enrichment step swallowed |
| `agents/chro/survival.py:399` | döner: `float(record.get('tenure_years', 1)) * 1` (log yok) | A (ertelendi) | numbers P2: tenure / compensation gap default (12 months, 0.0) on any error |
| `agents/chro/survival.py:410` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | numbers P2: tenure / compensation gap default (12 months, 0.0) on any error |
| `agents/cmo/attribution.py:243` | döner: `len([j for j in self.journeys if j]) / m` (log yok) | A (ertelendi) | numbers P2: conversion rate fallback on any error |
| `agents/cmo/campaign_agent.py:315` | döner: `f"Toplam {spend:,.0f} reklam harcaması {` (log yok) | A (ertelendi) | narrative-fallback P3: a bug in the AI-narrative step silently becomes the deterministic text (same shape as the ReasoningLoop incident); the figures themselves are not affected |
| `agents/cmo/campaign_agent.py:377` | döner: `{'campaigns': None, 'error': f'CampaignA` (log: exception) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `agents/cmo/campaign_agent.py:353` | adım atlanır, yalnız log (log: warning) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `agents/cmo/campaign_agent.py:367` | varsayılan: `''` (log yok) | A (ertelendi) | narrative-fallback P3: a bug in the AI-narrative step silently becomes an empty / default narrative |
| `agents/cmo/cohort_agent.py:275` | döner: `f'Analyzed {n} cohorts: 30-day retention` (log yok) | A (ertelendi) | narrative-fallback P3: a bug in the AI-narrative step silently becomes the deterministic text (same shape as the ReasoningLoop incident); the figures themselves are not affected |
| `agents/cmo/cohort_agent.py:323` | döner: `{'cohorts': None, 'error': f'CohortAgent` (log: exception) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `agents/cmo/cohort_agent.py:313` | varsayılan: `''` (log yok) | A (ertelendi) | narrative-fallback P3: a bug in the AI-narrative step silently becomes an empty / default narrative |
| `agents/cmo/funnel_agent.py:289` | döner: `f"{won} customers converted from {total}` (log yok) | A (ertelendi) | narrative-fallback P3: a bug in the AI-narrative step silently becomes the deterministic text (same shape as the ReasoningLoop incident); the figures themselves are not affected |
| `agents/cmo/funnel_agent.py:334` | döner: `{'funnel': None, 'error': f'FunnelAgent ` (log: exception) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `agents/cmo/funnel_agent.py:324` | varsayılan: `''` (log yok) | A (ertelendi) | narrative-fallback P3: a bug in the AI-narrative step silently becomes an empty / default narrative |
| `agents/cmo/orchestrator.py:191` | adım atlanır, yalnız log (log: warning) | A (ertelendi) | orchestration P3: pipeline summary/enrichment step swallowed |
| `agents/cmo/orchestrator.py:313` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | orchestration P3: pipeline summary/enrichment step swallowed |
| `agents/compliance/orchestrator.py:291` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | orchestration P3: pipeline summary/enrichment step swallowed |
| `agents/compliance/orchestrator.py:348` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | orchestration P3: pipeline summary/enrichment step swallowed |
| `agents/compliance/orchestrator.py:451` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | orchestration P3: pipeline summary/enrichment step swallowed |
| `agents/compliance/policies_agent.py:26` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | csv-row-skip P1: date parse failure -> None |
| `agents/compliance/policies_agent.py:81` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | csv-row-skip P1: a per-row `except Exception: pass` drops every row if the row code has a bug: the file reads as 'no controls / departures / policies / KRIs' |
| `agents/compliance/policies_agent.py:193` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | narrative-fallback P3: a bug in the AI-narrative step silently becomes the deterministic text (same shape as the ReasoningLoop incident); the figures themselves are not affected |
| `agents/compliance/policies_agent.py:252` | kısmi sonuç / hata alanı (log yok) | B | Kalır (allow-list): sets result['error'] and writes a failed step log: the failure is in the result |
| `agents/compliance/regulations_agent.py:153` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | csv-row-skip P1: a per-row `except Exception: pass` drops every row if the row code has a bug: the file reads as 'no controls / departures / policies / KRIs' |
| `agents/compliance/regulations_agent.py:464` | kısmi sonuç / hata alanı (log: exception) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `agents/compliance/violations_agent.py:141` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | csv-row-skip P1: a per-row `except Exception: pass` drops every row if the row code has a bug: the file reads as 'no controls / departures / policies / KRIs' |
| `agents/compliance/violations_agent.py:432` | kısmi sonuç / hata alanı (log: exception) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `agents/coo/orchestrator.py:209` | adım atlanır, yalnız log (log: warning) | A (ertelendi) | orchestration P3: pipeline summary/enrichment step swallowed |
| `agents/coo/orchestrator.py:367` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | orchestration P3: pipeline summary/enrichment step swallowed |
| `agents/coo/process_agent.py:426` | döner: `f'{n} süreç analiz edildi; ortalama döng` (log yok) | A (ertelendi) | narrative-fallback P3: a bug in the AI-narrative step silently becomes the deterministic text (same shape as the ReasoningLoop incident); the figures themselves are not affected |
| `agents/coo/process_agent.py:484` | döner: `{'processes': None, 'error': f'ProcessAg` (log: exception) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `agents/coo/process_agent.py:465` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | narrative-fallback P3: a bug in the AI-narrative step silently becomes an empty / default narrative |
| `agents/coo/resource_agent.py:275` | döner: `f"{hc} FTEs at {util:.0%} average utiliz` (log yok) | A (ertelendi) | narrative-fallback P3: a bug in the AI-narrative step silently becomes the deterministic text (same shape as the ReasoningLoop incident); the figures themselves are not affected |
| `agents/coo/resource_agent.py:317` | döner: `{'resources': None, 'error': f'ResourceA` (log: exception) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `agents/coo/resource_agent.py:307` | varsayılan: `''` (log yok) | A (ertelendi) | narrative-fallback P3: a bug in the AI-narrative step silently becomes an empty / default narrative |
| `agents/coo/sla_agent.py:536` | döner: `f'{total} bilet analiz edildi; SLA ihlal` (log yok) | A (ertelendi) | narrative-fallback P3: a bug in the AI-narrative step silently becomes the deterministic text (same shape as the ReasoningLoop incident); the figures themselves are not affected |
| `agents/coo/sla_agent.py:595` | döner: `{'sla': None, 'error': f'SLAAgent error:` (log: exception) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `agents/coo/sla_agent.py:573` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | narrative-fallback P3: a bug in the AI-narrative step silently becomes an empty / default narrative |
| `agents/cto/incident_agent.py:338` | döner: `CTOSkillResult(ok=False, detail=f'Incide` (log: exception) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `agents/cto/infra_agent.py:305` | döner: `CTOSkillResult(ok=False, detail=f'InfraA` (log: exception) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `agents/cto/orchestrator.py:253` | varsayılan: `f'Teknoloji risk skoru: {_score_text(ove` (log: warning) | A (ertelendi) | orchestration P3: pipeline summary/enrichment step swallowed |
| `agents/cto/orchestrator.py:378` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | orchestration P3: pipeline summary/enrichment step swallowed |
| `agents/cto/tech_debt_agent.py:252` | döner: `CTOSkillResult(ok=False, detail=f'TechDe` (log: exception) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `agents/cto/velocity_agent.py:313` | döner: `CTOSkillResult(ok=False, detail=f'Veloci` (log: exception) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `agents/data_ingestion.py:596` | döner: `SkillResult(ok=False, detail=ingest_hata` (log: exception) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `agents/forecast_agent.py:96` | döner: `{}` (log yok) | A (ertelendi) | numbers P2: seasonality {} = 'no seasonality' on any error |
| `agents/forecast_agent.py:508` | döner: `SkillResult(ok=False, detail=f'Forecast ` (log: exception) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `agents/forecast_montecarlo.py:140` | döner: `{}` (log: warning) | A (ertelendi) | numbers P2: Monte-Carlo band {} on any error (logged WARNING, not counted) |
| `agents/multi_period_agent.py:302` | döner: `SkillResult(ok=False, detail=f'Multi-per` (log: exception) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `agents/narrative_guard.py:37` | döner: `ACIKLAMA_YOK` (log: warning) | A (ertelendi) | narrative-fallback P3: narrative placeholder on any error |
| `agents/nl_query_engine.py:300` | döner: `{'answer': answer, 'follow_ups': [], 'in` (log: warning) | A (ertelendi) | narrative-fallback P3: NL insight fallback |
| `agents/nl_query_engine.py:404` | kısmi sonuç / hata alanı (log: warning) | A (ertelendi) | narrative-fallback P3: NL insight fallback |
| `agents/nl_query_engine.py:393` | varsayılan: `[]` (log yok) | A (ertelendi) | narrative-fallback P3: NL insight fallback |
| `agents/orchestration/auto_chain.py:141` | döner: `None` (log: debug) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/orchestration/auto_chain.py:131` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/orchestration/auto_chain.py:328` | döner: `conductor_plan_dict` (log: warning) | B | Kalır (allow-list): auto-chain stage: failure logged, the downstream domain is absent (missing shown as missing) |
| `agents/orchestration/auto_chain.py:232` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/orchestration/auto_chain.py:213` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/orchestration/auto_chain.py:315` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/orchestration/auto_chain.py:325` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/orchestration/auto_chain.py:368` | adım atlanır, yalnız log (log: warning) | B | Kalır (allow-list): auto-chain stage: failure logged, the downstream domain is absent (missing shown as missing) |
| `agents/orchestration/auto_chain.py:415` | adım atlanır, yalnız log (log: warning) | B | Kalır (allow-list): auto-chain stage: failure logged, the downstream domain is absent (missing shown as missing) |
| `agents/orchestration/auto_chain.py:446` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/orchestration/auto_chain.py:444` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/orchestration/auto_chain.py:485` | adım atlanır, yalnız log (log: warning) | B | Kalır (allow-list): auto-chain stage: failure logged, the downstream domain is absent (missing shown as missing) |
| `agents/orchestration/auto_chain.py:515` | adım atlanır, yalnız log (log: warning) | B | Kalır (allow-list): auto-chain stage: failure logged, the downstream domain is absent (missing shown as missing) |
| `agents/orchestration/auto_chain.py:605` | adım atlanır, yalnız log (log: warning) | B | Kalır (allow-list): auto-chain stage: failure logged, the downstream domain is absent (missing shown as missing) |
| `agents/orchestration/auto_chain.py:707` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/orchestration/cross_domain_hub.py:150` | varsayılan: `None` (log yok) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/orchestration/domain_analysis.py:172` | döner: `None` (log: warning) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/orchestration/domain_analysis.py:278` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/orchestration/erp_sync_runner.py:78` | kısmi sonuç / hata alanı (log: error) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/orchestration/proactive_alerts.py:174` | döner: `{'alerts_created': 0, 'error': str(exc)}` (log: error) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/orchestration/proactive_alerts.py:214` | döner: `{'scanned': 0, 'error': str(exc)}` (log: error) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/orchestration/proactive_alerts.py:195` | kısmi sonuç / hata alanı (log yok) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/orchestration/proactive_alerts.py:227` | adım atlanır, yalnız log (log: exception) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/orchestration/proactive_alerts.py:252` | döner: `None` (log: warning) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/orchestration/proactive_alerts.py:370` | döner: `None` (log: warning) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/orchestration/proactive_alerts.py:428` | kısmi sonuç / hata alanı (log: warning) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/orchestration/proactive_alerts.py:585` | kısmi sonuç / hata alanı (log: warning) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/orchestration/risk_cascade_bridge.py:148` | döner: `KRICascadeLink(kri_name=kri_name, kri_ca` (log: warning) | A (ertelendi) | orchestration P3: pipeline stage failure at WARNING/DEBUG: the domain is simply absent from the synthesis |
| `agents/orchestrator.py:118` | döner: `{}` (log: warning) | A (ertelendi) | orchestration P3: pipeline node failure logged at WARNING |
| `agents/orchestrator.py:170` | adım atlanır, yalnız log (log: warning) | A (ertelendi) | orchestration P3: pipeline node failure logged at WARNING |
| `agents/orchestrator.py:465` | döner: `build_cfo_graph().compile()` (log: warning) | A (ertelendi) | orchestration P3: pipeline node failure logged at WARNING |
| `agents/orchestrator.py:596` | adım atlanır, yalnız log (log: warning) | A (ertelendi) | orchestration P3: pipeline node failure logged at WARNING |
| `agents/pnl_agent.py:213` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | narrative-fallback P3: a bug in the AI-narrative step silently becomes the deterministic text (same shape as the ReasoningLoop incident); the figures themselves are not affected |
| `agents/pnl_agent.py:266` | döner: `SkillResult(ok=False, detail=f'P&L error` (log: exception) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `agents/report_agent.py:252` | döner: `SkillResult(ok=False, detail=f'Report er` (log: exception) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `agents/risk/kri_agent.py:98` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | csv-row-skip P1: a per-row `except Exception: pass` drops every row if the row code has a bug: the file reads as 'no controls / departures / policies / KRIs' |
| `agents/risk/kri_agent.py:251` | kısmi sonuç / hata alanı (log yok) | B | Kalır (allow-list): sets result['error'] and writes a failed step log: the failure is in the result |
| `agents/risk/loss_agent.py:90` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | csv-row-skip P1: a per-row `except Exception: pass` drops every row if the row code has a bug: the file reads as 'no controls / departures / policies / KRIs' |
| `agents/risk/loss_agent.py:267` | kısmi sonuç / hata alanı (log yok) | B | Kalır (allow-list): sets result['error'] and writes a failed step log: the failure is in the result |
| `agents/risk/orchestrator.py:184` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | orchestration P3: pipeline summary/enrichment step swallowed |
| `agents/risk/orchestrator.py:249` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | orchestration P3: pipeline summary/enrichment step swallowed |
| `agents/risk/orchestrator.py:232` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | orchestration P3: pipeline summary/enrichment step swallowed |
| `agents/risk/register_agent.py:112` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | csv-row-skip P1: a per-row `except Exception: pass` drops every row if the row code has a bug: the file reads as 'no controls / departures / policies / KRIs' |
| `agents/risk/register_agent.py:268` | kısmi sonuç / hata alanı (log yok) | B | Kalır (allow-list): sets result['error'] and writes a failed step log: the failure is in the result |
| `agents/tax_agent.py:329` | döner: `_tax_narrative_template(tax)` (log: debug) | A (ertelendi) | narrative-fallback P3: a bug in the AI-narrative step silently becomes the deterministic text (same shape as the ReasoningLoop incident); the figures themselves are not affected |
| `agents/tax_agent.py:416` | döner: `SkillResult(ok=False, detail=f'Tax error` (log: exception) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `agents/tr_vertical.py:231` | kısmi sonuç / hata alanı (log: exception) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `agents/tr_vertical.py:256` | kısmi sonuç / hata alanı (log: exception) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `api/agent_jobs.py:212` | kısmi sonuç / hata alanı (log: error) | B | Kalır (allow-list): agent job: failure recorded on the job |
| `api/agent_jobs.py:207` | adım atlanır, yalnız log (log: warning) | B | Kalır (allow-list): agent job: failure recorded on the job |
| `api/analysis.py:215` | döner: `False` (log yok) | A (ertelendi) | api-misc P3: optional side step of an endpoint swallowed at DEBUG/silent |
| `api/anomalies.py:210` | kısmi sonuç / hata alanı (log: warning) | A (ertelendi) | api-misc P3: optional side step of an endpoint swallowed at DEBUG/silent |
| `api/anomalies.py:344` | kısmi sonuç / hata alanı (log yok) | A (ertelendi) | api-misc P3: optional side step of an endpoint swallowed at DEBUG/silent |
| `api/bot_webhooks.py:115` | döner: `{'status': 'error', 'detail': str(exc)}` (log: error) | B | Kalır (allow-list): bot webhook returns status=error |
| `api/brief.py:53` | varsayılan: `None` (log: warning) | A (ertelendi) | context-loaders P2: context loader returns {} / None: the analysis runs on 'no context' at DEBUG |
| `api/brief.py:112` | varsayılan: `{}` (log yok) | A (ertelendi) | context-loaders P2: context loader returns {} / None: the analysis runs on 'no context' at DEBUG |
| `api/cascade.py:95` | döner: `{}` (log yok) | A (ertelendi) | context-loaders P2: context loader returns {} / None: the analysis runs on 'no context' at DEBUG |
| `api/cascade.py:158` | döner: `{}` (log: debug) | A (ertelendi) | context-loaders P2: context loader returns {} / None: the analysis runs on 'no context' at DEBUG |
| `api/ceo.py:630` | adım atlanır, yalnız log (log: warning) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `api/chat.py:656` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | api-misc P3: optional side step of an endpoint swallowed at DEBUG/silent |
| `api/chat.py:735` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | api-misc P3: optional side step of an endpoint swallowed at DEBUG/silent |
| `api/chat.py:782` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | api-misc P3: optional side step of an endpoint swallowed at DEBUG/silent |
| `api/chro.py:74` | adım atlanır, yalnız log (log: warning) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `api/cmo.py:92` | adım atlanır, yalnız log (log: warning) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `api/comparison.py:78` | adım atlanır, yalnız log (log: warning) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `api/compliance_extended.py:154` | döner: `{'critical_unacked': None, 'medium_count` (log: debug) | A (ertelendi) | compliance P1: SOX anomaly stats None fields ('unknown') at DEBUG |
| `api/compliance_extended.py:637` | adım atlanır, yalnız log (log: exception) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `api/compliance_extended.py:654` | adım atlanır, yalnız log (log: exception) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `api/connectors.py:167` | adım atlanır, yalnız log (log: warning) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `api/coo.py:92` | adım atlanır, yalnız log (log: warning) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `api/data_quality.py:163` | adım atlanır, yalnız log (log: warning) | A (ertelendi) | api-misc P3: optional side step of an endpoint swallowed at DEBUG/silent |
| `api/data_quality.py:237` | varsayılan: `f'Dosya yükleme başarısız: {exc}'` (log: error) | A (ertelendi) | api-misc P3: optional side step of an endpoint swallowed at DEBUG/silent |
| `api/data_quality.py:222` | varsayılan: `'Dosya yüklendi ancak analiz başlatılama` (log: exception) | A (ertelendi) | api-misc P3: optional side step of an endpoint swallowed at DEBUG/silent |
| `api/data_quality.py:316` | varsayılan: `body.csv_content.encode(body.encoding, e` (log yok) | A (ertelendi) | api-misc P3: optional side step of an endpoint swallowed at DEBUG/silent |
| `api/demo.py:168` | kısmi sonuç / hata alanı (log: warning) | B | Kalır (allow-list): demo seeding: logged, response says what failed |
| `api/demo.py:172` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | uncategorised P3: silent (no log or DEBUG) and a default is returned / the step is skipped |
| `api/demo.py:252` | adım atlanır, yalnız log (log: warning) | B | Kalır (allow-list): demo seeding: logged, response says what failed |
| `api/demo.py:289` | adım atlanır, yalnız log (log: error) | B | Kalır (allow-list): demo seeding: logged, response says what failed |
| `api/demo.py:380` | varsayılan: `None` (log yok) | A (ertelendi) | uncategorised P3: silent (no log or DEBUG) and a default is returned / the step is skipped |
| `api/domain_analysis.py:79` | adım atlanır, yalnız log (log: warning) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `api/efatura.py:270` | adım atlanır, yalnız log (log: warning) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `api/integrations_extended.py:243` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | api-misc P3: optional side step of an endpoint swallowed at DEBUG/silent |
| `api/integrations_github.py:56` | adım atlanır, yalnız log (log: warning) | B | Kalır (allow-list): GitHub config storage / API: logged, explicit error in the response |
| `api/integrations_github.py:97` | adım atlanır, yalnız log (log: warning) | B | Kalır (allow-list): GitHub config storage / API: logged, explicit error in the response |
| `api/integrations_github.py:112` | adım atlanır, yalnız log (log: warning) | B | Kalır (allow-list): GitHub config storage / API: logged, explicit error in the response |
| `api/integrations_github.py:280` | varsayılan: `{'error': str(exc)}` (log: error) | B | Kalır (allow-list): GitHub config storage / API: logged, explicit error in the response |
| `api/multidomain_cf.py:121` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | context-loaders P2: context loader returns {} / None: the analysis runs on 'no context' at DEBUG |
| `api/multidomain_cf.py:145` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | context-loaders P2: context loader returns {} / None: the analysis runs on 'no context' at DEBUG |
| `api/multidomain_cf.py:172` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | context-loaders P2: context loader returns {} / None: the analysis runs on 'no context' at DEBUG |
| `api/ops.py:72` | döner: `_check(False, required=required, code=f'` (log yok) | B | Kalır (allow-list): health/readiness probes: a failed check is reported as failed/unreadable |
| `api/ops.py:117` | döner: `{'redis': down, 'worker': skipped, 'sche` (log yok) | B | Kalır (allow-list): health/readiness probes: a failed check is reported as failed/unreadable |
| `api/ops.py:200` | döner: `False` (log yok) | B | Kalır (allow-list): health/readiness probes: a failed check is reported as failed/unreadable |
| `api/ops.py:213` | varsayılan: `None` (log yok) | B | Kalır (allow-list): health/readiness probes: a failed check is reported as failed/unreadable |
| `api/ops.py:259` | varsayılan: `_check(False, required=production, code=` (log yok) | B | Kalır (allow-list): health/readiness probes: a failed check is reported as failed/unreadable |
| `api/ops.py:267` | varsayılan: `{'error': 'unreadable'}` (log yok) | B | Kalır (allow-list): health/readiness probes: a failed check is reported as failed/unreadable |
| `api/ops.py:272` | varsayılan: `{'error': 'unreadable'}` (log yok) | B | Kalır (allow-list): health/readiness probes: a failed check is reported as failed/unreadable |
| `api/reports_pdf.py:95` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | api-misc P3: optional side step of an endpoint swallowed at DEBUG/silent |
| `api/reports_pdf.py:246` | varsayılan: `None` (log: exception) | A (ertelendi) | api-misc P3: optional side step of an endpoint swallowed at DEBUG/silent |
| `api/risk.py:401` | adım atlanır, yalnız log (log: warning) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `api/semantic.py:230` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | api-misc P3: optional side step of an endpoint swallowed at DEBUG/silent |
| `api/semantic.py:241` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | api-misc P3: optional side step of an endpoint swallowed at DEBUG/silent |
| `api/sso.py:136` | döner: `RedirectResponse(url=f'{error_url}&reaso` (log: error) | B | Kalır (allow-list): SSO callback redirects with an explicit error reason |
| `api/sso.py:145` | döner: `RedirectResponse(url=f'{error_url}&reaso` (log: error) | B | Kalır (allow-list): SSO callback redirects with an explicit error reason |
| `api/swot.py:79` | döner: `{}` (log: debug) | A (ertelendi) | context-loaders P2: context loader returns {} / None: the analysis runs on 'no context' at DEBUG |
| `api/swot.py:102` | döner: `{}` (log: debug) | A (ertelendi) | context-loaders P2: context loader returns {} / None: the analysis runs on 'no context' at DEBUG |
| `api/sync_schedules.py:158` | varsayılan: `{}` (log yok) | A (ertelendi) | lists P2: schedule list [] on any error |
| `api/sync_schedules.py:204` | varsayılan: `[]` (log: warning) | A (ertelendi) | lists P2: schedule list [] on any error |
| `api/system.py:55` | döner: `{'ok': False, 'detail': type(exc).__name` (log yok) | C | Kalır (allow-list): Redis/cache layer is optional; the authoritative store is read next |
| `api/system.py:80` | döner: `{'analysis': -1, 'maintenance': -1}` (log yok) | B | Kalır (allow-list): health/ops endpoint: failed probe is reported (False / -1 / error type) |
| `api/system.py:95` | varsayılan: `False` (log yok) | B | Kalır (allow-list): health/ops endpoint: failed probe is reported (False / -1 / error type) |
| `api/system.py:222` | varsayılan: `type(exc).__name__` (log yok) | B | Kalır (allow-list): health/ops endpoint: failed probe is reported (False / -1 / error type) |
| `api/system.py:310` | hiçbir şey (adım sessizce atlanır) (log yok) | B | Kalır (allow-list): health/ops endpoint: failed probe is reported (False / -1 / error type) |
| `api/system.py:428` | hiçbir şey (adım sessizce atlanır) (log yok) | B | Kalır (allow-list): health/ops endpoint: failed probe is reported (False / -1 / error type) |
| `api/system.py:447` | hiçbir şey (adım sessizce atlanır) (log yok) | B | Kalır (allow-list): health/ops endpoint: failed probe is reported (False / -1 / error type) |
| `api/system.py:476` | hiçbir şey (adım sessizce atlanır) (log yok) | B | Kalır (allow-list): health/ops endpoint: failed probe is reported (False / -1 / error type) |
| `api/system.py:493` | hiçbir şey (adım sessizce atlanır) (log yok) | B | Kalır (allow-list): health/ops endpoint: failed probe is reported (False / -1 / error type) |
| `api/upload.py:124` | varsayılan: `'failed'` (log: exception) | A (ertelendi) | api-misc P3: optional side step of an endpoint swallowed at DEBUG/silent |
| `api/upload.py:148` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | api-misc P3: optional side step of an endpoint swallowed at DEBUG/silent |
| `api/ws_alerts.py:114` | öğe atlanır (log yok) | C | Kalır (allow-list): websocket peer already gone: skipping a frame is harmless |
| `api/ws_alerts.py:140` | öğe atlanır (log: debug) | C | Kalır (allow-list): websocket peer already gone: skipping a frame is harmless |
| `api/ws_alerts.py:223` | kısmi sonuç / hata alanı (log: exception) | B | Kalır (allow-list): websocket heartbeat / ack: logged |
| `api/ws_alerts.py:304` | döner: `{'data': {'channel': 'slack', 'sent': Fa` (log yok) | C | Kalır (allow-list): websocket peer already gone: skipping a frame is harmless |
| `api/ws_stream.py:54` | döner: `False` (log: warning) | B | Kalır (allow-list): websocket: error frame sent / connection closed |
| `api/ws_stream.py:102` | adım atlanır, yalnız log (log: warning) | B | Kalır (allow-list): websocket: error frame sent / connection closed |
| `api/ws_stream.py:256` | kısmi sonuç / hata alanı (log: error) | B | Kalır (allow-list): websocket: error frame sent / connection closed |
| `api/ws_stream.py:193` | varsayılan: `None` (log: warning) | B | Kalır (allow-list): websocket: error frame sent / connection closed |
| `api/ws_stream.py:238` | kısmi sonuç / hata alanı (log: error) | B | Kalır (allow-list): websocket: error frame sent / connection closed |
| `api/ws_stream.py:261` | hiçbir şey (adım sessizce atlanır) (log yok) | C | Kalır (allow-list): websocket peer already gone: skipping a frame is harmless |
| `api/ws_stream.py:271` | hiçbir şey (adım sessizce atlanır) (log yok) | C | Kalır (allow-list): websocket peer already gone: skipping a frame is harmless |
| `connectors/github.py:70` | döner: `ConnectorHealth(ok=False, detail=f'token` (log yok) | B | Kalır (allow-list): external connector: failure is the connector's explicit unhealthy result |
| `connectors/runner.py:186` | döner: `result` (log: warning) | B | Kalır (allow-list): external connector: failure is the connector's explicit unhealthy result |
| `core/crypto.py:93` | döner: `ciphertext` (log: error) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `core/distributed_lock.py:82` | öğe atlanır (log: warning) | C | Kalır (allow-list): lock is advisory: Redis down falls back to the DB guard, logged |
| `core/distributed_lock.py:97` | hiçbir şey (adım sessizce atlanır) (log yok) | C | Kalır (allow-list): lock is advisory: Redis down falls back to the DB guard, logged |
| `core/distributed_lock.py:108` | adım atlanır, yalnız log (log: warning) | C | Kalır (allow-list): lock is advisory: Redis down falls back to the DB guard, logged |
| `core/heartbeat.py:25` | kısmi sonuç / hata alanı (log yok) | C | Kalır (allow-list): best-effort liveness stamp |
| `core/preflight.py:513` | döner: `SchemaState('ahead', current, heads)` (log yok) | B | Kalır (allow-list): schema probe result 'ahead' is explicit |
| `core/redis_client.py:81` | döner: `None` (log yok) | C | Kalır (allow-list): Redis/cache layer is optional; the authoritative store is read next |
| `core/redis_client.py:102` | adım atlanır, yalnız log (log: debug) | C | Kalır (allow-list): Redis/cache layer is optional; the authoritative store is read next |
| `mcp/server.py:324` | döner: `None if is_notification else _error(msg_` (log: exception) | B | Kalır (allow-list): MCP server returns a JSON-RPC error |
| `middleware/audit.py:65` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | audit P1: a failed audit write / user extraction is logged at DEBUG only: a gap in the audit trail nobody sees |
| `middleware/audit.py:93` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | audit P1: a failed audit write / user extraction is logged at DEBUG only: a gap in the audit trail nobody sees |
| `middleware/audit.py:119` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | audit P1: a failed audit write / user extraction is logged at DEBUG only: a gap in the audit trail nobody sees |
| `middleware/rate_limit.py:118` | hiçbir şey (adım sessizce atlanır) (log yok) | C | Kalır (allow-list): client key parse fallback |
| `middleware/rate_limit.py:206` | döner: `None` (log yok) | B | Kalır (allow-list): Redis limiter outage: marks it unavailable and the in-process limiter answers |
| `models/agent_conflict.py:24` | hiçbir şey (adım sessizce atlanır) (log yok) | C | Kalır (allow-list): import-time dialect fallback of a column type |
| `models/company_context.py:42` | hiçbir şey (adım sessizce atlanır) (log yok) | C | Kalır (allow-list): import-time dialect fallback of a column type |
| `models/rag_chunk.py:12` | varsayılan: `None` (log yok) | C | Kalır (allow-list): import-time dialect fallback of a column type |
| `parsers/invoice/__init__.py:224` | döner: `(False, '')` (log yok) | A (ertelendi) | ingestion P1: settings read / PDF text probe: any error -> '(False, "")' (not an invoice) |
| `parsers/invoice/__init__.py:252` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | ingestion P1: settings read / PDF text probe: any error -> '(False, "")' (not an invoice) |
| `parsers/invoice/__init__.py:378` | döner: `error_stmt` (log: exception) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `platform/authority_matrix.py:265` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | compliance P2: authority rules fall back to defaults silently |
| `platform/embedding_gateway.py:98` | döner: `None` (log: warning) | B | Kalır (allow-list): embedding provider: None means keyword search, logged |
| `platform/llm_egress/audit.py:131` | adım atlanır, yalnız log (log: debug) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `platform/llm_egress/dictionary.py:78` | varsayılan: `False` (log: warning) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `platform/llm_egress/policy.py:128` | döner: `ModeDecision(fallback, 'platform', platf` (log: warning) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `platform/llm_egress/refusals.py:52` | adım atlanır, yalnız log (log: debug) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `platform/llm_egress/session.py:193` | döner: `parsed.model_copy(update=restored)` (log yok) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `platform/llm_egress/session.py:248` | varsayılan: `None` (log: warning) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `platform/llm_egress/tracing.py:34` | hiçbir şey (adım sessizce atlanır) (log yok) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `platform/model_gateway.py:174` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | limits P1: org monthly LLM spend lookup falls back to the in-process ledger at DEBUG (a quota path) |
| `platform/model_gateway.py:207` | döner: `config_for_tier(Tier.STRONG)` (log yok) | C | Kalır (allow-list): tracing span attribute: best effort |
| `platform/model_gateway.py:398` | hiçbir şey (adım sessizce atlanır) (log yok) | C | Kalır (allow-list): tracing span attribute: best effort |
| `platform/model_gateway.py:454` | hiçbir şey (adım sessizce atlanır) (log yok) | C | Kalır (allow-list): tracing span attribute: best effort |
| `platform/model_gateway.py:574` | hiçbir şey (adım sessizce atlanır) (log yok) | C | Kalır (allow-list): tracing span attribute: best effort |
| `post_completion.py:242` | döner: `False` (log: exception) | A (ertelendi) | post-completion P2: post-run side effects (company view, triggers, memory/trend) swallowed |
| `post_completion.py:306` | döner: `False` (log: warning) | A (ertelendi) | post-completion P2: post-run side effects (company view, triggers, memory/trend) swallowed |
| `post_completion.py:342` | adım atlanır, yalnız log (log: debug) | C | Kalır (allow-list): Redis/cache layer is optional; the authoritative store is read next |
| `post_completion.py:372` | adım atlanır, yalnız log (log: warning) | A (ertelendi) | post-completion P2: post-run side effects (company view, triggers, memory/trend) swallowed |
| `post_completion.py:446` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | post-completion P2: post-run side effects (company view, triggers, memory/trend) swallowed |
| `scheduler.py:76` | varsayılan: `True` (log yok) | A (ertelendi) | uncategorised P3: silent (no log or DEBUG) and a default is returned / the step is skipped |
| `scheduler.py:96` | adım atlanır, yalnız log (log: error) | B | Kalır (allow-list): scheduled job: failure logged at ERROR; the scheduler ledger / operator alert tracks repeats |
| `scheduler.py:214` | kısmi sonuç / hata alanı (log: warning) | B | Kalır (allow-list): scheduled job: failure logged at ERROR; the scheduler ledger / operator alert tracks repeats |
| `scheduler.py:293` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | uncategorised P3: silent (no log or DEBUG) and a default is returned / the step is skipped |
| `scheduler.py:327` | adım atlanır, yalnız log (log: error) | B | Kalır (allow-list): scheduled job: failure logged at ERROR; the scheduler ledger / operator alert tracks repeats |
| `scheduler.py:503` | adım atlanır, yalnız log (log: warning) | B | Kalır (allow-list): scheduled job: failure logged at ERROR; the scheduler ledger / operator alert tracks repeats |
| `scheduler.py:530` | adım atlanır, yalnız log (log: warning) | B | Kalır (allow-list): scheduled job: failure logged at ERROR; the scheduler ledger / operator alert tracks repeats |
| `scheduler.py:775` | adım atlanır, yalnız log (log: error) | B | Kalır (allow-list): scheduled job: failure logged at ERROR; the scheduler ledger / operator alert tracks repeats |
| `scheduler.py:844` | adım atlanır, yalnız log (log: error) | B | Kalır (allow-list): scheduled job: failure logged at ERROR; the scheduler ledger / operator alert tracks repeats |
| `scheduler.py:959` | adım atlanır, yalnız log (log: exception) | B | Kalır (allow-list): scheduled job: failure logged at ERROR; the scheduler ledger / operator alert tracks repeats |
| `scheduler.py:969` | adım atlanır, yalnız log (log: exception) | B | Kalır (allow-list): scheduled job: failure logged at ERROR; the scheduler ledger / operator alert tracks repeats |
| `scheduler.py:1018` | adım atlanır, yalnız log (log: error) | B | Kalır (allow-list): scheduled job: failure logged at ERROR; the scheduler ledger / operator alert tracks repeats |
| `scheduler.py:1032` | adım atlanır, yalnız log (log: error) | B | Kalır (allow-list): scheduled job: failure logged at ERROR; the scheduler ledger / operator alert tracks repeats |
| `scheduler.py:1047` | adım atlanır, yalnız log (log: error) | B | Kalır (allow-list): scheduled job: failure logged at ERROR; the scheduler ledger / operator alert tracks repeats |
| `scheduler.py:1071` | adım atlanır, yalnız log (log: error) | B | Kalır (allow-list): scheduled job: failure logged at ERROR; the scheduler ledger / operator alert tracks repeats |
| `scheduler.py:1085` | adım atlanır, yalnız log (log: error) | B | Kalır (allow-list): scheduled job: failure logged at ERROR; the scheduler ledger / operator alert tracks repeats |
| `services/accounting/thp_classifier.py:404` | döner: `None` (log: debug) | A (ertelendi) | ingestion P2: LLM classification None -> rule fallback at DEBUG |
| `services/agent_bus.py:180` | döner: `None` (log: warning) | B | Kalır (allow-list): message bus: Redis/in-memory delivery, logged |
| `services/agent_bus.py:322` | öğe atlanır (log yok) | A (ertelendi) | uncategorised P3: silent (no log or DEBUG) and a default is returned / the step is skipped |
| `services/agent_bus.py:367` | öğe atlanır (log yok) | A (ertelendi) | uncategorised P3: silent (no log or DEBUG) and a default is returned / the step is skipped |
| `services/agent_context_bridge.py:33` | döner: `base_state` (log: warning) | A (ertelendi) | context-plumbing P2: context/evidence plumbing returns the base state / {} / None on any error |
| `services/agent_context_bridge.py:60` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | context-plumbing P2: context/evidence plumbing returns the base state / {} / None on any error |
| `services/agent_memory.py:226` | adım atlanır, yalnız log (log: warning) | B | Kalır (allow-list): memory backend falls back to in-process store, logged |
| `services/agent_memory.py:276` | döner: `[]` (log: warning) | B | Kalır (allow-list): memory backend falls back to in-process store, logged |
| `services/agent_memory.py:323` | adım atlanır, yalnız log (log: warning) | B | Kalır (allow-list): memory backend falls back to in-process store, logged |
| `services/agent_memory.py:587` | varsayılan: `AgentMemoryStore(backend='memory')` (log: warning) | B | Kalır (allow-list): memory backend falls back to in-process store, logged |
| `services/agent_negotiation.py:134` | döner: `NegotiationResult(query_type=query_type,` (log: warning) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `services/alert_dispatcher.py:159` | döner: `DispatchedAlert(alert_id=f'alert-slack-{` (log: warning) | B | Kalır (allow-list): Slack/webhook delivery returns DispatchedAlert(delivered=False) |
| `services/alert_dispatcher.py:213` | döner: `DispatchedAlert(alert_id=f'alert-wh-{int` (log: warning) | B | Kalır (allow-list): Slack/webhook delivery returns DispatchedAlert(delivered=False) |
| `services/auth.py:44` | döner: `False` (log yok) | A (ertelendi) | limits-auth P2: verify_password: any error -> False ('wrong password') |
| `services/benchmark.py:341` | döner: `[]` (log: warning) | B | Kalır (allow-list): TCMB / Redis benchmark source, logged |
| `services/benchmark.py:502` | adım atlanır, yalnız log (log: warning) | C | Kalır (allow-list): Redis/cache layer is optional; the authoritative store is read next |
| `services/benchmark.py:512` | adım atlanır, yalnız log (log: warning) | C | Kalır (allow-list): Redis/cache layer is optional; the authoritative store is read next |
| `services/benchmark.py:653` | varsayılan: `None` (log: warning) | C | Kalır (allow-list): Redis/cache layer is optional; the authoritative store is read next |
| `services/cache_service.py:143` | kısmi sonuç / hata alanı (log: debug) | C | Kalır (allow-list): optional cache: a miss / a failed write is the correct fallback, harmless |
| `services/cache_service.py:162` | kısmi sonuç / hata alanı (log: debug) | C | Kalır (allow-list): optional cache: a miss / a failed write is the correct fallback, harmless |
| `services/cache_service.py:173` | kısmi sonuç / hata alanı (log: debug) | C | Kalır (allow-list): optional cache: a miss / a failed write is the correct fallback, harmless |
| `services/cache_service.py:199` | kısmi sonuç / hata alanı (log: debug) | C | Kalır (allow-list): optional cache: a miss / a failed write is the correct fallback, harmless |
| `services/cache_service.py:233` | adım atlanır, yalnız log (log: debug) | C | Kalır (allow-list): optional cache: a miss / a failed write is the correct fallback, harmless |
| `services/chat_grounding.py:111` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | context-plumbing P2: context/evidence plumbing returns the base state / {} / None on any error |
| `services/company_context.py:70` | varsayılan: `time.monotonic() + _REDIS_RETRY_COOLDOWN` (log: warning) | C | Kalır (allow-list): Redis/cache layer is optional; the authoritative store is read next |
| `services/company_context.py:224` | adım atlanır, yalnız log (log: warning) | C | Kalır (allow-list): Redis cache of the context; the database row stays authoritative |
| `services/company_context.py:254` | adım atlanır, yalnız log (log: warning) | C | Kalır (allow-list): Redis cache of the context; the database row stays authoritative |
| `services/company_context.py:251` | hiçbir şey (adım sessizce atlanır) (log yok) | C | Kalır (allow-list): Redis cache of the context; the database row stays authoritative |
| `services/company_context.py:362` | adım atlanır, yalnız log (log: warning) | C | Kalır (allow-list): Redis cache of the context; the database row stays authoritative |
| `services/company_context.py:387` | kısmi sonuç / hata alanı (log: warning) | C | Kalır (allow-list): Redis cache of the context; the database row stays authoritative |
| `services/company_context.py:400` | hiçbir şey (adım sessizce atlanır) (log yok) | C | Kalır (allow-list): Redis cache of the context; the database row stays authoritative |
| `services/company_context.py:417` | adım atlanır, yalnız log (log: warning) | C | Kalır (allow-list): Redis cache of the context; the database row stays authoritative |
| `services/company_context.py:443` | adım atlanır, yalnız log (log: warning) | C | Kalır (allow-list): Redis/cache layer is optional; the authoritative store is read next |
| `services/company_context.py:465` | döner: `{'redis_available': False, 'error': str(` (log: warning) | C | Kalır (allow-list): Redis/cache layer is optional; the authoritative store is read next |
| `services/connectors/billing_stripe.py:135` | varsayılan: `f'Stripe kredi notları alınamadı: {type(` (log: warning) | B | Kalır (allow-list): external pull: logged, caller gets an empty pull that the sync run reports as failed/empty |
| `services/connectors/crm_export.py:97` | döner: `raw` (log: warning) | B | Kalır (allow-list): external pull: logged, caller gets an empty pull that the sync run reports as failed/empty |
| `services/connectors/crm_export.py:110` | döner: `(b'', '')` (log: warning) | B | Kalır (allow-list): external pull: logged, caller gets an empty pull that the sync run reports as failed/empty |
| `services/connectors/crm_export.py:118` | döner: `(b'', '')` (log: warning) | B | Kalır (allow-list): external pull: logged, caller gets an empty pull that the sync run reports as failed/empty |
| `services/connectors/github_activity.py:63` | döner: `{}` (log: warning) | B | Kalır (allow-list): external pull: logged, caller gets an empty pull that the sync run reports as failed/empty |
| `services/connectors/hr_export.py:69` | döner: `raw` (log: warning) | B | Kalır (allow-list): external pull: logged, caller gets an empty pull that the sync run reports as failed/empty |
| `services/connectors/hr_export.py:81` | döner: `(b'', '')` (log: warning) | B | Kalır (allow-list): external pull: logged, caller gets an empty pull that the sync run reports as failed/empty |
| `services/connectors/hr_export.py:91` | döner: `(b'', '')` (log: warning) | B | Kalır (allow-list): external pull: logged, caller gets an empty pull that the sync run reports as failed/empty |
| `services/context_persist.py:70` | varsayılan: `str(val)` (log yok) | A (ertelendi) | context-plumbing P2: context/evidence plumbing returns the base state / {} / None on any error |
| `services/context_persist.py:89` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | context-plumbing P2: context/evidence plumbing returns the base state / {} / None on any error |
| `services/context_persist.py:108` | adım atlanır, yalnız log (log: warning) | A (ertelendi) | context-plumbing P2: context/evidence plumbing returns the base state / {} / None on any error |
| `services/context_persist.py:199` | döner: `gate.to_dict()` (log: warning) | A (ertelendi) | context-plumbing P2: context/evidence plumbing returns the base state / {} / None on any error |
| `services/context_persist.py:214` | adım atlanır, yalnız log (log: warning) | A (ertelendi) | context-plumbing P2: context/evidence plumbing returns the base state / {} / None on any error |
| `services/context_persist.py:231` | adım atlanır, yalnız log (log: warning) | A (ertelendi) | context-plumbing P2: context/evidence plumbing returns the base state / {} / None on any error |
| `services/conversation_memory.py:83` | döner: `None` (log yok) | C | Kalır (allow-list): Redis/cache layer is optional; the authoritative store is read next |
| `services/conversation_memory.py:177` | varsayılan: `_fallback_store.get(key, [])` (log: warning) | B | Kalır (allow-list): Redis conversation memory with in-process fallback, logged |
| `services/conversation_memory.py:209` | varsayılan: `list(_fallback_store.get(key, []))` (log yok) | A (ertelendi) | uncategorised P3: silent (no log or DEBUG) and a default is returned / the step is skipped |
| `services/conversation_memory.py:238` | varsayılan: `existing` (log: warning) | B | Kalır (allow-list): Redis conversation memory with in-process fallback, logged |
| `services/conversation_memory.py:251` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | uncategorised P3: silent (no log or DEBUG) and a default is returned / the step is skipped |
| `services/conversation_memory.py:272` | döner: `[]` (log yok) | A (ertelendi) | uncategorised P3: silent (no log or DEBUG) and a default is returned / the step is skipped |
| `services/conversation_memory.py:347` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | uncategorised P3: silent (no log or DEBUG) and a default is returned / the step is skipped |
| `services/conversation_memory.py:363` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | uncategorised P3: silent (no log or DEBUG) and a default is returned / the step is skipped |
| `services/conversation_memory.py:407` | döner: `[]` (log yok) | A (ertelendi) | uncategorised P3: silent (no log or DEBUG) and a default is returned / the step is skipped |
| `services/cross_context_enricher.py:63` | döner: `base_state` (log: debug) | A (ertelendi) | context-plumbing P2: context/evidence plumbing returns the base state / {} / None on any error |
| `services/data_plane/sync_complete.py:43` | adım atlanır, yalnız log (log: warning) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `services/decision_packet.py:312` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | context-plumbing P2: context/evidence plumbing returns the base state / {} / None on any error |
| `services/decision_packet.py:323` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | context-plumbing P2: context/evidence plumbing returns the base state / {} / None on any error |
| `services/decision_packet.py:347` | döner: `''` (log: debug) | A (ertelendi) | context-plumbing P2: context/evidence plumbing returns the base state / {} / None on any error |
| `services/email_parser.py:159` | döner: `ParsedEmail(message_id='unknown', subjec` (log: error) | B | Kalır (allow-list): hostile e-mail input: parse error is an explicit ParsedEmail error |
| `services/email_parser.py:236` | kısmi sonuç / hata alanı (log yok) | A (ertelendi) | api-misc P3: cosmetic / optional parse step |
| `services/email_parser.py:267` | döner: `str(value)` (log yok) | B | Kalır (allow-list): hostile e-mail input: parse error is an explicit ParsedEmail error |
| `services/email_parser.py:281` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | api-misc P3: cosmetic / optional parse step |
| `services/field_encryption.py:80` | döner: `plaintext` (log: error) | A (ertelendi) | privacy-dead-code P2: key load; the module has no caller (dead code) |
| `services/field_encryption.py:107` | döner: `token` (log: error) | A (ertelendi) | privacy-dead-code P2: key load; the module has no caller (dead code) |
| `services/field_encryption.py:165` | adım atlanır, yalnız log (log: warning) | A (ertelendi) | privacy-dead-code P2: key load; the module has no caller (dead code) |
| `services/forecasting_service.py:389` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | numbers P2: future date label fallback |
| `services/gib_efatura.py:371` | varsayılan: `None` (log yok) | A (ertelendi) | numbers P2: tax calendar entry None on any error |
| `services/gib_efatura.py:434` | döner: `None` (log: warning) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `services/github_connector.py:131` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | api-misc P3: cosmetic / optional parse step |
| `services/github_connector.py:236` | döner: `GitHubData(owner=owner, repo=repo, defau` (log: error) | B | Kalır (allow-list): GitHub API: soft-fail logged |
| `services/github_connector.py:277` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | api-misc P3: cosmetic / optional parse step |
| `services/ingest/ekle.py:165` | varsayılan: `'failed'` (log: exception) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `services/ingest/rows.py:430` | döner: `None` (log: error) | B | Kalır (allow-list): logged at WARNING+; result carries an explicit failure or the section is absent |
| `services/job_reaper.py:172` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | uncategorised P3: silent (no log or DEBUG) and a default is returned / the step is skipped |
| `services/llm_router.py:193` | döner: `LLMResponse(content=f'[LLM hatası: {type` (log: error) | B | Kalır (allow-list): LLM provider error is returned as an explicit '[LLM hatası: Type]' response |
| `services/llm_structured.py:476` | döner: `get_settings().llm_model` (log yok) | A (ertelendi) | narrative-fallback P3: router import failure -> default model |
| `services/multi_period_comparison.py:260` | döner: `f"{(date_from[:7] if date_from else '?')` (log yok) | C | Kalır (allow-list): cosmetic label fallback |
| `services/multi_period_comparison.py:304` | döner: `None` (log yok) | A (ertelendi) | numbers P2: CAGR None ('not computable') on any error |
| `services/negotiation/boardroom_memory.py:88` | adım atlanır, yalnız log (log: warning) | B | Kalır (allow-list): negotiation/boardroom memory: logged; result says no consensus |
| `services/negotiation/boardroom_memory.py:103` | adım atlanır, yalnız log (log: error) | B | Kalır (allow-list): negotiation/boardroom memory: logged; result says no consensus |
| `services/negotiation/consensus_engine.py:372` | döner: `self._empty_result(topic, resolution_mod` (log: warning) | B | Kalır (allow-list): negotiation/boardroom memory: logged; result says no consensus |
| `services/negotiation/consensus_engine.py:578` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | uncategorised P3: silent (no log or DEBUG) and a default is returned / the step is skipped |
| `services/nl_simulation_bridge.py:536` | döner: `SimulationQueryResult(original_query=que` (log: error) | A (ertelendi) | context-plumbing P2: context/evidence plumbing returns the base state / {} / None on any error |
| `services/nl_simulation_bridge.py:564` | döner: `{}` (log yok) | A (ertelendi) | context-plumbing P2: context/evidence plumbing returns the base state / {} / None on any error |
| `services/notification_service.py:335` | döner: `None` (log yok) | A (ertelendi) | api-misc P3: cosmetic / optional parse step |
| `services/ocr_service.py:152` | döner: `('', 0.0, False)` (log: debug) | A (ertelendi) | api-misc P3: cosmetic / optional parse step |
| `services/ocr_service.py:393` | döner: `pdf_isolation.refused(file_path, 'pdf_un` (log: exception) | B | Kalır (allow-list): OCR engine strategies: next strategy is tried, refusal is explicit |
| `services/operator_alerts.py:124` | adım atlanır, yalnız log (log: exception) | B | Kalır (allow-list): operator alert write failure logged with traceback |
| `services/ops_watch.py:183` | kısmi sonuç / hata alanı (log: exception) | B | Kalır (allow-list): operator watch logs the failure at ERROR |
| `services/org_identity.py:115` | döner: `None` (log yok) | A (ertelendi) | context-plumbing P2: context/evidence plumbing returns the base state / {} / None on any error |
| `services/outbox_transport.py:89` | döner: `f'failed:{type(exc).__name__}: {exc}'` (log yok) | B | Kalır (allow-list): transport result string 'failed:<Type>' is stored on the outbox row and retried |
| `services/outbox_transport.py:133` | döner: `f'failed:{type(exc).__name__}: {exc}'` (log yok) | B | Kalır (allow-list): transport result string 'failed:<Type>' is stored on the outbox row and retried |
| `services/outbox_transport.py:165` | döner: `f'failed:{type(exc).__name__}: {exc}'` (log yok) | B | Kalır (allow-list): transport result string 'failed:<Type>' is stored on the outbox row and retried |
| `services/page_gap.py:147` | varsayılan: `None` (log yok) | C | Kalır (allow-list): optional page-number hint |
| `services/pdf/pdf_engine.py:329` | döner: `str(val)` (log yok) | A (ertelendi) | api-misc P3: cosmetic / optional parse step |
| `services/pdf/pdf_engine.py:336` | döner: `str(val)` (log yok) | A (ertelendi) | api-misc P3: cosmetic / optional parse step |
| `services/pdf_embedded.py:87` | döner: `''` (log yok) | B | Kalır (allow-list): hostile PDF object: unreadable object is skipped, the scan result says unreadable |
| `services/pdf_embedded.py:97` | döner: `''` (log yok) | B | Kalır (allow-list): hostile PDF object: unreadable object is skipped, the scan result says unreadable |
| `services/pdf_embedded.py:178` | döner: `[]` (log yok) | B | Kalır (allow-list): hostile PDF object: unreadable object is skipped, the scan result says unreadable |
| `services/pdf_embedded.py:196` | döner: `False` (log yok) | B | Kalır (allow-list): hostile PDF object: unreadable object is skipped, the scan result says unreadable |
| `services/pdf_embedded.py:243` | kısmi sonuç / hata alanı (log: warning) | B | Kalır (allow-list): hostile PDF object: unreadable object is skipped, the scan result says unreadable |
| `services/pdf_embedded.py:258` | döner: `('', 'unreadable')` (log yok) | B | Kalır (allow-list): hostile PDF object: unreadable object is skipped, the scan result says unreadable |
| `services/pdf_isolation.py:233` | hiçbir şey (adım sessizce atlanır) (log yok) | C | Kalır (allow-list): best-effort child cleanup |
| `services/pdf_isolation.py:314` | döner: `refused(file_path, 'pdf_unreadable')` (log: warning) | B | Kalır (allow-list): hostile PDF object: unreadable object is skipped, the scan result says unreadable |
| `services/privacy/ai_egress.py:98` | öğe atlanır (log yok) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `services/privacy/ephemeral.py:78` | varsayılan: `exc` (log yok) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `services/privacy/ephemeral.py:194` | varsayılan: `1` (log: warning) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `services/privacy/erasure_flow.py:162` | adım atlanır, yalnız log (log: warning) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `services/privacy/erasure_flow.py:282` | döner: `{**base, 'status': CLEANUP_PENDING, 'cle` (log: exception) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `services/privacy/erasure_flow.py:339` | öğe atlanır (log: exception) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `services/privacy/export_flow.py:93` | döner: `False` (log: info) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `services/privacy/export_flow.py:130` | varsayılan: `fresh` (log: exception) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `services/privacy/export_flow.py:144` | döner: `'missing'` (log yok) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `services/privacy/jobs.py:30` | adım atlanır, yalnız log (log: error) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `services/privacy/jobs.py:53` | adım atlanır, yalnız log (log: error) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `services/privacy/jobs.py:72` | adım atlanır, yalnız log (log: error) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `services/privacy/jobs.py:87` | adım atlanır, yalnız log (log: error) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `services/privacy/retention.py:327` | kısmi sonuç / hata alanı (log: exception) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `services/privacy/retention.py:349` | kısmi sonuç / hata alanı (log: exception) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `services/privacy/tombstone.py:126` | döner: `False` (log: warning) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `services/pull_coverage.py:46` | döner: `patch` (log yok) | A (ertelendi) | context-plumbing P2: context/evidence plumbing returns the base state / {} / None on any error |
| `services/radar_forecast_log.py:138` | adım atlanır, yalnız log (log: exception) | B | Kalır (allow-list): forecast log write: logged with traceback |
| `services/rag/retriever.py:192` | döner: `await self._fallback.retrieve(db=db, org` (log: warning) | B | Kalır (allow-list): retrieval falls back to keyword retriever, logged |
| `services/rag/retriever.py:317` | döner: `EvidenceCitation(job_id=None, chunk_inde` (log yok) | B | Kalır (allow-list): retrieval falls back to keyword retriever, logged |
| `services/reasoning_loop.py:422` | kısmi sonuç / hata alanı (log yok) | B | Kalır (allow-list): visible fallback marker (_fallback) with kind and counter, fixed in an earlier PR |
| `services/reasoning_loop.py:480` | kısmi sonuç / hata alanı (log yok) | B | Kalır (allow-list): visible fallback marker (_fallback) with kind and counter, fixed in an earlier PR |
| `services/reasoning_loop.py:558` | döner: `ActionResult(step_id=step.step_id, descr` (log yok) | B | Kalır (allow-list): visible fallback marker (_fallback) with kind and counter, fixed in an earlier PR |
| `services/reasoning_loop.py:545` | kısmi sonuç / hata alanı (log yok) | B | Kalır (allow-list): visible fallback marker (_fallback) with kind and counter, fixed in an earlier PR |
| `services/reasoning_loop.py:606` | döner: `'Analiz tamamlandı, ancak yapay zekâ yan` (log yok) | B | Kalır (allow-list): visible fallback marker (_fallback) with kind and counter, fixed in an earlier PR |
| `services/reasoning_loop.py:742` | varsayılan: `ReasoningLoop()` (log yok) | B | Kalır (allow-list): visible fallback marker (_fallback) with kind and counter, fixed in an earlier PR |
| `services/retry_harness.py:220` | öğe atlanır (log: warning) | B | Kalır (allow-list): retry loop: logged per attempt, last error re-raised |
| `services/review_continuation.py:163` | adım atlanır, yalnız log (log: info) | A (ertelendi) | context-plumbing P2: context/evidence plumbing returns the base state / {} / None on any error |
| `services/scan_skips.py:30` | kısmi sonuç / hata alanı (log: warning) | A (ertelendi) | context-plumbing P2: context/evidence plumbing returns the base state / {} / None on any error |
| `services/schedule_runner.py:73` | döner: `'failed'` (log: exception) | B | Kalır (allow-list): scheduled run ledger marks the run failed |
| `services/schedule_runner.py:170` | öğe atlanır (log: exception) | B | Kalır (allow-list): scheduled run ledger marks the run failed |
| `services/scheduled_sync.py:524` | döner: `SyncResult(schedule_id=schedule.schedule` (log: error) | B | Kalır (allow-list): sync run result carries the error; notification best effort |
| `services/scheduled_sync.py:444` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | uncategorised P3: silent (no log or DEBUG) and a default is returned / the step is skipped |
| `services/scheduled_sync.py:536` | varsayılan: `None` (log yok) | A (ertelendi) | uncategorised P3: silent (no log or DEBUG) and a default is returned / the step is skipped |
| `services/scheduled_sync.py:712` | döner: `SyncResult(schedule_id=schedule.schedule` (log: warning) | B | Kalır (allow-list): sync run result carries the error; notification best effort |
| `services/scheduled_sync.py:892` | döner: `None` (log: error) | B | Kalır (allow-list): sync run result carries the error; notification best effort |
| `services/scheduled_sync.py:857` | adım atlanır, yalnız log (log: warning) | B | Kalır (allow-list): sync run result carries the error; notification best effort |
| `services/scheduled_sync.py:855` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | uncategorised P3: silent (no log or DEBUG) and a default is returned / the step is skipped |
| `services/scheduled_sync.py:925` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | uncategorised P3: silent (no log or DEBUG) and a default is returned / the step is skipped |
| `services/scheduled_sync.py:1087` | adım atlanır, yalnız log (log: warning) | B | Kalır (allow-list): sync run result carries the error; notification best effort |
| `services/scheduled_sync.py:1112` | varsayılan: `{}` (log yok) | A (ertelendi) | uncategorised P3: silent (no log or DEBUG) and a default is returned / the step is skipped |
| `services/semantic/conflicts.py:184` | döner: `raw` (log yok) | A (ertelendi) | semantic P2: semantic snapshot side paths at DEBUG |
| `services/semantic/rebuild.py:56` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | semantic P2: semantic snapshot side paths at DEBUG |
| `services/semantic/rebuild.py:136` | döner: `None` (log: debug) | A (ertelendi) | semantic P2: semantic snapshot side paths at DEBUG |
| `services/semantic/rebuild.py:270` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | semantic P2: semantic snapshot side paths at DEBUG |
| `services/semantic/rebuild.py:286` | kısmi sonuç / hata alanı (log: debug) | A (ertelendi) | semantic P2: semantic snapshot side paths at DEBUG |
| `services/semantic/store.py:44` | döner: `None` (log yok) | C | Kalır (allow-list): Redis/cache layer is optional; the authoritative store is read next |
| `services/semantic/store.py:87` | adım atlanır, yalnız log (log: debug) | C | Kalır (allow-list): Redis snapshot cache; the database snapshot stays authoritative |
| `services/semantic/store.py:108` | hiçbir şey (adım sessizce atlanır) (log yok) | C | Kalır (allow-list): Redis snapshot cache; the database snapshot stays authoritative |
| `services/semantic/store.py:225` | adım atlanır, yalnız log (log: debug) | C | Kalır (allow-list): Redis snapshot cache; the database snapshot stays authoritative |
| `services/sentry_monitoring.py:98` | döner: `False` (log: warning) | C | Kalır (allow-list): error reporter must never raise into the request |
| `services/sentry_monitoring.py:138` | döner: `None` (log yok) | C | Kalır (allow-list): error reporter must never raise into the request |
| `services/sentry_monitoring.py:158` | döner: `None` (log yok) | C | Kalır (allow-list): error reporter must never raise into the request |
| `services/sentry_monitoring.py:188` | hiçbir şey (adım sessizce atlanır) (log yok) | C | Kalır (allow-list): error reporter must never raise into the request |
| `services/sentry_monitoring.py:204` | hiçbir şey (adım sessizce atlanır) (log yok) | C | Kalır (allow-list): error reporter must never raise into the request |
| `services/smmm_defensibility_pdf.py:15` | varsayılan: `False` (log yok) | C | Kalır (allow-list): optional PDF library import |
| `services/sso.py:129` | hiçbir şey (adım sessizce atlanır) (log yok) | C | Kalır (allow-list): state cache cleanup |
| `services/sso.py:143` | hiçbir şey (adım sessizce atlanır) (log yok) | C | Kalır (allow-list): state cache cleanup |
| `services/stripe_billing.py:220` | döner: `{'url': None, 'session_id': None, 'error` (log: error) | B | Kalır (allow-list): Stripe call: returns an explicit error dict / None, logged at ERROR |
| `services/stripe_billing.py:242` | döner: `{'url': None, 'error': str(e)}` (log: error) | B | Kalır (allow-list): Stripe call: returns an explicit error dict / None, logged at ERROR |
| `services/stripe_billing.py:253` | döner: `None` (log: error) | B | Kalır (allow-list): Stripe call: returns an explicit error dict / None, logged at ERROR |
| `services/stripe_billing.py:276` | döner: `{'cancelled': False, 'error': str(e)}` (log: error) | B | Kalır (allow-list): Stripe call: returns an explicit error dict / None, logged at ERROR |
| `services/stripe_billing.py:296` | döner: `None` (log: error) | B | Kalır (allow-list): Stripe call: returns an explicit error dict / None, logged at ERROR |
| `services/stripe_billing.py:334` | döner: `{'processed': False, 'error': str(e)}` (log: error) | B | Kalır (allow-list): Stripe call: returns an explicit error dict / None, logged at ERROR |
| `services/stripe_billing.py:455` | kısmi sonuç / hata alanı (log: error) | B | Kalır (allow-list): Stripe call: returns an explicit error dict / None, logged at ERROR |
| `services/stripe_billing.py:459` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | limits P1: billing plan mapping / subscription write swallowed silently: an unknown price id reads as the default plan |
| `services/stripe_billing.py:473` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | limits P1: billing plan mapping / subscription write swallowed silently: an unknown price id reads as the default plan |
| `services/stripe_billing.py:489` | varsayılan: `StripeService(settings=_NullSettings())` (log yok) | A (ertelendi) | limits P1: billing plan mapping / subscription write swallowed silently: an unknown price id reads as the default plan |
| `services/tcmb_macro.py:130` | hiçbir şey (adım sessizce atlanır) (log yok) | C | Kalır (allow-list): Redis/cache layer is optional; the authoritative store is read next |
| `services/tcmb_macro.py:145` | hiçbir şey (adım sessizce atlanır) (log yok) | C | Kalır (allow-list): Redis/cache layer is optional; the authoritative store is read next |
| `services/tcmb_macro.py:184` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | uncategorised P3: silent (no log or DEBUG) and a default is returned / the step is skipped |
| `services/tcmb_macro.py:309` | döner: `[]` (log: warning) | B | Kalır (allow-list): TCMB HTTP/Redis: external, logged; callers show the figure as unavailable |
| `services/telemetry.py:382` | döner: `False` (log yok) | C | Kalır (allow-list): optional tracing setup |
| `services/temporal_intelligence.py:298` | kısmi sonuç / hata alanı (log: warning) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `services/temporal_intelligence.py:305` | adım atlanır, yalnız log (log: debug) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `services/temporal_intelligence.py:322` | adım atlanır, yalnız log (log: debug) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `services/temporal_intelligence.py:369` | döner: `[]` (log yok) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `services/temporal_intelligence.py:405` | döner: `[]` (log: debug) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `services/trend_detector.py:107` | döner: `result` (log: debug) | A (ertelendi) | uncategorised P3: silent (no log or DEBUG) and a default is returned / the step is skipped |
| `services/trend_detector.py:270` | döner: `{}` (log: debug) | A (ertelendi) | uncategorised P3: silent (no log or DEBUG) and a default is returned / the step is skipped |
| `services/triggers/engine.py:193` | döner: `TriggerRunOutcome(trigger_id, row.name, ` (log: exception) | B | Kalır (allow-list): trigger engine records the failed outcome |
| `services/triggers/sources.py:199` | kısmi sonuç / hata alanı (log: warning) | B | Kalır (allow-list): trigger engine records the failed outcome |
| `services/usage_meter.py:121` | adım atlanır, yalnız log (log: debug) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `services/usage_meter.py:150` | adım atlanır, yalnız log (log: debug) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `services/usage_meter.py:187` | döner: `0` (log: debug) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `services/usage_meter.py:324` | döner: `0` (log: debug) | A/B? (kapsam dışı) | Dokunulmadı (başka ajan); bkz. "Dokunulmayan dosyalar" |
| `services/ws_alert_manager.py:86` | hiçbir şey (adım sessizce atlanır) (log yok) | C | Kalır (allow-list): socket cleanup / broadcast to a dead peer |
| `services/ws_alert_manager.py:164` | kısmi sonuç / hata alanı (log yok) | C | Kalır (allow-list): socket cleanup / broadcast to a dead peer |
| `streaming/sse.py:143` | kısmi sonuç / hata alanı (log yok) | C | Kalır (allow-list): stream of a disconnected client / reconnect back-off |
| `streaming/sse.py:221` | varsayılan: `min(delay * 2, 30.0)` (log: warning) | C | Kalır (allow-list): stream of a disconnected client / reconnect back-off |
| `streaming/sse.py:232` | hiçbir şey (adım sessizce atlanır) (log yok) | C | Kalır (allow-list): stream of a disconnected client / reconnect back-off |
| `worker.py:578` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | worker-sidesteps P3: a post-run step of the analysis job is swallowed silently |
| `worker.py:592` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | worker-sidesteps P3: a post-run step of the analysis job is swallowed silently |
| `worker.py:676` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | worker-sidesteps P3: a post-run step of the analysis job is swallowed silently |
| `worker.py:708` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | worker-sidesteps P3: a post-run step of the analysis job is swallowed silently |
| `worker.py:723` | adım atlanır, yalnız log (log: exception) | B | Kalır (allow-list): worker job: failure logged, job marked failed |
| `worker.py:751` | varsayılan: `None` (log yok) | A (ertelendi) | worker-sidesteps P3: a post-run step of the analysis job is swallowed silently |
| `worker.py:778` | hiçbir şey (adım sessizce atlanır) (log yok) | A (ertelendi) | worker-sidesteps P3: a post-run step of the analysis job is swallowed silently |
| `worker.py:953` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | worker-sidesteps P3: a post-run step of the analysis job is swallowed silently |
| `worker.py:977` | adım atlanır, yalnız log (log: warning) | B | Kalır (allow-list): worker job: failure logged, job marked failed |
| `worker.py:1051` | adım atlanır, yalnız log (log: debug) | A (ertelendi) | worker-sidesteps P3: a post-run step of the analysis job is swallowed silently |
