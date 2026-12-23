# Step 9 / Step 13 — Local Technical Decisions

> Publication copy: historical development context is retained; local audit paths/attachments are omitted. Current PR-tree validation: [publication evidence](publication/step13-validation.json). Operational flight was not tested.


22.12.2026. Bu kayıt mühendislik uygulama kararlarını açıklar; yeni Accepted ADR,
flight-policy approval veya requirements statü değişikliği değildir. ADR-012'nin
observation/reporting ve operator authority sınırları aynen geçerlidir.

| Yerel kayıt | Uygulanan tercih | Gerekçe / alternatif / sınır |
|---|---|---|
| S9B-T01 | Saf telemetry.observation_validation helper | Counter/time/snapshot tutarlılığı Supervisor, Coordinator, ExecutionReview ve yeni arrival adapter'ında DRY kullanılır; mode/armed için yalnız known-shape seçeneği var, flight policy yok |
| S9B-T02 | Yeni cross-module integration paketi | Autonomy'nin landing_interfaces'a bağımlı olmama mimari kuralı korunur; mevcut ClockDomain/ReferenceFrame kullanılabilir; mevcut testi gevşetme veya duplicate clock/frame modeli seçilmedi |
| S9B-T03 | Numeric RouteSnapshot + caller baseline | Tuğçe-owned API'ler tüketilir; algoritma kopyalanmaz; mutable Waypoint referansı sonuçta tutulmaz; atomic route versioning iddiası yok |
| S9B-T04 | Explicit budgets/provenance/deadline + nullable proximity | Unknown evidence false success olmaz; timeout/default flight policy uydurulmaz; proximity tek başına stable arrival/completion değildir |
| S9B-T05 | Existing live lifecycle API'lerini koruma | Sadece monitoring report acceptance güçlendi; start guard, preparation/stop/recovery politikaları ve MissionManager değişmedi; active engine veya yeni state machine yok |
| S9B-T06 | Mock-only Step 13 fixture | Bir gerçek cooperative Coordinator/Supervisor, tek fake observation source ve shared ownership; data-only Step 11/12 birlikte sınanır; yeni prod orchestration framework gereksiz |

Clean Code/SoC: validation, mutable route capture, data assessment ve canlı control
ayrı kalır. SOLID: yeni katman mevcut veri/API sınırlarını tüketir, navigation
implementation'ını değiştirmez. KISS/YAGNI: scheduler/event-history/waypoint cursor,
provider discovery veya fallback eklenmez. Type hints ve immutable outputs korunur.
Hatalı input açık type/value hatası veya structured blocker üretir; beklenmeyen
hatalar healthy olarak yutulmaz. Yeni runtime dependency yoktur.

Observation validation, fixed-size lifecycle ve selected-target proximity O(1)
zaman/alan kullanır. W waypoint için snapshot/route revalidation O(W) zaman ve
O(W) geçici alan kullanır; üyelik üç kez sabit sayıda dolaşılsa da asymptotic
bound değişmez. Gerçek transport/sensor latency veya throughput ölçülmedi;
performance garantisi veya operasyon eşiği verilmedi.

İlk integration koşusu yeni adapter'ın autonomy → landing_interfaces bağımlılığını
mevcut mimari testle yakaladı; adapter integration katmanına taşındı. Eski test
korundu. İlk Ruff test-helper dict stil uyarısı ve mypy invalid-input fixture
annotation sorunu düzeltildi; son kalite ve regression çıktıları evidence'dadır.
