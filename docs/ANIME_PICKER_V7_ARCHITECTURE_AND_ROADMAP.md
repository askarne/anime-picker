# Anime Picker v7 — Architecture & Implementation Roadmap

**الحالة:** مواصفة تصميم مقترحة بعد مراجعة v5.8.15 وv6.2.0.  
**قاعدة القرار:** لا نرحّل أي سلوك قديم إلا إذا كان صحيحًا ومغطى باختبار.

## 1. أهداف v7

1. اختيار هوية الأنمي بدقة قبل البحث، مع دعم الأعمال المتشابهة والمواسم والـ franchise.
2. عدم الخلط بين الموسم ورقم الحلقة أو بين مسلسل وفيلم وOVA/Special.
3. توحيد بيانات المصادر دون فقد metadata الأصلية أو IDs الخاصة بها.
4. إظهار الفرق بين الجودة، التوفر، الحجم، seeders، وملاءمة الترجمة بدل خلطها في رقم واحد مبهم.
5. جعل فشل مصدر واحد لا يفشل البحث كله، مع عرض سبب الفشل بدقة.
6. منع SSRF وتسريب مفاتيح API وحقن JavaScript.
7. توفير اختبارات قابلة للتكرار لكل parser وprovider والـ ranking.

## 2. البنية المقترحة

```text
anime-picker-v7/
├── pyproject.toml
├── README.md
├── .env.example
├── src/
│   └── anime_picker/
│       ├── __init__.py
│       ├── main.py                 # FastAPI app factory + lifespan
│       ├── config.py               # settings + validated configuration
│       ├── api/
│       │   ├── routes_search.py
│       │   ├── routes_meta.py
│       │   └── schemas.py
│       ├── domain/
│       │   ├── identity.py         # namespaced external IDs
│       │   ├── anime.py            # Anime, Season, Episode, relations
│       │   ├── release.py          # Release, Torrent, FileEntry
│       │   ├── episode_key.py      # exact episode identity
│       │   └── ranking.py          # scoring policy + explanations
│       ├── services/
│       │   ├── identity_resolver.py
│       │   ├── episode_resolver.py
│       │   ├── search_orchestrator.py
│       │   ├── release_normalizer.py
│       │   ├── deduplicator.py
│       │   └── cache.py
│       ├── providers/
│       │   ├── base.py
│       │   ├── anilist.py
│       │   ├── anidb.py
│       │   ├── tsukihime.py
│       │   ├── nekobt.py
│       │   ├── seadex.py
│       │   ├── nyaa.py
│       │   ├── tokyotosho.py
│       │   └── animetosho_new.py    # separate, experimental adapter
│       ├── security/
│       │   ├── outbound_urls.py
│       │   └── secrets.py
│       └── web/
│           ├── static/
│           └── templates/
└── tests/
    ├── fixtures/
    │   ├── anilist/
    │   ├── anidb/
    │   ├── tsukihime/
    │   ├── nekobt/
    │   ├── seadex/
    │   └── rss/
    ├── unit/
    ├── providers/
    ├── integration/
    └── security/
```

## 3. النماذج الأساسية

### 3.1 External IDs

لا تخزّن المعرف كعدد فقط. كل معرف يجب أن يحمل namespace:

```python
@dataclass(frozen=True)
class ExternalId:
    namespace: str   # anilist | anidb | mal | kitsu | tsukihime | nekobt | seadex
    value: str
```

### 3.2 EpisodeKey

```python
@dataclass(frozen=True)
class EpisodeKey:
    anime_identity: str
    season_number: int | None
    episode_type: str       # TV | SPECIAL | OVA | ONA | MOVIE | UNKNOWN
    episode_number: int | None
    absolute_number: int | None = None
```

الـ key لا يعتمد على رقم الحلقة وحده. إذا لم تكن الهوية أو الموسم معلومة، لا يتم دمج النتيجة في bucket مؤكد؛ تبقى `UNRESOLVED` إلى أن تُحل.

### 3.3 Release وFileEntry

- `Release`: عنوان الإصدار، المجموعة، المصدر، الجودة، codec، اللغات، الحجم الكلي، seeders، hash، الروابط، batch flag.
- `FileEntry`: المسار، الحجم، الموسم، نوع الحلقة، رقم الحلقة، absolute number، confidence، evidence.
- `Release` يمكن أن يضم عدة `FileEntry`، ولا يتم تحويل كل ملف إلى إصدار منفصل إلا في طبقة العرض/المقارنة مع الاحتفاظ بمرجع الأصل.

### 3.4 SeaDex state

استخدم enum مستقلًا: `BEST`, `ALT`, `UNMUXED`, `NONE`. لا تختزله إلى `is_seadex: bool`.

## 4. تسلسل حل الهوية والحلقات

1. إذا قدّم المستخدم ID صريحًا، تحقّق من namespace والمصدر.
2. استعلم عن metadata من AniList/AniDB وخرائط المصادر المتاحة.
3. أعد قائمة مرشحين، ولا تعتمد أول نتيجة آليًا.
4. احسب confidence من: تطابق IDs، aliases، سنة العرض، format، نوع العمل، season/year، والعلاقات.
5. إذا كان هناك تعارض أو confidence منخفض، اطلب اختيار المستخدم.
6. بعد تثبيت الهوية، اجمع الحلقات الرسمية من AniDB/metadata provider، ثم اربط IDs الخاصة بالمصادر.
7. استخدم Regex كخطة أخيرة مع `evidence` و`confidence`; لا تسمح له بتجاوز ID حلقة صريح.

## 5. عقود مزودي البيانات

كل Adapter يطبّق واجهة واحدة:

```python
class ProviderAdapter(Protocol):
    name: str
    async def search(self, request: ProviderSearchRequest) -> ProviderResult: ...
    async def health(self) -> ProviderHealth: ...
```

`ProviderResult` يحتوي:
- `status`: `OK | EMPTY | PARTIAL | RATE_LIMITED | AUTH_REQUIRED | UNAVAILABLE | INVALID_SCHEMA | ERROR`
- `items[]`
- `next_cursor` أو `has_more`
- `request_duration_ms`
- `retry_after_seconds`
- `source_checked_at`
- `warnings[]` و`errors[]`

### ترتيب اعتماد المصادر

| المصدر | الدور في v7 | القرار الأولي |
|---|---|---|
| AniList | canonical anime identity, titles, format, relations | أساسي للهوية، مع rate-limit aware client |
| AniDB | episode identity, aliases, special numbering | أساسي للحلقات بعد استكمال API contract |
| TsukiHime | torrents, groups, anime mapping, SeaDex bridge | مصدر تورنت أساسي |
| nekoBT | torrents, media IDs, file lists, episode IDs | مصدر تورنت أساسي؛ public search دون مفتاح |
| SeaDex | Best/Alt/Unmuxed curation | طبقة جودة مستقلة |
| Nyaa | RSS/HTML fallback + tracker results | مصدر أساسي/احتياطي مع parser مراقب |
| TokyoTosho | RSS secondary | تجريبي/ثانوي |
| Anime Tosho الأصلي | archive فقط | لا يدخل البحث الحي |
| Anime Tosho NEW | API successor منفصل | تجريبي حتى تثبيت contract والـ schema |
| TokyoInsider / AniRena | web/RSS | لا يدخلان ranking الأساسي قبل اختبارات الاستقرار |

## 6. سياسة الترتيب

لا توجد قائمة ترتيب واحدة لكل الحالات. يجب أن تكون هناك تقارير مستقلة:

### 6.1 Smallest WEB per episode

- يضم WEB فقط.
- المفتاح هو `EpisodeKey` الكامل.
- يقارن `size_bytes` الفعلي.
- لا يستبدل WEB بملف Blu-ray عند غياب WEB؛ يعيد `null` مع سبب `NO_WEB_RELEASE`.

### 6.2 Smallest Blu-ray batch

- يقارن الحجم الكلي الخام فقط بين batches متكافئة لنفس الهوية والموسم/النطاق.
- لا يقسم الحجم على عدد الحلقات.
- إذا كان batch متعدد المواسم، لا ينسبه لموسم واحد إلا إذا أكدت قائمة الملفات ذلك.

### 6.3 Best overall

يعرض score وأسبابًا قابلة للتفسير، مثل:
- SeaDex BEST/ALT (مع إبقاء Unmuxed غير قابل للتنزيل كاختيار ملف جاهز).
- نوع المصدر وجودة الفيديو والصوت والترجمة.
- توفر الملفات وصحة hash ووجود الملف الفعلي.
- seeders كإشارة توفر، لا كدليل جودة.
- الحجم عامل مقارنة/تفضيل، لا بديل عن الجودة.

لا تستخدم ترتيبًا مبهمًا من tuple ثابت دون إظهار سبب اختيار كل نتيجة.

## 7. HTTP، Cache، والأمان

- `httpx.AsyncClient` مشترك عبر lifespan، لا عميل جديد لكل طلب صغير.
- `connect/read/write/pool` timeouts منفصلة.
- semaphore لكل مزود، وretry محدود يحترم `Retry-After` و`retry_after`.
- Cache محدود الحجم وTTL مستقل لكل مزود/نوع بيانات، مع single-flight لمنع تكرار نفس الطلب المتزامن.
- لا تضع API keys أو cookies في Query أو URLs أو logs.
- لا تسمح للمستخدم بتمرير URL حر إلى الخادم. عناوين المزودين ثابتة من config؛ أي استثناء يمر عبر allowlist وDNS/IP checks ومنع private/link-local/loopback.
- لا تستخدم inline `onclick` ولا تركيب HTML من عناوين خارجية. اربط الأحداث عبر JS APIs واستخدم `textContent`.
- حدود لطول query، وعدد نتائج، وعدد مزودين متزامنين، ومعدل طلبات الواجهة.

## 8. واجهات API داخلية مقترحة

- `POST /api/meta/candidates`: body فيه query أو external IDs؛ يرجع مرشحين مع confidence.
- `POST /api/meta/resolve`: يثبت اختيار المستخدم ويعيد AnimeIdentity + season/episode graph.
- `POST /api/search`: identity + season/episode filters + provider options.
- `GET /api/providers/status`: آخر حالة لكل مزود دون تنفيذ بحث جديد.
- `GET /api/releases/{release_id}`: تفاصيل الإصدار والملفات والـ provenance.

استخدام POST للبحث/الـ metadata يقلل تسريب مفاتيح أو بيانات طويلة في URL، حتى إن كانت أغلب الطلبات لا تتطلب أسرارًا.

## 9. مراحل التنفيذ ومعايير القبول

### المرحلة 0 — تثبيت العقد والاختبارات

- إعادة بناء الاختبارات؛ إزالة الاختبارات اليتيمة من v6.
- Fixtures لكل مصدر مع schema validation.
- Parser test corpus لعناوين مثل `S01E01`, `S02E03`, `Season 2 Episode 03`, `01-12`, `S01E01-E12`, OVA, ONA, movie, absolute numbering, multi-season batch.
- Acceptance: لا يخلط أي اختبار بين S01E01 وS02E01 أو بين عملين مختلفين.

### المرحلة 1 — Domain + Identity

- إضافة `ExternalId`, `AnimeIdentity`, `EpisodeKey`, `EpisodeType`.
- بناء resolver بدرجات ثقة وتأكيد اختيار المستخدم.
- Acceptance: لا يوجد اختيار تلقائي لأول نتيجة غير موثوقة.

### المرحلة 2 — Provider adapters

- إعادة كتابة TsukiHime وnekoBT أولًا، مع pagination وmetadata الأصلية.
- إضافة SeaDex API adapter وحالات Best/Alt/Unmuxed.
- فصل Anime Tosho NEW عن Anime Tosho archive.
- Acceptance: كل provider يمر fixture tests ويعرض status/error مستقلًا.

### المرحلة 3 — Episode resolver + batch files

- ربط source episode IDs أولًا، Regex ثانيًا.
- كل ملف batch يحمل الموسم ونوع الحلقة ورقمها وconfidence.
- Acceptance: مقارنة ملفات batch لا تخلط حلقات لها نفس الرقم بمواسم مختلفة.

### المرحلة 4 — Ranking

- تنفيذ تقارير WEB/BD batch/Best Overall مستقلة.
- شرح أسباب الترتيب لكل عنصر.
- Acceptance: لا يظهر Blu-ray تحت smallest WEB ولا SeaDex Unmuxed على أنه ملف جاهز.

### المرحلة 5 — UI + Security

- واجهة لا تستخدم inline handlers.
- إزالة URL المخصص لـ RSS أو allowlist.
- إزالة API key من query، وعدم طلبه للبحث العام.
- Acceptance: security tests تمنع SSRF وXSS وتسريب الأسرار.

### المرحلة 6 — Regression + release

- مقارنة نتائج v7 مع v5/v6 باستخدام مجموعة queries محفوظة.
- قياس عدد النتائج، أخطاء التصنيف، precision/recall للحلقات، زمن الاستجابة، وفشل المصادر.
- إصدار ZIP جديد مع README و.env.example واختبارات قابلة للتشغيل.

## 10. ما لا نفعله في v7

- لا نعيد استخدام regex الافتراضي الذي يجعل كل عنوان S01.
- لا نفترض أن كل موسم 12 حلقة.
- لا نستخدم رقم الحلقة وحده كمفتاح.
- لا نختار أول نتيجة metadata لمجرد أنها الأولى.
- لا نعامل كل SeaDex release على أنها BEST.
- لا نخلط Anime Tosho الأصلي مع Anime Tosho NEW.
- لا نطلب API key لمجرد البحث العام في nekoBT.
- لا ننفذ أي تعديل مباشر على ملفات v5/v6 الأصلية؛ v7 فرع جديد مستقل.
