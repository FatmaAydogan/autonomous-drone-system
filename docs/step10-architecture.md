# Step 10 — Pasif Navigasyon Mimarisi ve Veri Sözleşmeleri

19.12.2026. Yerel yazılım kapsamı; operasyonel uçuş kabulü değildir.
Önceki Step 10.4, 10.5 ve 10.8 raporları tarihsel kayıt olarak korunur.

## Sorumluluk ve veri akışı

```mermaid
flowchart LR
    M[MAVLink mesajları] --> D[DroneController.observe_flight]
    O[TelemetryOwnership] --> D
    D --> F[FlightObservation + PositionSnapshot]
    F --> S[FlightSupervisor raporu]
    S --> C[MissionCoordinator monitoring]
    C --> A[navigation_availability]
    A --> P[Koşullu kullanılabilir snapshot]
    P -. açık çağıran kararı .-> R[Saf varış hesabı]
    W[Doğrulanmış waypoint değerleri] --> R
```

Kesikli bağlantı otomatik yürütme değildir. Coordinator içine waypoint döngüsü,
reader, callback veya uçuş komutu eklenmedi. Yaşam döngüsü ve güvenlik olayı
sahipliği mevcut Step 9 bileşenlerinde kalır. Uygulama düzenli monitoring tick
sağlamaktan ve her tüketimde canlı kullanılabilirliği yeniden değerlendirmekten
sorumludur. Yeni güvenlik durum makinesi yoktur.

## Koordinat, irtifa ve mesafe

- Enlem derece cinsinden [-90, 90], boylam [-180, 180]; sınırlar kapsayıcıdır.
- Boolean/numeric string/None desteklenmez. NaN/inf ve sınır dışı değerler reddedilir.
- Waypoint hedef irtifası mevcut modelde sonlu ve pozitiftir. Üst operasyonel sınır
  tanımlanmamıştır; bu kural görev yürütme izni değildir.
- Position ölçüm irtifası sıfır/negatif olabilir. Birim home-relative metredir;
  MSL/AGL yerine kullanılamaz. Hedef ve ölçüm aynı home referansını varsayar.
- Observer ham lat/lon değerlerini boolean olmayan integer ve ±900000000 /
  ±1800000000 sınırlarında doğrular. relative_alt signed int32 milimetredir.
  GLOBAL_POSITION_INT.alt yerine relative_alt kullanılır.
- Mesafe, mevcut 6371000 m yarıçaplı küresel haversine hesabıdır. Elipsoidal,
  arazi/engel veya rota güvenliği hesabı değildir. Operasyonel hata bütçesi yoktur.
- Kutup/antipodal test toleransı kayan nokta hassasiyeti içindir; araç konum
  doğruluğu veya uçuş kabul eşiği değildir.

## Waypoint ve rota yaşam boyu geçerliliği

Waypoint.__init__ ve validated_waypoint_values aynı özel değer doğrulamasını
kullanır. Public parametre adları/sırası/defaultları korunmuş, type hints eklenmiştir.
Waypoint değiştirilebilir kalır; equality/identity davranışı değiştirilmedi.

Route.add_waypoint gelen nesneyi eklemeden doğrular. get_waypoints üyelik tuple'ını
oluşturur, her orijinal hedefi yeniden doğrular ve aynı nesneleri döndürür. Boş rota
ve duplicate hedef saklanabilir; bunlar yürütülebilir görev anlamına gelmez.
Geçersiz insertion listeyi değiştirmez. Tuple derin immutable snapshot değildir.

Varış hesabı hedefin üç alanını bir kez yakalar, ortak kurallarla doğrular ve
yakalanmış yerel değerlerle hesaplar. Önceden alınmış tuple'daki bozulmuş hedef de
bu sınırdan geçer. Yanlış nesne/tür TypeError, geçersiz değer veya eksik attribute
ValueError üretir. Bu, önceki sessiz/yanlış sonuç davranışının bilinçli sıkılaştırılmasıdır.
Yeni kilit veya kopya rota modeli yoktur. Eşzamanlı çok alanlı mutation atomikliği
garanti edilmez; görev düzenleme/yürütme sözleşmesi gelecekte ayrıca tanımlanmalıdır.

## Konum ve zaman sözleşmesi

PositionSnapshot ve FlightObservation frozen kalır. Konum, kaynak system/component
kimliği ve özgün yerel monotonic receipt zamanı taşınır. source_age_verified False'tur.
Snapshot kimliği doğrulaması kriptografik kimlik doğrulaması değildir.

position_from_report, report/heartbeat/konum zamanlarını ve tutarlılığı yeniden
doğrular. Legacy Position constructor'ının örneklediği geçici zaman dışarı verilmeden
özgün receipt zamanı ile değiştirilir. Legacy nesneye yapılan mutation kaynak snapshot'ı
etkilemez. Position.is_fresh artık bozuk/eksik veya temsil edilemeyen receipt/clock
değerinde False döndürür; age argümanının TypeError/ValueError sözleşmesi korunur.

Kaynak ölçüm zamanı, GPS/EKF, home kimliği/değişimi, replay ve MAVLink kuyruk
gecikmesi doğrulanmış sayılmaz. Yakın zamanda decode edilen eski kaynak verisi
yerel receipt kontrolünden geçebilir; bunun operasyonel güvenliği kanıtlanmaz.

## Runtime kullanılabilirliği ve varış

navigation_availability canlı MonitoringStatus okur; stop/shutdown/cancel,
in-progress, expired/late, hatalı gözlem ve bekleyen müdahalede position=None döner.
Adaptör aynı snapshot doğrulamasını kullanır, dönüşte durumu tekrar kontrol eder.
Yeni sağlıklı rapor eski müdahale latch'ini temizlemez. Acknowledgment yalnız
mevcut coordinator sözleşmesiyle yapılabilir; adaptör acknowledge çağırmaz.

Sonuç frozen ve tek anlıktır. valid_until üst sınırdır; cache kullanım veya uçuş
izni değildir. Her tüketimden önce tekrar değerlendirme gerekir. İptal/shutdown
daha önce döndürülmüş nesneleri geriye dönük değiştirmez. Atomik uçuş yetkisi yoktur.

Saf varış hesabı yatay/dikey toleransların ikisini de kapsayıcı karşılaştırır.
Tek örnektir; dwell/histerezis/hız koşulu yoktur. MissionState veya MAVLink'e dokunmaz.
Varış timeout politikası onaylanmamıştır. FAILED, LAND/RTL veya yeni waypoint komutu
üreten yeni davranış eklenmedi. Kullanıcının raporlama/komutları durdurma önerisi
operasyonel recovery onayı olarak uygulanmadı.

## Sayısal hata sözleşmesi

numeric_validation.is_finite_number yalnız finiteness dönüşümündeki OverflowError'ı
False olarak normalize eder. Girdi kırpılmaz, yuvarlanmaz veya string'den çevrilmez.
Mevcut domain tip kontrolleri TypeError; bozuk sayısal değerler ValueError üretir.
Adaptör/snapshot'ın önceden ValueError kullanan sınırları korunur. Runtime geçersiz
yaşta INVALID, geçersiz dönüş saatinde mevcut INVALID_CLOCK tanısını üretir.

## Kod kalitesi, güvenlik ve karmaşıklık

Domain matematiği, transport ve görev yaşam döngüsü ayrıdır. Ortak waypoint/numeric
kuralları DRY; consumption-time validation KISS/API uyumluluğu nedeniyle seçildi.
Gereksiz immutable replacement/copy/lock eklenmedi. Saf domain public API'leri ve
yeni yardımcılar type hints taşır. Mypy'nin eksik importları yoksayan modu tam
bağımlılık güvenliği veya strict repo denetimi anlamına gelmez.

Normal sınırlı scalar doğrulama/varış/mesafe sabit sayıda işlem kullanır. Python'un
keyfi büyüklükte integer temsil maliyeti ayrıca değişebilir. Rota ekleme amortize
O(1), get_waypoints doğrulama ile O(n) zaman/O(n) tuple belleğidir. Observer N mesajda
O(N) çalışır; transport timeout kooperatiftir. Üretim latency veya sürekli gözetim
garantisi ölçülmedi. Yeni sınırsız kuyruk/runtime thread'i yoktur.

Canlı bağlantılar test fixture'ında engellenir. Kaynak/kanıt gizlilik taraması ve
metadata sanitizasyonu yapılır. Coverage/Bandit test ortamında kurulu veya repo'da
yapılandırılmış değildir; yüzde/statik güvenlik PASS iddiası üretilmez.

## Kaynaklar

- [Gereksinim ve test matrisi](step10-requirements-traceability.md)
- [Tamamlanma ve açık kapılar](step10-completion-report.md)
- [Önceki pasif entegrasyon](step10-4-passive-navigation-report.md)
- [Önceki runtime sözleşmesi](step10-5-runtime-compatibility-report.md)
- [Sayısal taşma düzeltmesi](step10-8-numeric-overflow-report.md)

## Step 10.9 — Main ile ortak ağaç

Main'deki standalone position_decoder, position_reader ve arrival_monitor korunur.
Decoder raw wire sınırlarını dönüşüm öncesi doğrular. Reader/monitor overflow-safe
limit ve nonfinite clock/deadline kontrollerini paylaşır; imzaların parametre/default
sözleşmeleri korunur. Legacy reader doğrudan recv_match kullanır, shared ownership
uygulamaz; yalnız exclusive bağlantı içindir. Aktif runtime bunları import etmez
ve cooperative monitoring blocking monitor'ı çağırmaz. İkinci aktif okuyucu yoktur.
[Uzlaştırma kararları ve ortak testler](step10-9-main-reconciliation-report.md).
