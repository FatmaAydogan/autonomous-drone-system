# Step 9 — Gözlem ve yaşam döngüsü tasarımı

16.12.2026 — Uygulama öncesi inceleme kaydı. Bu tasarım yalnız yazılım gözlemi,
komutların eşzamanlı kullanımını reddetme ve tanı üretme kapsamındadır. Yeni bir
otomatik uçuş kurtarma politikası tanımlamaz.

| Bileşen | Mevcut sorumluluk | Bu çalışmadaki sınır |
|---|---|---|
| MissionManager | Altı görev durumu ve geçiş doğrulaması | Fiziksel güvenlik veya uçuş komutu sağlamaz; ikinci görev durum makinesi eklenmez. |
| MissionCoordinator | Başlangıç sırası, hata kaydı, mevcut kurtarma çağrıları | İptal/kapatma talebini izler; ARM denemesi öncesi komutları engeller; sonrası için açık müdahale gereksinimi bildirir. |
| DroneController | MAVLink komutları ve durum doğrulama | Aynı controller üzerinden tek işlem/okuma sahibi; komutsuz gözlem penceresi sağlar. |
| FlightSupervisor — yeni | Henüz yok | Gözlemi değerlendirir, yapılandırılmış olay ve değişmez rapor üretir; görev durumunu veya uçuş modunu değiştirmez. |
| telemetry_reader | Kendi bağlantısında bağımsız terminal okuyucusu | Controller bağlantısını doğrudan paylaşmamalı; subscriber veya arka plan worker olarak bağlanmaz. |

İnceleme: controller'daki her `recv_match()` çağrısı ve bağımsız telemetry reader
doğrudan okuma yapabiliyor. Aynı bağlantının paylaşılması gerekli mesajın başka
okuyucu tarafından tüketilmesine yol açabilir. Tek işlem sahipliği, her controller
operasyonu boyunca komut gönderiminden önce edinilecek; iç içe controller
çağrıları aynı sahipte çalışacak. Başka bir thread veya gözlem sahibi beklemeden
reddedilecek. Bu kilit yeni thread oluşturmaz ve çok süreçli erişimi korumaz.

Gözlem pencere süresi sınırlı olacak. HEARTBEAT, GLOBAL_POSITION_INT ve
EXTENDED_SYS_STATE için kaynak kimliği, alan türleri ve yerel alım zamanları
ayrı tutulacak. Kaynak üretim zamanı doğrulanmış sayılmayacak; taşıma kuyruğu
boşaltılmayacak veya mesajlar arka plan kuyruğuna taşınmayacak. Tek son rapor
tutulacak; sınırsız olay/mesaj birikimi olmayacak.

Gözlem kapanışı yeni okuma yapılmasını durdurur; ödünç alınmış bağlantıyı
kapatmaz. Kontrol işlemi sürerken observer araya girmez. Dolayısıyla bu ilk
sürüm sürekli uçuş gözetimi değildir; çağıran uygulamanın zamanlama ve kaynak
yaşı sözleşmesi ile aktif uçuş sonlandırma politikası hâlâ gereklidir.

İptal ayrımı: ARM henüz denenmediyse yalnız mantıksal CANCELLED kaydı ve yeni
uçuş komutlarını engelleme mümkündür. ARM/TAKEOFF denenmişse, RUNNING dışarıdan
oluşturulmuşsa veya recovery sürüyorsa CANCELLED fiziksel güvenlik diye
raporlanmaz. Talep kaydedilir; yeni başlangıç adımları kontrol noktalarında
durdurulur; mevcut recovery ortasında yeni kontrol otoritesi alınmaz.

Bilinen eksikler: onaylı aktif iptal/kurtarma sahibi, sürekli scheduler,
kuyrukta beklemiş verinin yaşı, GCS heartbeat sahibi, bağlantı kapanışının uçuşa
etkisi ve SITL kanıtı. Pozitif RUNNING testi değiştirilmez; görev yürütme
koruması bu eksiklerle kaldırılmaz. Eski kanıtlar korunup yeni koşu ayrı
evidence dizinine kaydedilecektir.

## Uygulama sonrası sınır kaydı

Bu tasarımın gözlem/raporlama ve yerel komut engelleme kısmı uygulandı; sonuçlar
[devam raporunda](step9-supervision-report.md). Stop talepleri kontrol
noktalarında görülür; sınır kontrolünden sonra girilmiş bir komut geri
alınamaz. İşlem boyunca sahiplik kilidi başka okuyucuları reddettiğinden bu
ilk sürüm sürekli paralel gözetim değildir. Ham transport'a erişen başka
kod/süreçler aynı guard kullanmıyorsa korunmaz. Operasyonel kontrol yetkisi
ve kaynak yaşı stratejisi onaylanmış sayılmadı.

## Step 9.157 — İşbirlikçi periyodik gözlem uygulaması

17.12.2026. Step 9.156 tasarımının gözlem kapsamındaki uygulaması
[geliştirme raporunda](step9-runtime-supervision-report.md) kayıtlıdır.
ADR-012'nin 16.12.2026 politika/sorumluluk onayı korunur; yeni fiziksel kurtarma
veya otomatik uçuş kontrol yetkisi verilmiş değildir.

Coordinator izleme oturumunu başlatır, durdurur ve rapor kullanılabilirliğini
yönetir. Çağıran uygulama aynı yürütme döngüsünden `monitoring_tick()` verir.
FlightSupervisor yalnız gözlem ve rapor üretir; Driver ve TelemetryOwnership
okuma sahipliğini korur. Yeni worker, subscriber veya mesaj kuyruğu yoktur.

```mermaid
sequenceDiagram
    participant A as Application loop
    participant C as MissionCoordinator
    participant S as FlightSupervisor
    participant D as DroneController
    participant O as TelemetryOwnership
    A->>C: start_monitoring(config)
    loop Caller-driven ticks
        A->>C: monitoring_tick()
        C->>C: Check due time and operation ownership
        alt Due and available
            C->>S: observe(timeout)
            S->>D: observe_flight(timeout)
            D->>O: claim observer
            D-->>S: FlightObservation or error
            S-->>C: SafetyReport
            C->>C: Validate timing and retain incidents
        end
        C-->>A: MonitoringStatus
    end
    A->>C: stop_monitoring or shutdown
    Note over C,O: No flight command or transport close
```

İlk tick hemen vadelidir. Sonraki vadeler ilk oturum zamanına bağlıdır;
kaçırılan örnekler topluca çalıştırılmaz. MonitoringConfig aralık, gözlem
timeout'u, başlangıç gecikmesi ve rapor yaşını doğrular. Bütçe hem rapor yaşına
hem supervisor.max_age değerine sığmalıdır. Saat monotonic'tir.

Örnek yalnız yazılım kullanımını gösterir; sayılar operasyonel uçuş eşikleri
olarak onaylı değildir. Coordinator ve supervisor'ın önceden kurulmuş olması,
tick'lerin çağıran tarafından düzenli verilmesi gerekir:

```python
from autonomy.mission_coordinator import MonitoringConfig

settings = MonitoringConfig(
    observation_interval=1.0,
    observation_timeout=0.25,
    max_schedule_lateness=0.25,
    max_report_age=2.0,
)
coordinator.start_monitoring(settings)
# Called once from each iteration of the application's own event loop.
status = coordinator.monitoring_tick()
```

`receipt_current` ve `operator_intervention_required` ayrı bilgilerdir.
Olumlu yeni veri bekleyen müdahale gereksinimini temizlemez. Farklı hata
koşullarının ilk raporları saklanır, aynı koşul tekrarları birleştirilir. Açık
onay son olay kimliği, açıklama, güncel olumlu gözlem ve çekişmesiz yerel durum
ister. Onaylanan raporlar son acknowledgment kaydında korunur. Onay görev
durumu, iptal/shutdown bayrağı veya başarısız kurtarma durumunu değiştirmez.

Stop/shutdown oturum neslini değiştirir; geç dönen olumlu sonuç atılır. Yerel
stop transport'u veya supervisor'ı kapatmaz; shutdown mevcut supervisor'ı
kapatır. İptal gözlemi kendiliğinden durdurmaz. FAILED/CANCELLED iniş kanıtı
değildir. Uzun kontrol işlemleri sırasında kesintisiz gözetim, kaynak üretim
yaşı ve pozitif RUNNING yaşam döngüsü hâlâ açık kapılardır.
