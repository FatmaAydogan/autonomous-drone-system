# Autonomous Drone System

ArduPilot, MAVLink ve Python tabanlı görev yönetimi projesi. Geliştirme Step 9
inceleme kapısında; görev yürütme koruması aktiftir. Step 9 tamamlanmadı ve
Step 10 başlatılmadı. Gerçek donanım kullanımı bu çalışmanın kapsamında değildir.

Güvenli otomatik kontroller için mevcut Conda ortamı:

```bash
conda activate ardupilot-dev
python -m pytest tests/ -q
python -m ruff check autonomy/ tests/
git diff --check
```

`tests/conftest.py` otomatik testlerde canlı `mavlink_connection` açılmasını
engeller. Bağlantı fabrikasını inceleyen testler ayrıca mock kullanır. Bu koruma
üretim kodunu veya elle çalıştırılan betikleri değiştirmez.

`test_start_mission_succeeds_after_flight_verification`, eksik görev yürütme
yaşam döngüsü nedeniyle hâlâ başarısızdır; hata atlanmaz veya gizlenmez.
Diğer testlerin geçmesi uçuş güvenliği kanıtı değildir.

`autonomy/drone_controller.py` dosyasını doğrudan çalıştırmak uçuş denemesi
başlatabilir. Bu inceleme kapsamında çalıştırılmadı. SITL uçuşları ve failsafe
senaryoları ayrı, açık yetkilendirme gerektirir.

- [Step 9 inceleme ve devir raporu](docs/step9-review.md)
- [İlk güvenlik gözetimi ve yaşam döngüsü raporu](docs/step9-supervision-report.md)
- [Step 9.157 periyodik gözlem tamamlama raporu](docs/step9-runtime-supervision-report.md)
- [Gözlem ve sahiplik tasarımı](docs/step9-supervision-design.md)
- [Yetkilendirme bekleyen SITL doğrulama planı](docs/step9-sitl-validation-plan.md)
- [Space güncelleme taslağı](docs/step9-space-update-draft.md)
- [Otomatik kontrol kanıtları](docs/step9-evidence/results.json)
- [Sorumluluk dağılımı](CONTRIBUTING.md)

`FlightSupervisor` çağıran tarafından çalıştırılan, yalnız gözlem/raporlama
bileşenidir. `DroneController.observe_flight()` uçuş komutu veya mesaj akışı
isteği göndermez. Kontrol işlemleri ve observer aynı controller'da tek telemetri
sahipliği kullanır; ham bağlantıyı doğrudan başka okuyucuyla paylaşmak bu
korumanın kapsamı dışındadır. Arka plan scheduler veya subscriber eklenmedi.

`MissionCoordinator.cancel_mission()` ARM denemesi öncesinde yalnız mantıksal
iptal yapabilir. ARM/TAKEOFF sonrasında açık operatör müdahalesi hatası verir;
güvenli iniş veya otomatik DISARM varsaymaz. Stop talepleri kontrol noktalarında
uygulanır; sürmekte olan komut anında kesilmez. `shutdown()` yerel gözlemi
durdurur ve yeni başlangıcı engeller; uçuşu sonlandırmaz veya transport'u
kapatmaz. Onaylı aktif uçuş politikası ve SITL kanıtı hâlâ gereklidir.

Step 9.157 ile Coordinator'a `start_monitoring(config)`, `monitoring_tick()` ve
`stop_monitoring()` eklendi. Tick uygulamanın kendi döngüsünden çağrılır;
zamanlayıcı thread veya otomatik MissionState.RUNNING geçişi yoktur. Süreler
MonitoringConfig ile açıkça verilir. Uzun kontrol fazları gözetimi geciktirebilir.

`monitoring_status.receipt_current` yalnız yerel alım kullanılabilirliğidir.
Hatalar sonradan olumlu veri gelse de müdahale kaydında kalır. Tanı onayı için
`acknowledge_monitoring(incident_id, note)` en son olay kimliğini, güncel olumlu
gözlemi ve açıklamayı ister. İptal/shutdown veya başarısız kurtarmayı temizlemez;
görevi sürdürmez ve uçuş yetkisi vermez. Ayrıntılı sözleşme rapordadır.

17.12.2026 son otomatik sonuç: **554 geçti, 1 başarısız, 0 atlandı**. Ayrıntılar
ve kaynak hash'leri [runtime kanıtlarında](docs/step9-evidence/runtime-supervision/results.json).
Önceki 463/1 sonucu [önceki gözetim kanıtlarında](docs/step9-evidence/supervision/results.json)
korunur. Bu sonuçlar SITL uçuş doğrulaması değildir.
