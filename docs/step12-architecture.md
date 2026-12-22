# Step 12 — Açık veri sözleşmeleri ve pasif entegrasyon: güncel mimari

> Publication copy: historical development context is retained; local audit paths/attachments are omitted. Current PR-tree validation: [publication evidence](publication/step12-validation.json). Operational flight was not tested.


22.12.2026, interface-gap devam çalışması. Güncel strict API
`landing_interfaces/exchange.py` içindedir. Önceki `contracts.py` API'leri korunur;
onların yalnız etiket/receipt kontrolü birim veya clock uyumluluk kanıtı sayılmaz.
Bir entegrasyon tüketicisi artık aşağıdaki explicit-contract yolunu kullanmalıdır.

## Güncel veri yolu ve güven sınırı

`Producer'ın mevcut PerceptionResult → LandingTargetReport → DeclaredTarget(report, ResultContract) → target_data_availability(expected, now_clock, …)`

`Producer'ın mevcut SensorObservation → DockReport → DeclaredDock(report, ObservationContract) → dock_data_availability(enabled=False, …)`

Producer ve consumer sözleşmeleri birbirinden ayrı verilmelidir. Adapter bunları
eşleştirir; consumer beklentisini gerçek producer metadatası gibi tahmin ederek
eklemez. Report/result/observation nesneleri aynen tutulur; veri yeniden
timestamp'lenmez, birim/frame dönüşümü yapılmaz. I/O/provider çağrısı/runtime hook yok.

## Public metadata sözleşmeleri

| Tip | Alanlar / invariant | Açık sınır |
|---|---|---|
| ClockDomain | nonempty domain_id, epoch_id; unit yalnız `s` | Receipt ve processing aynı yerel monotonic origin/session olmalı; etiketler clock doğrulaması değildir |
| ReferenceFrame | frame_id, definition_id, origin_id, ordered unique nonempty axes tuple | definition_id yön/convention/version için producer ile anlaşılmış referans; NED/ENU/body/geometri seçilmez |
| MeasurementSpec | nonempty quantity name ve exact unit token | Alias/ölçek/convert yok; ölçüm fiziksel anlamı producer contract'ına aittir |
| ObservationContract | SensorIdentity, receipt ClockDomain, exact measurement schema, optional measurement ClockDomain ve optional frame | frame=None açık unframed scalar beyanıdır; measurement_clock=None AVAILABLE örnekte kaynak timestamp yok demektir |
| ResultContract | output frame/clock/measurement schema ve TAM benzersiz ObservationContract tuple | Bütün input receipt saatleri output receipt/processing saatiyle aynı olmalı |
| DeclaredTarget / DeclaredDock | Mevcut report ve producer contract | Tipler immutable; target frame etiketi kendi frame metadata'sıyla çelişemez |

Result/input ölçüm adları ve kaynak sırası semantik öncelik sağlamaz; kümeler
isim/kimlik anahtarıyla karşılaştırılır. Frame axes sırası ise frame tanımının
parçasıdır. Kaynak anahtarı (source_id,sensor_id) unique, sensor_type da exact eşleşir.

## Kontrol sırası ve hata davranışı

Önce Step 12 mevcut config/lifecycle validation payload=None ile yeniden kullanılır;
bu aşamada yaş çıkarımı yapılmaz. Missing/cancel/shutdown/disabled veri açmaz.
Producer frame tanımı/orijini/eksenleri, clock domain+epoch ve quantity/unit şeması
consumer beklentisiyle karşılaştırılır. now_clock da receipt/processing clock'uyla
eşleşmeden hiçbir timestamp karşılaştırması veya yaş hesabı yapılmaz.
Sonra actual payload kaynak/ölçüm/unit/source-clock etiketi kontrol edilir ve
mevcut Step 11 availability ile input receipt/output processing yaşları değerlendirilir.

Retler FRAME_MISMATCH, RECEIPT_CLOCK_MISMATCH, MEASUREMENT_CLOCK_MISMATCH,
MEASUREMENT_SCHEMA_MISMATCH, UNIT_MISMATCH, SOURCE_MISMATCH ve source-specific
SOURCE_* nedenleridir. report=None kalır; dönüştürme/fallback/healthy cache yok.
Invalid config TypeError/ValueError'dır. Metadata mismatch diagnostic'i sınıflar;
gerçek sensor error eski SensorError nesnesiyle korunur. Diagnostic üreticisi
hassas veri koymamalıdır; kütüphane log/I/O yapmaz.

## Timestamp ve unavailable sözleşmesi

Yerel now/receipt/processing/delivery zamanları sonlu, nonnegative saniyedir;
budget pozitif, eşit sınır kabul edilir. Step 11 negative/NaN/inf/huge overflow
constructor validation'ı aynen kullanılır. Yeni strict yol ERROR/UNAVAILABLE gibi
olumsuz kayıtlardaki bilinen gelecekteki local receipt/processing/delivery
timestamp'lerini de reddeder. Unavailable durumlarda ölçüm ve kaynak timestamp'i
uydurulmaz; eksik veri açık status/diagnostic ile aktarılır.

Kaynak measured_at yerel saatle kıyaslanmaz. measurement_clock domain etiketi
actual observation ile eşleşmeli; epoch producer declaration'dır. Bağımsız source
saatinin sayısal olarak now'dan büyük olması gelecekte olduğunu kanıtlamaz.
Source-age-verified her durumda False kalır; senkronizasyon, source replay veya
restart'ın fiziksel doğrulaması eklenmedi. Source clock doğrulaması ayrı politika
ve producer kanıtı olmadan sağlanamaz. Report kimliği/message_id korunur.

## Yerel teknik karar S12-L02

Mevcut Step 11/12 public API'lerini değiştirip semantik varsayım yapmak yerine
additive explicit-contract adapter yolu seçildi. Clock/unit/frame şeması zorunlu
ama değerler producer/consumer tarafından beyan edilir. Yeni dependency, hardware
driver, dock protokolü, registry, active reader/thread, uçuş/state transition yoktur.
Tuğçe-owned navigation/sensing kodu değiştirilmedi. Producer seçimi ve fiziksel
frame/unit/accuracy anlaşması tamamlandı iddiası yoktur.

## Güncel risk ve açık sınırlar

S12-R02 metadata karışması için yazılım önlemi artık exact frame/unit/source
contract kontrolüdür; fiziksel semantik/kalibrasyon riski açık kalır. S12-R03 receipt
clock epoch uyuşmazlığı tespit edilir; source replay/clock mapping doğrulanmaz.
S12-R05 caller yanlış metadata veya eski availability kullanabilir: her kullanımda
assessment ve güncel runtime/stop bilgisi gereklidir. Etiketler authenticated
provenance değildir. Rate/size limit ve realtime performans hedefi tanımlı değil.
Dock varsayılan kapalı ve hedef verisinden bağımsız; data AVAILABLE fiziksel
contact/latch/charging/safe-to-land anlamına gelmez. Eski operasyonel riskler sürer.

## İlk uygulamanın mimari/risk kaydı — tarihsel

# Step 12 — Hassas iniş ve opsiyonel dock arayüzü: mimari ve risk kaydı

22.12.2026. Fatma'nın sistem entegrasyonu kapsamındaki pasif arayüz uygulamasıdır.
Roadmap başlığı doğrudan okundu; beklenen çıktı “Opsiyonel kapsam ve güvenlik
değerlendirme kaydı”. Roadmap ayrıntılı sensör, koordinat sistemi, dock protokolü
ve sayısal operasyon limiti belirtmiyor. SRS Precision Landing ve Optional Dock
kategorileri Doğrulanmadı. ADR-008 dock'u opsiyonel, ADR-012 gözetimi pasif tutar.

## Veri yolu ve API

`Mevcut SensorObservation → mevcut PerceptionResult → LandingTargetReport → landing_target_availability`

`Mevcut SensorObservation → DockReport → dock_availability (varsayılan kapalı)`

Bu oklar yalnız açık fonksiyon çağrısıdır; yeni runtime bağlantısı yoktur.
`landing_interfaces/contracts.py` standart kütüphane dataclass/Protocol ve mevcut
Step 11 doğrulamasını kullanır. Acquisition, decoder ve sensör algoritması içermez.

| Public API | Sözleşme |
|---|---|
| LandingTargetReport(target_id, frame_id, result) | Immutable üretici hedef/frame etiketleri; result aynı PerceptionResult nesnesidir |
| LandingTargetSource.latest_target() | Gelecekteki cached/nonblocking provider Protocol; çalıştırılmaz |
| DockReport(dock_id, observation) | Aynı SensorObservation, kaynak ve zamanlar korunur; scalar alanlara mekanik/elektrik anlam yüklenmez |
| DockSource.latest_dock() | Cached/nonblocking Protocol; discovery/handshake/komut yok |
| InterfaceAvailability | Yalnız AVAILABLE veri exposed; ret halinde report=None, reason ve opsiyonel SensorError |
| landing_target_availability | Explicit target/frame/processor ve TAM kaynak kimlik kümesi eşleşir; tüm input receipt ve processing yaşları kontrol edilir |
| dock_availability | enabled=False varsayılan; aktif veri değerlendirmesi için beklenen dock ve SensorIdentity zorunlu; tek receipt-age kontrolü |

## Zaman, hata ve yaşam döngüsü

now ve receipt/processing zamanları aynı yerel monotonic origin'den gelmelidir.
Budget'lar çağıran tarafından sonlu ve pozitif verilir; eşit yaş kabul edilir.
Source measured_at farklı/unverified clock'ta kalır; saat dönüştürülmez. Yeni
processing/delivery eski input'u tazelemez. Sonuç her kullanımda yeniden değerlendirilir.

Eksik veri MISSING_TARGET/MISSING_DOCK; identity retleri TARGET_MISMATCH,
FRAME_MISMATCH, PROCESSOR_MISMATCH, SOURCE_MISMATCH, DOCK_MISMATCH verir.
Mevcut Step 11 STALE/FUTURE/ERROR vb. retleri ve diagnostic korunur. Hatalı
programlama/config girdisi TypeError/ValueError yükseltir; sessiz fallback yoktur.
Unhealthy perception raporunda provenance bulunmayabilir; diagnostic veri olarak
korunur, olumlu veri açılmaz. Etiketler güvenilir kimlik doğrulaması değildir.

cancelled/shutdown explicit bool snapshot'larıdır; shutdown önce değerlendirilir.
Bu işaretler API'ye verilirse veri açılmaz. Coordinator otomatik okunmaz, hiçbir
iptal/iniş/durum komutu gönderilmez. Bağlantı/failsafe/incident kontrolü mevcut
runtime'ın sorumluluğudur. Veri current olsa bile runtime kullanılamaz olabilir.
Provider timeout'u burada uygulanmaz: provider çağrısı/I/O yok. Gelecekteki producer
nonblocking/cached API'yi sağlamalı; acquisition timeout ve resource cleanup sahibi
ayrı tanımlanmalıdır. Beklenmeyen producer exception tüketicide yayılmalıdır.

## Yerel teknik karar S12-L01

Olası seçenekler: (1) Tuğçe'nin hedef algılama kodunu yazmak/kopyalamak; (2) onaysız
MAVLink landing/dock komutu eklemek; (3) mevcut sonuçları pasif etiketli envelope'da
taşımak. Kullanıcı yetki sınırlarına uygun üçüncü seçenek uygulandı. Bu kayıt yeni
formal Space ADR veya uçuş politikası onayı değildir. Public Step 9/10/11 API'leri
değişmedi; arayüzler source seçmez, dönüşüm/füzyon veya hedef geometrisi üretmez.

## Sahiplik ve açık producer contract

Tuğçe: gerçek hedef algılama, kamera/sensör işleme, hassas iniş sensing algoritması.
Fatma: passive envelope/adapter, consumer doğrulaması, sistem mimarisi.
Ortak: test/entegrasyon ve sonradan açıkça yetkilendirilecek SITL kanıtı.
Tuğçe-owned navigation/telemetry kaynakları baseline ile byte düzeyinde korunur.

Gelecek producer için anlaşılacak alanlar: target/frame kimliği, eksen/origin,
quantity/unit şeması, kalibrasyon, fiziksel doğruluk, source restart/replay/clock
mapping, acquisition yaşı, kayıp hedef davranışı. Dock için opsiyonel kullanım
kararı, transport/protokol, üretici durum semantiği, contact/latch/charging kanıtı,
timeout ve actuator yetkisi ayrı gereklidir. Şu API hiçbirini varsaymaz.

## Risk register ve operasyonel önkoşullar

| ID | Risk | Yazılım önlemi / kanıt | Kalan bağımlılık / sorumlu |
|---|---|---|---|
| S12-R01 | Current veri iniş izni sanılır | Passive API; runtime/incident entegrasyon testleri; komut yolu yok | Uçuş politikası/Step 9, Fatma + kullanıcı |
| S12-R02 | Frame/unit/target yanlış yorumlanır | Beklenen etiketler ve tam kaynak kümesi zorunlu | Fiziksel frame/quantity/kalibrasyon sözleşmesi, Tuğçe + Fatma |
| S12-R03 | Stale veya yeniden oynatılan sensör verisi | Input receipt/result age ve future kontrolleri | Source-age/replay/restart kanıtı, producer sahibi |
| S12-R04 | Dock availability mekanik güvenlik sayılır | Dock kapalı varsayılan; status yalnız veri durumu | Dock protokolü, interlock ve donanım kanıtı, henüz atanmadı |
| S12-R05 | Cache veya lifecycle flag yanlış kullanılır | Yeniden assessment ve bool validation; cancellation/shutdown testleri | Caller aynı monotonic origin ve güncel runtime'ı sağlamalı |
| S12-R06 | Büyük provenance veya kötü niyetli producer | Sınırlı döngü O(n+m); exception yayılımı; transport yok | Güven sınırı/rate limit üretici-tüketici tasarımında belirlenecek |

İlk operasyonel implementasyon öncesi: Step 9 execution/recovery/iptal politikası,
hedef kaybı ve bağlantı kaybı politikası, ArduPilot failsafe önceliği, operator
otoritesi, frame/units ve source-clock sözleşmesi onaylanmalı. Ayrı yetkili SITL
normal/hata/timeout/stop kanıtı, daha sonra ayrı donanım yetkisi gerekir. Burada
ARM/TAKEOFF/LAND/RTL/LANDING_TARGET mesajı, dock aktüatörü veya MissionState geçişi
eklenmedi. Step 12'nin operasyonel bütünü bu bağımlılıklar nedeniyle engellidir.
