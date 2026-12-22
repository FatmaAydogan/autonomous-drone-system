# Step 9.157 — Mission Runtime Supervision Development Completion Report

17.12.2026 — Step 9.156 tasarımının onaylanmış, yalnız gözlem kapsamındaki
işbirlikçi izleme uygulaması. **Yazılım uygulaması ve birim doğrulamaları
tamamlandı; Step 9 tamamlanmadı, Step 10 başlatılmadı.**

## Kapsam ve başlangıç durumu

Mevcut FlightSupervisor, MissionCoordinator, DroneController, TelemetryOwnership,
telemetri modeli, ilgili testler ve önceki dokümantasyon incelendi. Çalışma ağacı
önceden değiştirilmişti; mevcut işler korundu. Başlangıç yeniden koşusu:
**463 PASS, 1 FAIL, 0 SKIP**. Bilinen hata Mission Execution kabul testiydi.

ADR-012'nin 16.12.2026 tarihinde kabul edilen politika sınırları esas alındı:
supervisor yalnız gözlem/raporlama yapar; mevcut failsafe ve LAND/RTL/SMART_RTL
korunur; bilinmeyen durumda otomatik DISARM yok; iptal fiziksel iniş kanıtı
değildir. Bu tur yeni fiziksel kurtarma veya uçuş kontrol politikası eklenmedi.

| Sonuç sınıfı | Durum |
|---|---|
| Tamamlandı ve yazılım düzeyinde doğrulandı | İşbirlikçi tick, yapılandırma, zamanlama/rapor geçerliliği, hata saklama ve onay sözleşmesi; 91 yeni test. |
| Uygulandı fakat operasyonel olarak doğrulanmadı | Çağıran uygulama düzenli tick verdiğinde periyodik gözlem; gerçek transport yükü, yayın sıklığı ve gecikme kanıtı yok. |
| Engellendi | RUNNING kabulü, uzun kontrol fazlarında sürekli gözetim, kaynak üretim yaşı ve aktif uçuş sonlandırma sözleşmeleri. |
| Başlanmadı | SITL uçuşu/failsafe tetikleme, gerçek donanım, Step 10, yeni commit/push/merge. |

## Değiştirilen dosyalar

Bu tablo yalnız Step 9.157 değişiklikleridir. Git diff'in tamamı önceki
değişiklikleri de içerir; bu turda üretilmiş kabul edilmemelidir.

| Dosya | İşlem |
|---|---|
| `autonomy/mission_coordinator.py` | MonitoringConfig/Status/Incident/Acknowledgment, yerel izleme oturumu, start/tick/stop, geçerlilik denetimleri, tanı onayı ve shutdown entegrasyonu. Tek seferlik gözlem, etkin zamanlamayı atlayamaz. |
| `autonomy/flight_supervisor.py` | `max_age` ve `closed` için salt okunur erişim. Gözlem, mod ve komut politikası değiştirilmedi. |
| `tests/test_mission_runtime_supervision.py` — yeni | 90 deterministik zamanlama, deadline, rapor yaşı, tanı onayı, erişim, kesilme, kapanış ve kurtarma raporu testi. |
| `tests/test_mission_lifecycle_supervision.py` | Mevcut kurtarma sırasında iptal ile periyodik izlemenin etkileşimi için 1 ek test; modül toplamı 28. |
| `README.md` | Güncel sonuç, rapor bağlantısı ve çağıran döngünün sorumluluğu. |
| `docs/step9-supervision-design.md` | Uygulanan periyodik gözlem ve onay sözleşmesi. |
| `docs/step9-sitl-validation-plan.md` | Periyodik çağrı ve tanı onayı için çalıştırılmamış doğrulama senaryoları. |
| `docs/step9-space-update-draft.md` | Step 9.157 için tek ek Space önerisi; uygulanmadı. |
| `docs/step9-runtime-supervision-report.md` | Bu rapor. |
| `docs/step9-evidence/runtime-supervision/` | Yeni kontrol çıktıları, JUnit ve kaynak manifesti. |

DroneController, TelemetryOwnership, MissionManager ve
`tests/test_mission_coordinator.py` önceki kanıttaki SHA-256 değerleriyle aynı.
Önceki kanıt dizinleri korunmuştur.

## Teknik kararlar ve yaşam döngüsü

Yeni background thread, timer servisi, callback kuyruğu veya ikinci MissionState
makinesi eklenmedi. İzleme oturumu MissionCoordinator içinde tutulur;
MonitoringIssue değerleri yalnız tanı nedenleridir. Kaynak okuma ve erişim
koruması mevcut Driver/TelemetryOwnership sorumluluğunda kalır.

| API | Sözleşme |
|---|---|
| `start_monitoring(config)` | Açık supervisor ve geçerli yapılandırma ister. I/O yapmadan ilk gözlemi hemen vadesi gelmiş işaretler. Tekrar etkinleştirmeyi veya devam eden pencere varken yeniden başlamayı reddeder. |
| `monitoring_tick()` | Çağıran yürütme bağlamında, vadesi gelmiş en fazla bir gözlem yapar. Erken çağrı I/O yapmaz; kaçırılan gözlemler topluca çalıştırılmaz. |
| `monitoring_status` | Yeni okuma yapmadan mevcut raporun kullanılabilirliğini, gecikmeyi ve bekleyen müdahale kayıtlarını hesaplar. |
| `stop_monitoring()` | Yeni gözlemleri engeller, rapor kullanılabilirliğini geçersiz kılar; supervisor/transport'u kapatmaz. Tekrar başlatma eski müdahale kaydını silmez. |
| `acknowledge_monitoring(incident_id, note)` | Yalnız izleme tanılarının açık onayıdır; görev devamı veya uçuş yetkisi değildir. |
| `shutdown()` | Yerel izlemenin neslini geçersiz kılar ve supervisor'ı kapatır; mevcut operatör müdahalesi sınırlarını korur, transport'u kapatmaz. |

`start_monitoring()` MissionManager.start() çağırmaz. Mevcut `start_mission()`
akışına otomatik izleme/mission loop eklenmedi; yürütme koruması kaldırılmadı.
Uygulama döngüsü tick çağrılarının sahibidir. Arayüzlerin etkinleştirilmesi
fiziksel uçuş başlatmaz.

## Zamanlama ve geçerlilik

MonitoringConfig değişmezdir ve dört zorunlu değer içerir:

- `observation_interval` (I): başlangıçlar arasındaki hedef süre.
- `observation_timeout` (T): tek gözlem çağrısına verilen süre.
- `max_schedule_lateness` (J): kabul edilen başlangıç gecikmesi.
- `max_report_age` (A): tamamlanan rapor için üst yaş sınırı.

I/T/A pozitif ve sonlu; J negatif olmayan ve sonlu olmalıdır. Bool, None, metin,
NaN ve sonsuz değerler reddedilir. `T < I` ve `I + J + T ≤ A` gerekir.
Başlangıçta aynı bütçenin supervisor'ın `max_age` (M) değerine de sığması
doğrulanır. Saat çözünürlüğünde temsil edilemeyen aralık reddedilir.

Zamanlama `time.monotonic()` ile ilk oturum zamanına bağlı ilerler; her gözlem
süresi sonraki vadeye eklenerek kayma oluşturulmaz. Gecikmiş çağrı tek gözlem
yapar, kendi sonucu olumlu olsa da o geç çağrı kullanılabilir sayılmaz.
Sonraki vade geçmiş slotları atlar. T veya J sınırının tam eşitliği kabul edilir;
raporun geçerlilik sonuna eşit zamanda rapor artık kullanılamaz.

Olumlu raporun kullanılabilirlik sonu:

`min(gözlem bitişi + A, HEARTBEAT alımı + M, position alımı + M)`

Rapor zamanları sonlu ve aynı monotonic saat alanında olmalı; rapor gözlem
çağrısının zaman penceresine ait olmalı. Bozuk/eksik veya farklı saat alanına
ait rapor geçersizdir. Sağlıklı payload deadline aşımını gizlemez.

`receipt_current=True` yalnız yerel alım bilgisinin şu anda kullanılabilir
olduğunu anlatır. `operator_intervention_required` ayrıca değerlendirilmelidir.
Hiçbiri fiziksel güvenlik, başarılı iniş veya uçuş devam izni değildir.
İlk raporu bekleme ve normal devam eden gözlem sırasında receipt_current False
olabilir; bunlar tek başına geçici operatör alarmı oluşturmaz. Gerçek hata veya
kaçırılan deadline müdahale kaydını latch eder.

## Hata saklama ve açık tanı onayı

Eksik/stale telemetri, bağlantı kaybı, başarısız gözlem, BUSY, gecikme, süre aşımı,
geçersiz sonuç ve kesilme önceki olumlu kullanılabilirliği geçersiz kılar.
Sonraki olumlu gözlem müdahale gereksinimini otomatik temizlemez.

İlk bekleyen olay, son olay ve her farklı MonitoringIssue/SafetyEvent koşulunun
ilk raporu saklanır. Aynı koşulun tekrarları birleştirilir; sınırsız örnek
geçmişi tutulmaz. Koşul sayısı enum kümeleriyle sınırlıdır. Yeni arıza oluşumu
olay kimliğini ilerletir; eski kimlikle onay yeni hatayı temizleyemez. Yapılandırılmış
loglar yeni olay kimliğini, nedeni ve güvenlik olaylarını içerir. Kalıcı log
saklama/rotasyonu uygulamaya aittir.

Onay ancak aşağıdaki koşullarda kabul edilir:

1. Pozitif ve en son bekleyen olay kimliği ile boş olmayan açıklama verilir.
2. Yerel izleme etkindir; güncel, zamanında ve çekişmesiz olumlu gözlem vardır.
3. Devam eden gözlem/kontrol işlemi yoktur.
4. Shutdown, görev iptali veya devam eden/başarısız kurtarma durumu yoktur.

Onay anı, notu ve onaylanan koşulların raporları son onay kaydında tutulur.
Bu API operatör kimliği doğrulama sistemi değildir; yetkili çağıran arayüzün
sorumluluğudur. Bir tanının alındığını/onaylandığını kaydeder; risk kabulü,
araç güvenliği, otomatik görev devamı veya yeni kontrol otoritesi sağlamaz.

Başarısız recovery tanısı ayrıca izleme müdahale kaydına alınır. Sonraki mevcut
recovery başarılı raporlansa bile eski hata açık onaya kadar kalır. Recovery
hâlâ başarısızken monitoring acknowledgment reddedilir. İptal/shutdown
bayrakları bu onayla temizlenmez.

## Erişim, iptal ve kapanış

Coordinator işlem kilidi gözlemle mevcut kontrol operasyonlarını seri hale
getirir. Gerçek MAVLink okuma sahipliği Driver'da edinilir; ikinci sahiplik
katmanı uydurulmadı. Aynı anda veya iç içe tick ikinci okuma başlatmaz ve
çekişmeye uğramış gözlem olumlu kabul edilmez. Etkin zamanlamada tek seferlik
`observe_safety()` zamanlama/validity kurallarını atlayamaz.

Yaşam döngüsü kilidi bloke eden okuma boyunca tutulmaz. İptal/shutdown talebi
alınabilir. Stop/shutdown oturum neslini değiştirir; geç dönen olumlu sonuç
atılır. Yerel stop supervisor'ı kapatmadığından sonradan açık bir gözlem oturumu
açılabilir; bekleyen müdahale kayıtları korunur. Shutdown'dan sonra aynı
Coordinator ile yeniden başlatma reddedilir.

Görev iptali izlemenin otomatik kapanmasına yol açmaz. FAILED/CANCELLED,
fiziksel iniş kanıtı olarak kullanılmaz. Yeni LAND/DISARM/mod komutu veya otomatik
recovery başlatılmaz. KeyboardInterrupt ve diğer BaseException kesilmeleri tanıya
alınır, yeniden yükseltilir; işlem/kilit bayrakları bırakılır. Ani process kill
veya güç kaybında Python cleanup garantisi yoktur.

## Test ve kalite sonuçları

**Son tam koşu: 554 PASS, 1 FAIL, 0 SKIP — toplam 555 test.** Yeni kapsam:
runtime modülünde 90 test ve mevcut lifecycle modülünde 1 entegrasyon testi;
toplam **91 yeni test geçti**.

| Modül | Geçen | Başarısız |
|---|---|---|
| `test_mission_runtime_supervision.py` | 90 | 0 |
| `test_mission_lifecycle_supervision.py` | 28 | 0 |
| `test_mission_coordinator.py` | 57 | 1 |
| Diğer mevcut regresyon modülleri | 379 | 0 |

Bilinen hata ayrı tutulur:
`tests/test_mission_coordinator.py::test_start_mission_succeeds_after_flight_verification`.
Test RUNNING bekliyor; gerçek sonuç mevcut koruma nedeniyle
`NotImplementedError: Mission execution is not implemented yet.`.
Test dosyası önceki hash'iyle aynı; test silinmedi, zayıflatılmadı, skip/xfail
eklenmedi. Periyodik izleme açıkken korumanın kaldığı ayrıca sınandı.

Yeni testlerde fake saat, fake kaynak ve gerektiğinde kapsam sonunda join
edilen ThreadPoolExecutor kullanılır; runtime thread eklenmedi. Testlerde canlı
MAVLink açma engeli korunur. Farklı başarısızlıkların onaya kadar saklanması,
tekrarlı olayların birleştirilmesi, stale acknowledgment reddi, stop/restart,
eşzamanlı tick, deadline sınırları, cancellation/shutdown ve recovery tanıları
deterministik olarak sınandı. Gerçek SITL kanıtı değildir.

Son kanıt koşusunun komutları:

```text
/opt/anaconda3/envs/ardupilot-dev/bin/python -m pytest tests/ -q --tb=short --junitxml=docs/step9-evidence/runtime-supervision/pytest.xml
/opt/anaconda3/envs/ardupilot-dev/bin/python -m ruff check autonomy/ tests/
/opt/anaconda3/envs/ardupilot-dev/bin/python -m ruff check autonomy/ telemetry/ tests/
/opt/anaconda3/bin/python -m mypy --ignore-missing-imports --explicit-package-bases autonomy/ telemetry/ tests/
/opt/anaconda3/envs/ardupilot-dev/bin/python -m compileall -q autonomy telemetry tests
git diff --check
```

Çıkış kodları sırasıyla **1, 0, 0, 0, 0, 0**. Ruff temiz; sınırlı mypy 23
dosyada temiz; compile ve whitespace temiz. Mypy'nin importları yoksayan
seçeneği üçüncü tarafların tam tip doğrulaması anlamına gelmez. Coverage ve
pre-commit yapılandırması bulunmadığından kapsam yüzdesi veya çalıştırılmamış
kontrol için PASS üretilmedi.

[Manifest ve ham sonuçlar](step9-evidence/runtime-supervision/results.json),
[JUnit raporu](step9-evidence/runtime-supervision/pytest.xml). Kaynak hash'leri
kontrollerden önce ve sonra eşleştirildi. Ara koşularda 68, 88 ve sonrasında
90 runtime testi geçmiştir; kalıcı kanıt son sürüme aittir. Ara mypy koşularında
testteki geçersiz girdi türü ve Optional daraltma bulguları düzeltildi.

## Kalan riskler ve Step 9 kapısı

- Çağıran döngü düzenli tick vermelidir. Tick/status erişimi olmazsa yazılım
  aynı yürütme bağlamında deadline alarmını zamanında üretemez.
- Uzun senkron kontrol fazları işlem/telemetri sahipliğini tutar. Gözetim boşluğu
  BUSY/OVERDUE olarak görünür; kesintisiz paralel gözetim sağlanmaz.
- Timeout kooperatiftir; bloke eden OS/transport çağrısını zorla kesmez. Aşım
  ancak çağrı döndüğünde sınıflandırılabilir.
- Receive-time freshness, kaynak üretim yaşı/kuyruk gecikmesini kanıtlamaz;
  `source_age_verified=False` korunur.
- Ham bağlantı paylaşımı, ayrı guard veya başka süreç aynı koruma altında
  değildir. Belirlenmiş tek controller/coordinator sözleşmesi gerekir.
- Tanı onayı kalıcı kimlik doğrulama veya operasyonel müdahale sözleşmesi
  değildir. Dış log saklama ve yetkili operatör arayüzü ayrıca değerlendirilmelidir.
- Pozitif görev yaşam döngüsü, gerçek telemetri profili, aktif uçuş sonlandırma
  ve yetkilendirilmiş SITL/failsafe kanıtları açık kalır.

I/O maliyeti gözlem penceresinde N mesaj için O(N), zamanlama hesabı sabit iş
yapar. Saklanan koşul/rapor sayısı enum kümeleriyle sınırlıdır; sınırsız mesaj
kuyruğu yok. Gerçek performans ve gecikme ölçümü yapılmadı.

## Git, dokümantasyon ve sonraki adım

Dal: `feature/mission-flight-integration`. Mevcut HEAD:
`2fd8a37c0e3e45ed6752cd57b00d9369dc607e8a`. Yeni commit/push/merge yok;
sonuçlar manifestteki değiştirilmiş çalışma ağacına aittir. Önceki kullanıcı
işleri, eski kanıtlar ve ArduPilot kaynakları korunmuştur.

README, tasarım, SITL planı ve tek Space taslağı güncellendi. Space'e yazılmadı,
yeni sayfa açılmadı. ADR-012'nin kabul statüsü değiştirilmedi; FR-001 ve
SR-001–SR-004 için Verified iddiası yok.

Yetkilendirme sonrasında hunk bazında ayrılabilecek commit önerileri:

1. `feat: add cooperative runtime observation scheduling`
2. `fix: retain monitoring incidents until explicit diagnostic acknowledgment`
3. `test: cover runtime monitoring deadlines and lifecycle boundaries`
4. `docs: record step 9.157 runtime supervision evidence and limits`

Sıradaki iş, uzun kontrol fazlarının gözetim sözleşmesini ve kaynak yaşı
stratejisini tamamlamak; ardından ayrı yetkilendirmeyle SITL kanıtlarını
üretmektir. Bu tur uçuş, mod değişimi, ARM/TAKEOFF/LAND/DISARM veya failsafe
tetikleme işlemi çalıştırılmadı. **Step 10 için geçiş kapısı açık değildir.**
