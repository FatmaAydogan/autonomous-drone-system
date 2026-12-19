# Step 9 — Kontrollü SITL doğrulama planı

Tarih: 16.12.2026. **Taslak; uygulanmadı; uçuş/failsafe yetkilendirmesi bekliyor.**
Bu belgeyi kabul etmek, içindeki uçuşların otomatik olarak çalıştırılması anlamına
gelmez. Gerçek donanım kapsam dışıdır. Senaryolar ayrı ayrı yetkilendirilmelidir.

## Ortak başlangıç kontrol listesi

- [ ] Yalnız ArduCopter SITL kullanıldığı; seri/USB/radyo/donanım köprüsü olmadığı doğrulandı.
- [ ] Test sorumlusu, gözlemci, durdurma yetkisi ve kurtarma sahibi belirlendi.
- [ ] ArduPilot sürümü/commit'i, araç modeli, kalkış konumu, home ve başlangıç durumu kaydedildi.
- [ ] Uygulamanın kaynak manifesti, Python/pymavlink sürümü ve komut satırı kaydedildi.
- [ ] Her senaryo temiz bir simülatör durumunda başlatılacak; önceki FAILED/CANCELLED MissionManager nesnesi yeniden kullanılmayacak.
- [ ] Bağlantı adresi `udpin:127.0.0.1:14551`, router/port yönlendirmeleri, system/component kimlikleri kaydedildi.
- [ ] GCS/MAVProxy/uygulama kimlikleri, heartbeat gönderen süreç ve outbound/inbound veri yolları açıkça eşlendi.
- [ ] Gerçek yüklü sürümden `FS_GCS_ENABLE`, `FS_GCS_TIMEOUT`, `FS_OPTIONS`, RC/batarya failsafe ve mevcut fence/pre-arm parametreleri dışa aktarıldı. Hiçbir koruma kapatılmayacak.
- [ ] Beklenen failsafe eylemi parametre anlık görüntüsünden belirlendi ve operatör tarafından onaylandı; “varsayılan RTL” varsayımı yapılmayacak.
- [ ] Gerekli home/GPS/EKF ve pre-arm koşulları simülatör tarafından sağlandı.
- [ ] Nominal 5 m hedefi mevcut CLI'den alınan bir plan önerisidir; yetkilendirmede hedef, üst sınır ve zaman bütçesi kesinleştirildi.
- [ ] HEARTBEAT, SIMSTATE, COMMAND_ACK, GLOBAL_POSITION_INT, EXTENDED_SYS_STATE ve STATUSTEXT kayıtları ile bağımsız simulator BIN/tlog kanıtı etkin.
- [ ] Müdahale yöntemi uygulamadan bağımsız; test yarıda kesildiğinde iniş veya simülatörün güvenli kapatılması sorumluluğu belirlendi.
- [ ] Uygulama `main()` veya coordinator uçuş yolu için ayrı açık izin alındı; bu incelemede hiçbiri çalıştırılmadı.

Test öncesi izin, cihazın gerçek durumunu varsaymayı veya failsafe ayarlarını
değiştirmeyi kapsamaz. Parametre değişikliği gerekirse önce mevcut değerler ve
değişikliğin etkisi incelenip senaryo yetkilendirmesine ayrıca dahil edilir.

## Beklenti ve kanıt sözleşmesi

Her senaryonun kaydı şunları içermelidir: senaryo ID'si, yetkilendirme kapsamı,
başlangıç kaynak hash'leri, SITL sürümü ve parametre profili, önkoşul kontrolleri,
uygulama ve bağımsız simulator zamanları, komut/ACK/telemetri sırası,
MissionManager önceki/sonraki durumu, hata gerekçesi, beklenen/gözlenen sonuç,
PASS/FAIL/BLOCKED kararı ve ham kanıt dosyalarının hash'leri.

Bir ACK yalnızca komut protokolü kanıtıdır. İniş için doğru system/component'ten
ON_GROUND ve DISARMED birlikte görülmelidir. Mevcut 3 s eşiği alım zamanlarına
uygulanır; tamponda eski verinin yeni alınması, bu koşulu tek başına güvenilir
kılmaz. Bağımsız kayıtla çelişen doğrulama FAIL sayılır.

Mevcut coordinator tam başlangıç doğrulamasından sonra **RUNNING'e geçmez**;
koruma kurtarma dener ve FAILED + `NotImplementedError` üretir. Bu beklenen
yazılım davranışı kabul edilebilir bir uçuş yaşam döngüsü tamamlanması değildir.
Normal inişin doğrulandığı bir CLI denemesinde MissionManager kullanılmaz;
görev durumu alanına “uygulanamaz” yazılır.

## Senaryolar

| ID / senaryo | Önkoşul ve simulator yapılandırması | Prosedür | Beklenen telemetri ve görev durumu | Failsafe beklentisi | Geçme/kalma ve gerekli kanıt |
|---|---|---|---|---|---|
| S09-01 — Hazırlık | Temiz SITL, ON_GROUND, DISARMED; doğru port ve kaynak kimliği. Uçuş komutu yetkilendirmesi bu senaryoya dahil değildir. | Yalnız bağlantı/SITL/preflight yolunu çalıştır; başka kaynaktan gelen mesajları ayrı testte yönlendir. | HEARTBEAT + SIMSTATE + yakın aralıklı ON_GROUND/DISARMED; IDLE → READY. | Yeni failsafe olayı beklenmez; mevcut korumalar açık. | READY yalnız tüm önkoşullarla; foreign source kabul edilirse FAIL. Kaynak kimliği, faz süreleri, parametre ve MAVLink kaydı. |
| S09-02 — GUIDED doğrulama | S09-01 geçti; yalnız mod değişimi açıkça yetkilendirildi; araç disarmed. | GUIDED iste, hedef component'ten HEARTBEAT ile doğrula. | İstenen custom_mode ve tutarlı HEARTBEAT; görev READY kalır. | Konfigürasyonun tetiklemeyi gerektirmediği koşulda yeni failsafe yok. | Yalnız gönderim/ACK başarı sayılmaz. İstek ve doğrulama zamanları gerekir. Reddedilen/zaman aşımı olan ayrı coordinator denemesi FAILED, ARM gönderilmemiş olmalı. |
| S09-03 — ARM doğrulama | S09-02 geçti; pre-arm kontrolleri açık; ARM için ayrı izin. | ARM iste; ACK ve hedef araç ARMED heartbeat'ini ayrı gözle. Ardından yetkili gözetici önceden belirlenmiş toparlama yolunu uygular. | ACK tek başına yetmez; ARMED biti gerekir. Fazı izole testte READY; coordinator ARM başarısızlığında FAILED. | Pre-arm engelleri korunur; başarısızlığı aşmak için ayar kapatılmaz. | ACK var, ARMED yoksa başarı kabul edilmemeli. Komut, ACK, bit değişimi ve toparlama kaydı gerekir. |
| S09-04 — TAKEOFF ve irtifa | Hazırlık/GUIDED/ARM geçti; 5 m veya yetkilendirilmiş başka irtifa, home/GPS/EKF uygun; bağımsız gözlemci hazır. | TAKEOFF iste; kabul ACK'sini, tırmanışı, hedefin mevcut %95 eşiğini ve ardından GUIDED'i ayrı kaydet. Korumanın mevcut kurtarma yolunu izle. | ACK → tırmanış GLOBAL_POSITION_INT → eşik → GUIDED. Coordinator ardından kurtarma dener; iniş doğrulanırsa FAILED + unimplemented gerekçesi; RUNNING yok. | Normal koşulda yeni failsafe beklenmez; oluşursa ayrı olay olarak incele. | Her faz bağımsız kanıtlanmalı, havadayken başarı/COMPLETED yazılmamalı. Hem bağımsız irtifa hem uygulama ölçümü, mod ve iniş kaydı gerekir. Bu sonuç Step 9 pozitif RUNNING kabulünü kapatmaz. |
| S09-05 — Uçuş sonrası mod değişimi | S09-04'e eşdeğer kontrollü uçuş; LAND veya RTL seçimi ve olası irtifa/home etkisi ayrıca onaylandı. | GUIDED dışı modu yetkili kontrolcüyle seç; coordinator'ın mod yeniden kontrolünü gözle. | LAND/RTL HEARTBEAT; FAILED, GUIDED kaybı gerekçesi. Coordinator tekrar GUIDED göndermemeli. | Failsafe kaynaklı mod seçildiyse sürüm/parametreye uygun davranış sürmeli. | LAND/RTL otomatik geri alınırsa FAIL. Coordinator bu dalda sürekli iniş gözetimi sağlamadığından bağımsız sorumlu inişi izlemeli; bu eksik sözleşme ayrıca BLOCKED kalır. |
| S09-06 — Normal LAND ve doğrulama | Kontrollü alçak uçuş; LAND yetkilendirildi, iniş yeri/bağımsız izleme belirlendi. | LAND iste; LAND heartbeat'i, ON_GROUND ve DISARMED'i sıralı kaydet. | LAND tek başına iniş değildir. ON_GROUND + DISARMED ile iniş doğrulanır. CLI kullanılıyorsa görev durumu uygulanamaz; coordinator koruma yolundaysa FAILED kalır. | LAND tamamlanırken uygulama GUIDED'e dönmemeli. | Havada DISARMED, yalnız ON_GROUND veya yalnız DISARMED başarı sayılırsa FAIL. Uygulama ve bağımsız simulator kanıtı gerekir. |
| S09-07 — TAKEOFF reddi/zaman aşımı | S09-03; koruma kapatılmadan simulator/test proxy üzerinden yalnız TAKEOFF ACK reddi/kaybı üretecek arıza noktası önceden incelendi ve yetkilendirildi. | Red ve ACK kaybını ayrı koş. Gerçek ARM durumu için sonradan heartbeat bekle. | FAILED; asıl TAKEOFF istisnası ve ARMED/DISARMED/bilinmiyor tanısı korunur. Otomatik LAND/disarm yapılacağı varsayılmaz. | ArduPilot'un parametreye bağlı davranışı bağımsız gözlenir; red fiziksel DISARMED kanıtı değildir. | Tanı yanlışsa, hata saklanırsa veya başarı yazılırsa FAIL. ARMED/bilinmiyor araç için onaylı kurtarma sahibi yoksa senaryo BLOCKED ve uçuş denenmez. |
| S09-08 — İrtifa timeout ve kurtarma | Yetkili nominal uçuş; uygulamaya giden altitude kanalını kontrollü kesen proxy, simulator bağımsız telemetrisi ve kurtarma sahibi hazır. | GLOBAL_POSITION_INT akışını uygulama tarafında kes; gerçek irtifayı bağımsız izle. Timeout sonrası kurtarmayı gözle. | Timeout → recovery; GUIDED ise doğrulanmış LAND, zaten LAND/RTL/SMART_RTL ise mod korunur. ON_GROUND + DISARMED görülse de görev FAILED, asıl irtifa hatası korunur. | ArduPilot güvenlik modu değiştirmişse uygulama geri almamalı. | Yanlış başarı veya RTL'nin LAND ile değiştirilmesi FAIL. Asıl hata, recovery sonucu, mod/konum/iniş ve proxy zamanları gerekir. |
| S09-09 — Recovery reddi/istisnası | S09-08 arıza yolu; kurtarma komutunu reddedecek veya bağlantı hatası oluşturacak dar kapsamlı proxy onaylandı. | LAND reddi, doğrulanmamış iniş ve recovery bağlantı hatasını ayrı çalıştır. | FAILED; hem asıl hata hem recovery hatası kaydedilir. “Recovery confirmed” veya görev tamamlandı yok. | Yetkili bağımsız sorumlu mevcut failsafe davranışını izler; uygulama rastgele yeni mod seçmez. | Eksik tanı veya güvenli iniş varsayımı FAIL. Farklı arızalar ayrı kanıt dosyalarında tutulmalı. |
| S09-10 — Eski/bozuk/eksik telemetri | Ayrı onaylı proxy; üretim ve iletim zamanı bağımsız kayıtta; özellikle disarmed/ground eski örnekleri gerçek araç durumuyla çelişecek kontrollü senaryo. | Önce bir iniş alanını 3 s'den fazla geciktir; sonra eski bir çifti birlikte yeniden ilet. Bozuk alan ve farklı component mesajlarını ayrı dene. | Tek alanın eskimesinde timeout; bozuk/foreign veri doğrulamaz. Birlikte yeniden oynatılan çiftin kaynak yaşı mevcut kodda garanti edilmez. | Simulator failsafe beklenen profille çalışır, uygulama veriyi düzeltmek için mod değiştirmez. | Yeniden oynatma fiziksel durumla çelişen iniş onayı verirse FAIL; SR-003 kapanmaz. Kuyruk/gözetim stratejisi olmadan bu bölüm BLOCKED kabul edilebilir. |
| S09-11 — Yalnız inbound telemetri kesintisi | GCS outbound heartbeat yolu kesilmeden uygulamaya veri akışının kesilebildiği ayrı proxy; kimlikler kaydedildi. | Uygulama receive yolunu kes, GCS heartbeat ve bağımsız simulator gözlemini sürdür. | Bekleme timeout/bağlantı hatası; görev FAILED veya henüz yürütme fazına girilmediyse başarısız hazırlık. İniş kanıtı yoksa güvenli başarı yok. | Bu işlem tek başına GCS failsafe tetiklediği kabul edilmez; ArduPilot outbound heartbeat almaya devam edebilir. | Yanlış failsafe varsayımı veya yerel timeout'u fiziksel iniş saymak FAIL. Her iki yönün paket kaydı gerekir. |
| S09-12 — GCS heartbeat/bağlantı kaybı | GCS heartbeat'i gerçekten gönderen ve ArduPilot tarafından tanınmış süreç belirlendi; yüklü sürümden failsafe profili ve FS_OPTIONS onaylandı; bağımsız güvenlik kanalı var. | Önce GCS heartbeat alındığını doğrula; sonra yalnız onaylanan heartbeat yolunu kes. Başka bir GCS'nin heartbeat ile olayı maskelemediğini kontrol et. Yeniden bağlanmayı ayrıca gözle. | ArduPilot olay/status ve mode değişimi bağımsız kayıtta. Uygulama fiziksel durumu doğrulayamıyorsa FAILED/bilinmiyor, başarılı iniş yok. | Kesin eylem parametre snapshot'ına bağlıdır; RTL/LAND/SmartRTL bekleniyorsa ilgili durum gözlenmeli. Reconnect sonrası otomatik GUIDED yok. | Süre ve eylem onaylı sürüm/profille uyuşmalı; aksi FAIL. Mevcut uygulamada heartbeat worker olmaması yüzünden kimlik/sahiplik belirlenmeden BLOCKED. |
| S09-13 — Tekrar kurtarma | İlk LAND doğrulandı fakat iniş doğrulama penceresi doldu; araç hâlâ ARMED ve LAND. İkinci deneme ayrıca onaylandı. | İlk timeout'u kaydet; güncel ARM/mod kontrolüyle ikinci recovery çağrısını çalıştır. DISARMED tekrar denemesini ayrı değerlendir. | LAND tekrar gönderilmez; yeni ON_GROUND + DISARMED çifti gerekir. DISARMED tek başına başarı üretmez. Görev FAILED terminal durumu korunur. | Devam eden LAND/RTL geri alınmaz. | Gereksiz tekrarlı mod isteği veya eski iniş verisiyle onay FAIL. İki denemenin komut sayıları ve telemetry zamanları gerekir. |
| S09-14 — Görev iptali sınırları | Yerde READY senaryosu bağımsızdır. ARM sonrası/TAKEOFF sonrası/aktif görev için politika kararı henüz yok. | Yerde iptalin yalnız mantıksal CANCELLED ürettiğini doğrula. Aktif uçuş iptalini sözleşme onaylanana kadar çalıştırma. | READY → CANCELLED; uçuş komutu yok. Aktif uçuş iptali BLOCKED; `cancel()` LAND/disarm çağırmaz. | İptal mevcut failsafe'i kapatmaz. | CANCELLED fiziksel güvenli iniş sayılmamalı. Aktif uçuşta sahip, izin ve toparlama kriteri yoksa test başlatılmaz. |

## Failsafe beklentilerinin kaynakları

GCS failsafe, GCS'den alınan heartbeat'in kaybıyla ilgilidir; yalnız uygulamanın
veri alamamasıyla aynı olay değildir. GCS hiç tanınmamışsa ilgili failsafe
etkinleşmeyebilir. Eylem ve geri bağlantı davranışı parametrelere bağlı olarak
değerlendirilmelidir. [ArduPilot GCS Failsafe](https://ardupilot.org/copter/docs/gcs-failsafe.html)
ve [yüklü sürüme uygun parametre referansı](https://ardupilot.org/copter/docs/parameters.html)
ile gerçek snapshot birlikte kullanılmalıdır; çevrimiçi latest liste, çalıştırılan
firmware'in kabul kanıtı değildir.

ON_GROUND ve ARM bitinin anlamları
[MAVLink mesaj tanımları](https://mavlink.io/en/messages/common.html#EXTENDED_SYS_STATE)
ile karşılaştırılmalıdır. Mesaj alanı anlamı, ölçümün güncel olduğunu kanıtlamaz.

## Durdurma ve değerlendirme

- [ ] Beklenmeyen mod, kimlik, fiziksel durum veya bağlantı yolu görülürse yeni uygulama komutu üretilmeden senaryo değerlendirmeye alındı; yetkili bağımsız sorumlu araç durumunu izledi.
- [ ] FAILED/CANCELLED veya exception hiçbir yerde fiziksel güvenli durum diye yorumlanmadı.
- [ ] Her senaryo PASS/FAIL/BLOCKED olarak kaydedildi; başarısız/engellenmiş senaryo gizlenmedi.
- [ ] Loglar, parametreler ve kaynak hash'leri ilişkilendirildi; test sırasında kaynak değiştirilmedi.
- [ ] Mock testleri ile gerçek SITL kanıtları ayrı tutuldu; gereksinimler otomatik Verified yapılmadı.
- [ ] RUNNING kabul testi ve operasyonel sözleşmeler kapanmadan Step 9 tamamlandı yapılmadı.
- [ ] Step 10 için ayrıca kullanıcı onayı alınmadan uygulama başlatılmadı.

## Gözetim ve yaşam döngüsü devam senaryoları

16.12.2026 ek kaydı. Önceki S09-01…S09-14 senaryoları korunur; yeni gözlem kodu
onların çalıştırılmış veya tamamlanmış olduğu anlamına gelmez. Yeni kaynak
sürümü [gözetim manifestiyle](step9-evidence/supervision/results.json) seçilmeli;
ilk incelemenin kaynak hash'leri yeni uçuş kanıtına taşınmamalıdır.

`cancel_mission()` yerel ARM öncesi mantıksal iptal sağlar. ARM sonrası,
RUNNING'de ve recovery sırasında operasyonel kontrol politikası hâlâ onaylı
değildir. S09-14'ün bu bölümleri BLOCKED kalır. `shutdown()` yerel observer'ı
durdurur; otomatik iniş, DISARM veya transport kapatma yapmaz. Devam eden
okuma/komut kendi faz sınırına kadar sürebilir.

Her eski ve yeni senaryoda bağımsız, adı belirlenmiş operatör/gözlemci zorunlu
önkoşuldur. Operatörün rolü senaryo bazında aşağıdaki gibi kaydedilir; gözlenen
belirsizlikte rastgele yeni uygulama komutu verilmez.

| Önceki senaryolar | Operatör gereksinimi |
|---|---|
| S09-01…S09-02 | Yerde/disarmed başlangıcı ve kimlikleri bağımsız doğrula; mod değişimi için ayrıca izin ver. |
| S09-03…S09-06 | ARM/TAKEOFF/LAND kapsamını ve toparlama sorumluluğunu açıkça onayla; bağımsız irtifa/mod/iniş izlemesi yap. |
| S09-07…S09-09 | ARMED/bilinmiyor veya recovery başarısızlığında müdahale sahibi ve bağımsız kontrol kanalı hazır değilse başlatma. |
| S09-10…S09-12 | Proxy ve GCS heartbeat sahipliğini doğrula; kaynak verisiyle uygulama raporunu bağımsız kıyasla; kesinti sonrası toparlama yetkisini önceden belirle. |
| S09-13 | İkinci recovery denemesini ayrı yetkilendir; mevcut LAND/RTL/SMART_RTL'nin korunmasını ve yeni iniş telemetrisini izle. |
| S09-14 | ARM öncesi mantıksal iptali fiziksel güvenlik kabulü sayma. ARM sonrası uçuş iptalini politika onayından önce çalıştırma. |

| ID / senaryo | Önkoşul | Prosedür | Beklenen davranış | Telemetri/kanıt | Geçme/kalma kriteri | Operatör müdahalesi |
|---|---|---|---|---|---|---|
| S09-15 — Komutsuz gözetim | Ortak checklist, tek controller/coordinator; gözlem için heartbeat ve position akışları önceden mevcut. Normal uçuş ayrıca yetkilendirilmiş olmalı. | Başlangıç fazları arasında ve izin verilmiş bağımsız gözlem pencerelerinde observe_safety çağrılarını kaydet; ayrıca hedef dışı kaynak ve eksik position dene. | Yalnız rapor; doğru kimlikli, taze alımda RECEIPT_HEALTHY; eksik/bozuk veride açık olaylar ve müdahale gereksinimi. Hiçbir uçuş komutu/stream isteği yok; görev durumu observer tarafından değiştirilmez. | Paket kaydı, alım zamanları, SafetyReport, source_age_verified=False; bağımsız simulator konumu. | Gözlem ek kontrol komutu üretirse veya eksik veriyi sağlıklı kabul ederse FAIL. Receive-time başarısı kaynak yaşını kanıtlamaz. | Fiziksel durum ile rapor çelişirse bağımsız izle; operatör, kontrol görevini observer'a devretmez. |
| S09-16 — İptal sınırları | ARM öncesi senaryo yerde; ARM sonrası alt senaryolar için onaylı kontrol sahibi ve ayrı uçuş yetkilendirmesi gerekli. | Önce GUIDED doğrulaması sırasında yerel iptal talebini dene. ARM, TAKEOFF, irtifa hata/timeout'u ve recovery esnasındaki talepleri ancak politika onayından sonra ayrı dene. | ARM öncesi mantıksal CANCELLED ve yeni ARM yok. ARM sonrası talep latch edilir, MissionPolicyRequired; yeni başlangıç fazı engellenir. Yeni recovery yetkisi varsayılmaz; sürmekte olan recovery ikinci komutla kesilmez. | Talep/kontrol noktası/komut giriş zamanları, görev durumu, ARM/mod/irtifa; orijinal hata ve recovery raporu. | Kontrol noktasından sonra girilmemiş faz gönderilirse, otomatik DISARM veya CANCELLED=iniş yorumu varsa FAIL. Kontrole önceden girilmiş komutun süresi ayrıca değerlendirilir. | Aktif uçuş politikası yoksa ilgili alt senaryolar BLOCKED. Bağımsız operatör fiziksel toparlamanın sahibidir. |
| S09-17 — Yerel kapanış ve kesilme | Yerde ve aktif uçuş senaryoları ayrı; aktif bölüm için kontrol devri/kapanış politikası onaylı ve bağımsız izleme hazır. | Observer close'u iki kez çağır; devam eden pencere sırasında close'u dene. Coordinator shutdown ve KeyboardInterrupt'ı ayrı kontrollü senaryolarda gözle. Process kill normal cleanup kanıtı olarak kullanılmaz. | Yeni gözlem yok; kapanıştan sonra olumlu rapor yayımlanmaz. Borrowed transport kapatılmaz. ARM sonrası operator-required hatası; komutlar yalnız sonraki kontrol noktasında engellenir. KI kaydedilir ve yeniden yükselir; kilitler bırakılır. | Gözlem başlangıç/bitiş, SHUTDOWN/OBSERVER_ERROR olayları, recovery tanısı, paket/bağlantı kaydı ve bağımsız araç durumu. | Yerel shutdown uçuşu bitirdi diye raporlanırsa, otomatik DISARM/çakışan mod veya transport kapatma görülürse FAIL. In-flight okuma gecikmesi timeout sözleşmesiyle karşılaştırılır. | Gözlem kapanınca bağımsız operatör izlemeyi sürdürür. Transport kapatma ve uçuş sonlandırma ayrı yetkilendirilir. |
| S09-18 — Sahiplik ve tekrar recovery | Tek bağlantı ve ortak guard; kendi ham okuyucusu olan başka süreç bağlanmamış. Uçuş üretmeyen alt senaryo önce; flight/recovery alt senaryosu ayrıca onaylı. | Kontrol işlemi sürerken observer isteği ve observer sahipken kontrol isteğini kontrollü dene. Aynı recovery çağrısına tekrar giriş dene. | BUSY/explicit error; reddedilen kontrol isteği komut göndermez. İç içe meşru controller okumaları çalışır. Recovery aynı anda ikinci kez başlamaz. | Sahiplik/istek zamanları, recv ve gönderim sayıları, recovery deneme numarası; her hata sonrası guard edinimi. | İki okuyucu aynı anda tüketirse, ret sonrası komut gönderilirse veya hata kilit bırakmazsa FAIL. Ham okuma/başka süreç bu mekanizmanın koruma kanıtı değildir. | Aktif denemede yanlış mod/komut olursa bağımsız kontrol sahibi değerlendirmeyi üstlenir; gözlem scheduler'ı yokluğu kritik sınır olarak tutulur. |

Bu ek senaryolar da **çalıştırılmadı**. Yazılım tarafındaki 95 yeni mock testi
SITL uçuş kanıtı değildir. LAND/RTL/SMART_RTL koruması ve failsafe parametre
değerlendirmesi önceki planla birlikte geçerlidir; yeni otomatik uçuş politikası
onaylanmadan ilgili aktif alt senaryolara başlanmaz.

## Step 9.157 periyodik gözlem ek senaryoları

17.12.2026 — Uygulama artık çağıran tarafından verilen periyodik tick ve açık
tanı onayı sağlar. Kaynak sürümü
[runtime manifestinden](step9-evidence/runtime-supervision/results.json)
seçilmelidir. Aşağıdaki senaryolar **çalıştırılmadı**; önceki önkoşullar ve ayrı
uçuş/failsafe yetkilendirmesi şartları korunur.

| ID | Önkoşul ve prosedür | Beklenen davranış ve kanıt | Operatör / geçme-kalma |
|---|---|---|---|
| S09-19 — Periyodik çağrı ve deadline | Tek controller/coordinator, aynı monotonic saat alanı; gerçek heartbeat/position yayın aralıkları kaydedilmiş olmalı. Önce yerde, sonra ancak ayrıca yetkilendirilmiş uçuş kapsamında tick başlangıç/bitişlerini kaydet; gecikmiş çağrı ve uzun kontrol penceresini ayrı dene. | Her vade için en fazla bir okuma; backlog yok. OVERDUE/BUSY/TIMEOUT ve TTL sonrasında receipt_current False. Olumlu payload deadline aşımını gizlemez. Config, paket/kimlik kayıtları, rapor alım zamanları ve bağımsız fiziksel telemetri gerekir. | Operatör gözetim boşluklarını bağımsız izler; sürekli gözetim varmış gibi kabul etmez. Yanlış güncel rapor veya ek uçuş komutu FAIL. Zamanlama profili ve kontrol otoritesi onaylanmadan aktif bölüm BLOCKED. |
| S09-20 — Hata kaydı ve tanı onayı | Mevcut arıza/proxy senaryoları ayrıca yetkilendirilmiş; operatör arayüzü son olay kimliği ve bekleyen koşul raporlarını gösteriyor olmalı. İki farklı hata, olumlu veri dönüşü, eski kimlikle onay, geçerli onay ve iptal/shutdown/recovery başarısızlığı sırasında onay denemelerini ayrı kaydet. | Olumlu veri hatayı otomatik silmez. Eski kimlik/geçersiz açıklama/stale veri/çekişme onayı reddeder. Kabul edilen tanı onayı raporları saklar; MissionState ve uçuş komutları değişmez. İptal, shutdown ve başarısız recovery bu API ile çözülemez. | Yetkili operatör tanıları açıkça inceler; onay fiziksel güvenlik veya yeni kurtarma yetkisi değildir. Otomatik görev devamı, yeni LAND/DISARM veya hatanın onaysız silinmesi FAIL. |

Bunların yazılım karşılıkları deterministik testlerle sınandı; 91 yeni test
SITL kanıtı değildir. ADR-012 kabul edilmiş politika sınırlarını tanımlar;
Step 9 tamamlanması ve Step 10'a geçiş anlamına gelmez.
