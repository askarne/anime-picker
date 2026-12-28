# ANIME PICKER — COMPLETE TECHNICAL DOCUMENTATION

Snapshot: 2026-12-27


---

# Anime Picker — Complete Technical Reference
**Edition:** 1.0 · **Research snapshot:** 2026-12-27 · **Language:** Arabic with original API identifiers in English

هذه الحزمة مرجع هندسي موسّع لمطوري Anime Picker. وهي ليست نسخة حرفية من مواقع الوثائق؛ بل توثيق مستقل بصياغة جديدة يستند إلى الصفحات العامة المشار إليها في كل ملف. لا تُعامل الأمثلة أو الاستنتاجات على أنها ضمان لتوافر الخدمة لحظيًا.

## المحتويات
- `00_MASTER_INDEX.md` — الفهرس، خريطة الاعتماد، سياسة الثقة والتحديث.
- `sources/01_tsukihime.md` — API موحّد للبحث والتورنتات والأنمي والحلقات والمجموعات وSeaDex.
- `sources/02_nekobt.md` — JSON API، المصادقة، البحث، الملفات، القيود.
- `sources/03_seadex.md` — معايير Best/Alt وPocketBase REST API.
- `sources/04_anilist.md` — GraphQL، البحث والهوية والعلاقات والحدود.
- `sources/05_anidb.md` — دور AniDB، HTTP/UDP وقيود التكامل.
- `sources/06_animetosho.md` — RSS/JSON ومرحلة الإيقاف.
- `sources/07_tokyotosho.md` — RSS/HTML واعتبارات المحول.
- `sources/08_tokyoinsider.md` — الموقع وأداة Tokyo Downloader وحالة الاعتمادية.
- `sources/09_anirena.md` — البحث وRSS وAPI account-bound.
- `sources/10_aniworks.md` — Mapping Standard ومعرّفات الأنمي.
- `sources/11_jikan_mal_kitsu.md` — واجهات MAL/Jikan/Kitsu.
- `sources/12_anisearch_and_other.md` — AniSearch وواجهات إضافية غير مكتملة التوثيق.
- `schemas-and-design/normalization.md` — نموذج بيانات موحد مقترح.
- `schemas-and-design/ranking-and-episodes.md` — قواعد الموسم/الحلقة والتقييم.
- `schemas-and-design/python-integration.md` — أنماط تكامل Python، retries، cache، security.
- `SOURCE_REGISTER.md` — سجل الروابط وملاحظات الوصول.

## طريقة قراءة العلامات
- **موثق رسميًا:** ظهر في وثائق المصدر العامة التي أمكن الوصول إليها.
- **موثق جزئيًا:** توجد معلومات موثوقة لكن تفاصيل المخطط أو كل المعاملات غير متاحة في الصفحة التي تمت مراجعتها.
- **غير متحقق:** الرابط مدرج كمصدر محتمل، لكن لم تتوفر مواصفات كافية؛ لا تنفذ اعتمادًا على التخمين.
- **توصية هندسية:** تصميم مقترح لـ Anime Picker، وليس سلوكًا يضمنه المصدر.

## تنبيه تشغيلي
الواجهات العامة تتغير. افحص `OpenAPI` أو `GraphQL schema` أو مستند المصدر قبل إصدار كل نسخة. احفظ في التطبيق `source_checked_at`, `provider_status`, و`schema_version`. لا تضع مفاتيح API أو cookies في ملفات المشروع أو السجلات. احترم شروط الخدمة وحقوق النشر وقوانين بلدك؛ هذه الوثائق لا تمنح إذنًا لتوزيع محتوى محمي.

## البدء
1. اقرأ `00_MASTER_INDEX.md`.
2. اقرأ ملفات المزودين قبل كتابة Adapter.
3. طبّق النموذج الموحد في `normalization.md`.
4. طبّق اختبارات الموسم/الحلقة في `ranking-and-episodes.md`.
5. لا تجعل مصدرًا واحدًا مرجع الحقيقة الوحيد للهوية أو الجودة.


---

# Master Index — Anime Picker

## 1. هندسة الاعتماد المقترحة
قسّم النظام إلى طبقات مستقلة:
1. **Identity resolution:** AniList أساسًا، ثم AniDB/MAL/Kitsu/AniSearch كمرجع بديل.
2. **Release metadata:** TsukiHime وnekoBT وSeaDex ومصادر RSS.
3. **Provider adapters:** Adapter لكل مصدر مع schema خاص به.
4. **Normalization:** تحويل كل النتائج إلى `Anime`, `Episode`, `Release`, `File`, `Group`.
5. **Episode resolver:** حل الموسم/الحلقة/النطاق/الحزم دون افتراض أن رقم الحلقة فريد عالميًا.
6. **Ranking:** تصنيف الجودة، اللغة، اكتمال الملفات، التوفر، الحجم، ثم تفضيلات المستخدم.
7. **Cache/observability:** TTL منفصل لكل مصدر، metrics، وأسباب الفشل.

## 2. مصفوفة المصدر والاستخدام
| المصدر | النوع | أفضل استخدام | المصادقة | الثقة |
|---|---|---|---|---|
| TsukiHime | REST JSON + RSS/Torznab | فهرس موحد للتورنتات والأنمي والمجموعات | القراءة بلا مفتاح حسب الوثائق | مرتفعة للحقول المنشورة |
| nekoBT | REST JSON | نتائج tracker وبيانات الوسائط والملفات | معظم المسارات تتطلب ssid API key | مرتفعة بعد التحقق |
| SeaDex | PocketBase REST + RSS | مرجع جودة Best/Alt وبيانات المجموعات | عام | مرتفعة لمعيار التحرير، لا للتوفر اللحظي |
| AniList | GraphQL | الهوية، الأسماء، المواسم، العلاقات، عدد الحلقات | غالبًا قراءة عامة؛ OAuth للوظائف الخاصة | مرتفعة |
| AniDB | HTTP/UDP ومجتمع metadata | aliases، episode numbering، relations | بحسب الواجهة | مرتفعة لكن التكامل أعقد |
| AnimeTosho | RSS/JSON/exports | مصدر أرشيفي ومرآة بيانات | لا API key | متراجع: توقف إضافة الجديد معلن |
| TokyoTosho | RSS/HTML | مصدر تكميلي | حسب الوصول | متوسطة/غير مكتملة |
| TokyoInsider | HTML/download pages | مصدر روابط ويب فقط إذا كان الوصول مسموحًا | لا مواصفة API عامة مؤكدة | منخفضة/هش |
| AniRena | RSS + API | مصدر tracker إضافي | API يتطلب حسابًا وفق الدليل | متوسطة |
| Aniworks | mapping files + standard | ربط معرفات مواقع الأنمي بمعرف Aniworks | لا مفتاح وفق المواصفة | مرتفعة للـ mapping |
| MAL/Jikan/Kitsu | REST | cross-reference وبيانات تكميلية | متغير | حسب الواجهة |

## 3. سياسة هوية الأنمي
- لا تساوِ بين `AniList ID`, `MAL ID`, `AniDB ID`, `Kitsu ID`, `SeaDex alID`, `TsukiHime anime_id`, `nekoBT media_id`.
- خزّن كل معرف مع `namespace` و`value`، وليس كعدد عارٍ.
- لا تعتمد مطابقة الاسم وحدها. استخدم: معرف خارجي، نوع العمل، سنة/موسم، format، aliases، relations، وعدد الحلقات كقرائن.
- عندما يعيد المصدر أكثر من مرشح، أعد `confidence` وأسباب المطابقة، واطلب اختيار المستخدم عند تعارض قوي.

## 4. ترتيب الثقة
1. معرف خارجي صريح مطابق.
2. معرف داخلي موثق عبر mapping رسمي.
3. تطابق الاسم الأصلي/البديل مع السنة والنوع.
4. تشابه الاسم فقط — لا يُقبل تلقائيًا.

## 5. صفحات المصدر الأساسية
كل ملف في `sources/` يضم روابط مباشرة وملاحظات تشغيلية. راجع `SOURCE_REGISTER.md` لسجل الوصول.


---

# TsukiHime API — مرجع تكامل

**الحالة:** موثق رسميًا من صفحة API Docs الحية، التي تصف beta-api 2.0.0.  
**Base URL:** `https://api.tsukihime.org`  
**Prefix:** `/v1`  
**Auth:** عمليات القراءة لا تحتاج مفتاحًا حسب صفحة البدء.  
**الحد المعلن:** نحو 200 طلب/دقيقة لكل IP؛ عند 429 احترم `Retry-After`.

## 1. شكل الاستجابة العام
قوائم النتائج تستخدم envelope:
```json
{"total":123,"start":0,"limit":50,"error":false,"results":[]}
```
استخدم `limit` حتى 100 و`offset` للصفحات. لا تفترض أن قيمة `limit` المعادة تطابق دائمًا ما طلبته؛ اقرأ metadata من الاستجابة.

## 2. حالات ومصادر التورنت
حالات التورنت: `unprocessed`, `processing`, `completed`, `skipped`, `error`.  
مصدر الإدخال: `0=other`, `1=Nyaa`, `2=Sukebei`, `3=NekoBT`.  
المعرفات التي تبلغ `1,000,000,000` أو أكثر قد تكون imports قديمة من AnimeTosho؛ افحص `animetosho: true` ولا تفترض أن الملفات تحت المسار الاعتيادي.

## 3. Endpoints الموثقة
كل المسارات التالية تحت `https://api.tsukihime.org`.

### Torrents
| Method | Path | الوظيفة |
|---|---|---|
| GET | `/v1/torrents` | قائمة أحدث الإصدارات مع فلاتر وترقيم |
| GET | `/v1/torrents/{torrent_id}` | تفاصيل إصدار واحد، الأنمي، المجموعة، الملفات وإحصاءات tracker |
| GET | `/v1/torrents/btih/{btih}` | بحث بالـ info hash |
| GET | `/v1/torrents/nyaa/{eid}` | lookup بمعرف Nyaa |
| GET | `/v1/torrents/nekobt/{eid}` | lookup بمعرف nekoBT |
| GET | `/v1/torrents/tt/{eid}` | lookup بمعرف TokyoTosho |
| GET | `/v1/torrents/sukebei/{eid}` | lookup بمعرف Sukebei |
| GET | `/v1/torrents/{tid}/file/{fid}` | ملف تابع لإصدار |

معاملات `/v1/torrents`:
- `limit`: integer، افتراضي 50، من 1 إلى 100.
- `offset`: integer، افتراضي 0، حد أدنى 0.
- `state`, `main_source`, `is_adult`, `has_nzb`, `category`, `anime_id`, `group_id`, `audiolang`, `sublang`.
- `sort_by`: أحد `source_date`, `added_date`, `totalsize`؛ الافتراضي `source_date`.
- `order`: `asc` أو `desc`؛ الافتراضي `desc`.

### Search
`GET /v1/search/torrents`
- `q` مطلوب، نص لا يقل عن حرفين.
- `limit`: افتراضي 50، 1–100.
- `offset`: افتراضي 0.
- فلاتر اختيارية: `audiolang`, `sublang`, `anime_id`, `group_id`, `category`.
- صيغة البحث تدعم OR باستخدام `|`، واستبعاد كلمة ببادئة `-`، والعبارات الدقيقة بين علامتي اقتباس.
مثال:
```http
GET /v1/search/torrents?q=Frieren&limit=50&offset=0&audiolang=ja&sublang=en
```

### Anime, Episodes, Groups, Feeds
الوثائق تعرض هذه المسارات:
- `/v1/schedule`
- `/v1/seadex`
- `/v1/seadex/{anilist}`
- `/v1/animes`
- `/v1/animes/{anime_id}`
- `/v1/animes/mal/{mid}`
- `/v1/animes/anilist/{aid}`
- `/v1/animes/anidb/{aid}`
- `/v1/animes/{aid}/groups`
- `/v1/animes/{aid}/episodes`
- `/v1/animes/{aid}/episodes/{ep}`
- `/v1/groups`
- `/v1/groups/{gid}`
- `/v1/groups/{gid}/animes/{aid}`
- `/v1/groups/{gid}/series`

تفاصيل معاملات كل مسار تُقرأ من OpenAPI/Redoc الحي؛ لا تُخمن query parameters غير المعروضة هنا. قائمة المجموعات تدعم `limit`, `offset`, `include_all`, `q`, و`sort` وفق قسم Groups؛ خيارات sort: `count_desc`, `alpha_asc`, `alpha_desc`.

### System and feed endpoints
- `/healthz`, `/metrics`, `/v1/stats`
- `/feed/rss2`, `/feed`, `/feed/atom`
- `/znab/torznab`, `/znab`
- `/v1/sitemap/meta`, `/v1/sitemap/torrents`, `/v1/sitemap/animes`, `/v1/sitemap/groups`

RSS2 يقبل مرشحات تشمل `q`, `limit`, `anime_id`, `group_id`, `category`, `audiolang`, `sublang`, `only_tor`, `magnet_only`, `only_nzb` حسب Redoc.

## 4. أخطاء وتشغيل
- 429: خفّض المعدل، احترم `Retry-After`، أضف jitter.
- 422: غالبًا خطأ تحقق في معاملات المسار/الاستعلام؛ لا تعاود الطلب نفسه دون تعديل.
- استخدم `Cache-Control` حيث يرسله الخادم، وETag/conditional requests إن توفرت.
- لا تكرر طلب التفاصيل لكل عنصر إذا كانت القائمة تحتوي الحقول المطلوبة.

## 5. مثال Python
```python
import requests

BASE = "https://api.tsukihime.org/v1"

def search_torrents(query, limit=50, offset=0):
    r = requests.get(
        f"{BASE}/search/torrents",
        params={"q": query, "limit": min(limit, 100), "offset": offset},
        timeout=(5, 20),
    )
    if r.status_code == 429:
        raise RuntimeError(f"rate limited; retry after {r.headers.get('Retry-After')}")
    r.raise_for_status()
    payload = r.json()
    if payload.get("error"):
        raise RuntimeError(payload)
    return payload.get("results", [])
```

## 6. توصيات Anime Picker
- استخدم `anime_id` و`group_id` بعد ربطهما بهوية موثوقة، لا تستنتجهما من رقم AniList.
- احفظ `source_id` و`upstream_id` و`info_hash` منفصلة.
- افصل الملفات عن torrent-level metadata؛ إصدار batch قد يضم حلقات متعددة.
- لا تعامل `completed` كدليل جودة أو سلامة الملف.
- استعمل `/v1/seadex/{anilist}` كاختصار محتمل إلى بيانات SeaDex، لكن تحقق من مخطط الاستجابة الفعلي قبل الاعتماد عليه.

**المصدر:** https://tsukihime.org/api-docs و https://api.tsukihime.org/redoc


---

# nekoBT JSON API — مرجع تكامل

**Base URL:** `https://nekobt.to/api/v1`  
**الوثيقة:** https://wiki.nekobt.to/technical-details/json/  
**الحالة:** وثيقة رسمية مفصلة، لكن بعض خصائص endpoints قد تتغير مع open-beta.

## 1. المصادقة
معظم endpoints تتطلب API key. ترسل القيمة في Cookie:
```http
Cookie: ssid=<API_KEY>
```
بعض العمليات معلنة `Auth Optional`. لا تضع المفتاح في query string إلا عند دعم endpoint لذلك صراحة؛ توثيق تنزيل torrent يذكر بديل `apikey` في query. فضّل cookie/secret store لتجنب تسرب المفتاح في logs وURLs.

401 JSON مثال:
```json
{"error":true,"message":"Unauthorized."}
```

## 2. التحقق من المدخلات
الخادم يتحقق من payloads باستخدام schema. عند invalid input يرجع 400 مع `message` و`validate_errors[]`، وكل خطأ يتضمن عادة `instancePath`, `schemaPath`, `keyword`, `params`, `message`.
مثال تشخيصي: `limit` أكبر من 100 أو `offset` سالب. لا تحول هذه الأخطاء إلى نتائج فارغة؛ سجّلها كـ `provider_error`.

## 3. Rate limits
الأرقام الدقيقة غير منشورة. عند تجاوز حد API يرجع 429 JSON مع `retry_after` بالثواني. وقد يفرض Cloudflare حدًا منفصلًا يعيد 429 HTML مع `Retry-After` header. لذلك:
- تعامل مع 429 JSON وHTML.
- استخدم `retry_after` أولًا، ثم `Retry-After`.
- لا تعمل retry سريعًا بلا backoff.
- اجعل concurrency منخفضًا وقابلًا للضبط.

## 4. Endpoints الموثقة في الصفحة
### Announcements
`GET /announcements` — Auth Optional. يعيد `data[]`، وتتضمن الأمثلة `start_time`, `end_time` (milliseconds Unix)، `message`, `link`, `new_tab`, `color`, `dismissible`.

### Group
`GET /groups/{group_id}` — Auth Optional. بيانات المجموعة قد تتضمن:
- `id`, `name`, `display_name`, `tag`, `display_tag`
- `tagline`, `description`, `anonymous`, `open`, `manual_uploads`, `nyaa_import_enabled`
- `members[]`، والأدوار `leader/admin/regular`
- `relations.parents[]`, `relations.children[]`
- `media_ids[]`, `stats`
لا تفترض أن حقول الدعوات الخاصة متاحة؛ بعض الحقول تظهر فقط للقائد/المشرف.

### Group media
`GET /groups/{group_id}/media` — Auth Optional. يربط المجموعة بالأعمال التي شاركت فيها. البيانات تشمل `episodes[]`, `torrents[]`, `groups[]`, و`media`. أمثلة الحلقات تتضمن `id`, `season`, `episode`, `absolute`, `tvdbId`, `title`. هذا مفيد لربط أعمال المجموعة بالحلقات دون استخراج الرقم من اسم الملف فقط.

### Torrent details
`GET /torrents/{torrent_id}` — Auth Optional. يعيد بيانات الإصدار، بما فيها أمثلة الحقول:
`id`, `uploaded_at` (milliseconds Unix), `title`, `auto_title`, `description` (Markdown أو null), `mediainfo`, `category`, `deleted`, `hidden`, `otl`, `hardsub`, `batch`, `level`, `mtl`, `filesize`, `media_id`, `media_episode_ids`, `anilist_id`, `anilist_ids`.
`anilist_id` قد يكون null إذا امتد الإصدار على عدة أعمال أو لم يوجد ربط؛ `anilist_ids` قائمة قد تكون فارغة. لا تختزلها إلى معرف واحد.

### Search torrents
`GET /torrents/search` — Auth Optional.
معاملات ظاهرة في الصفحة:
- `query`: عبارة البحث عن عنوان العمل.
- `limit`: افتراضي 50، من 1 إلى 100.
- `offset`: افتراضي 0.
قد يحلل النظام query إلى hints:
- codec مثل `HEVC` قد يفعّل فلتر codec.
- عنوان معروف قد يظهر ضمن `recommended_media` أو `similar_media`.
- `s01` مع `media_id` قد يضيف فلتر season 1.
- سلسلة hex بطول 40 قد تعامل كـ info hash وتظهر مطابقة في `infohash_match`.
هذه hints مساعدة وليست عقدًا ثابتًا؛ احتفظ بالبحث الخام والمرشحات الصريحة منفصلين.

### Bulk torrent download
`GET /torrents/bulk/download` و`PATCH /torrents/bulk/download` — Auth Optional حسب الوثيقة.
- `ids`: قائمة مفصولة بفواصل.
- `public`: boolean؛ الافتراضي false.
- الحد الأقصى 500 torrent في الطلب.
- PATCH مع JSON body أفضل للطلبات الكبيرة لتجنب URL length.
- عند المصادقة قد تُنشأ ملفات خاصة تتضمن passkey المستخدم في announce URL؛ `public=true` يطلب ملفات بلا torrent key.
تعامل مع ملفات torrent كبيانات حساسة ولا تكشف passkey.

## 5. نموذج الأخطاء
| HTTP | الشكل | الإجراء |
|---|---|---|
| 400 | JSON مع `validate_errors` | أصلح المدخلات |
| 401 | JSON Unauthorized | تحقق من ssid/API key |
| 429 | JSON `retry_after` أو HTML `Retry-After` | backoff واحترام الزمن |
| 5xx | قد يكون خطأ خادم أو edge | retry محدود مع jitter |

## 6. نمط Python
```python
import requests

def nekobt_get(path, api_key, params=None):
    r = requests.get(
        "https://nekobt.to/api/v1/" + path.lstrip("/"),
        params=params,
        cookies={"ssid": api_key},
        timeout=(5, 25),
    )
    if r.status_code == 429:
        retry = r.headers.get("Retry-After")
        try:
            retry = r.json().get("retry_after", retry)
        except ValueError:
            pass
        raise RuntimeError(f"nekoBT throttled; retry_after={retry}")
    r.raise_for_status()
    return r.json()
```

## 7. توصيات
- احتفظ `media_episode_ids` كقائمة؛ لا تفترض أن كل torrent حلقة واحدة.
- `batch=true` إشارة مهمة لتجميع الحلقات.
- ميّز `media_id` عن AniList IDs؛ مثال الوثيقة يستخدم IDs داخلية من نوع `s1234`.
- لا تعتبر `description` مصدرًا موثوقًا للبيانات البنيوية؛ استخدم حقول metadata الصريحة.


---

# SeaDex — جودة الإصدارات وREST API

**About:** https://seadex.moe/about/  
**API root:** `https://seadex.moe/api/collections`  
**الحالة:** الصفحة العامة تشرح معيار التحرير ونقاط API؛ تفاصيل الفلاتر تعتمد على PocketBase.

## 1. ما الذي يمثله SeaDex؟
SeaDex فهرس للإصدارات ذات الجودة العالية؛ لا يستضيف ولا يوزع التورنتات. يوفر أسماء الإصدارات والبيانات الوصفية. لذلك هو **مصدر تقييم/اختيار** وليس مصدر تنزيل أو ضمان توافر.

## 2. معيار Best وAlt
### Best
- يختار أفضل مصدر فيديو بحسب مقارنات الصورة.
- يختار أفضل ترجمة بحسب script/typesetting/timing وغيرها من عناصر الجودة.
- حجم الملف ليس عاملًا في اختيار Best.
- قد يكون الاختيار النظري غير موجود كملف muxed؛ حينها يظهر كـ `Unmuxed`، أي قد يتطلب دمج أفضل مصادر الفيديو والترجمة.

### Alt
- فيديو بجودة جيدة مع أفضل ترجمة ممكنة.
- الحجم والتوفر يدخلان في القرار.

لا تحوّل Best/Alt إلى score رقمي ثابت من عندك. خزّن التصنيف كما ورد من المصدر مع provenance.

## 3. نطاق التغطية
SeaDex يركز على الأعمال المكتملة. الأعمال التي ما زالت تعرض أو غير موجودة في الفهرس قد لا تظهر. عدم وجود entry لا يعني أن العمل لا يملك إصدارًا جيدًا.

## 4. Collections العامة
تذكر صفحة About هذه المسارات:
- `/api/collections/entries/records`
- `/api/collections/torrents/records`
- `/api/collections/releaseGroups/records`

هذه صيغة PocketBase REST. اسم collection يتبع المورد (`entries`, `torrents`, `releaseGroups`) و`records` يعيد سجلاتها.

## 5. PocketBase query pattern
مثال رسمي باستخدام SDK:
```javascript
import PocketBase from 'pocketbase'
const pb = new PocketBase('https://seadex.moe/')
const entries = await pb.collection('entries').getList(1, 50, {
  filter: 'alID=1'
})
```
المبدأ:
- `page` و`perPage` للترقيم عبر SDK.
- `filter` تعبير PocketBase.
- يمكن استعمال `sort`, `fields`, `expand` بحسب PocketBase والـ collection.
- لا تفترض أن أسماء الحقول في المثال العام تمثل كل schema؛ افحص records أو OpenAPI/schema الحالية قبل كتابة query نهائي.

## 6. حالات استخدام مذكورة
- إيجاد entries التي لديها theoretical releases غير muxed.
- entries بلا comparisons.
- entries المكتملة.
- entries التي تملك روابط Nyaa فقط دون PT.
- جلب entry حسب AniList ID.
- ربط AniList ID من اسم ملف تورنت.
- العثور على torrents بحسب مجموعة ملفات/أحجام/أسماء.
- إصدارات مجموعة معينة المعلّمة Best.
- RSS للـ torrents مع query parameters مشابهة لتدفق JSON.

## 7. تكامل Anime Picker
أنشئ adapter مستقل:
- lookup entry باستخدام AniList ID إن أمكن.
- خزّن `slot` (Best/Alt/Unmuxed) و`release_group` و`source_links` و`file_manifest` و`comparison_state` إن كانت موجودة.
- افصل تقييم SeaDex عن تقييمك المحلي.
- عند `Unmuxed` لا تعرضه كملف جاهز للتنزيل.
- لا تجعل غياب SeaDex يخفض ترتيب إصدار عادي تلقائيًا؛ الغياب ليس تقييمًا سلبيًا.

## 8. حدود
الصفحة لا تضع في شرحها المختصر مخطط JSON كاملًا لكل collection. استخرج schema الحي من PocketBase أو افحص records قبل تثبيت أسماء الحقول. لا تخترع أسماء مثل `alID` خارج المواضع التي توثقها الأمثلة.


---

# AniList GraphQL API

**Docs:** https://docs.anilist.co/  
**GraphQL endpoint:** `https://graphql.anilist.co`  
**الحالة:** رسمي؛ قراءة GraphQL عبر POST.

## 1. أساسيات الطلب
يرسل العميل HTTP POST إلى endpoint، مع `query` و`variables` في JSON:
```http
POST https://graphql.anilist.co
Content-Type: application/json
Accept: application/json
```
```json
{
  "query": "query ($search: String) { Media(search: $search, type: ANIME) { id idMal title { romaji english native } episodes seasonYear format } }",
  "variables": {"search": "Frieren"}
}
```
GraphQL يعيد فقط الحقول المطلوبة، مما يقلل over-fetching. استخدم variables بدل تركيب قيم المستخدم داخل نص query.

## 2. كيانات مهمة في Anime Picker
- `Media`: سجل الأنمي/المانغا.
- `id`: AniList ID.
- `idMal`: معرف MAL إن وجد.
- `title`: `romaji`, `english`, `native`, `userPreferred`.
- `synonyms`: أسماء بديلة.
- `format`, `status`, `episodes`, `duration`.
- `season`, `seasonYear`, `startDate`, `endDate`.
- `relations`: الروابط بين الأعمال.
- `coverImage`, `bannerImage`, `genres`, `tags`.
تحقق من schema الحي للحقول والـ enums قبل الاعتماد على هذه القائمة في إصدار إنتاجي.

## 3. البحث والهوية
يمكن البحث باستخدام `Media(search: ..., type: ANIME)` ثم طلب الحقول اللازمة للمطابقة. لا تجعل الاسم وحده حاسمًا؛ ادمج `format`, `seasonYear`, `episodes`, `synonyms`, و`relations`.
استخدم `idMal` للربط مع MyAnimeList. لا تخلط بين معرفات الأنمي والمانغا.

## 4. العلاقات
العلاقات الشائعة في واجهة Media تشمل:
- `PREQUEL`, `SEQUEL`
- `SIDE_STORY`, `PARENT`, `SUMMARY`
- `ALTERNATIVE`, `SPIN_OFF`
قد تظهر أنواع إضافية أو enums تتغير. لا تستنتج أن كل sequel موسم جديد؛ بعض العلاقات أفلام أو side stories.

## 5. Rate limiting
الوثائق الرسمية تذكر حدًا اعتياديًا قدره 90 طلبًا/دقيقة، لكن صفحة Rate Limiting التي تمت مراجعتها تعرض تحذيرًا بأن الخدمة في حالة degraded مؤقتًا ومحدودة إلى 30 طلبًا/دقيقة. اقرأ headers:
- `X-RateLimit-Limit`
- `X-RateLimit-Remaining`
- عند 429: `Retry-After`, `X-RateLimit-Reset`.
عامل حد 30 على أنه الحالة التحذيرية المنشورة وقت المراجعة، لا رقم دائم.

## 6. الأخطاء
قد يأتي HTTP 4xx مع GraphQL `errors[]` حتى لو كان JSON صالحًا. افحص `errors` ولا تكتفِ بـ `raise_for_status`. أخطاء GraphQL قد تتضمن `message`, `status`, `locations`, `path`.

## 7. Python example
```python
import requests

def anilist(query, variables=None):
    r = requests.post(
        "https://graphql.anilist.co",
        json={"query": query, "variables": variables or {}},
        timeout=(5, 20),
    )
    if r.status_code == 429:
        raise RuntimeError(f"rate limited: {r.headers.get('Retry-After')}")
    r.raise_for_status()
    payload = r.json()
    if payload.get("errors"):
        raise RuntimeError(payload["errors"])
    return payload.get("data")
```

## 8. توصيات
- استخدم GraphQL query صغيرة مخصصة للـ resolver.
- Cache بيانات الهوية لفترة أطول من نتائج البحث.
- خزّن AniList ID كمعرف خارجي canonical مع إمكانية mapping إلى MAL/AniDB/Kitsu.
- لا تستنتج episode count = 12 عند null؛ اتركه unknown.


---

# AniDB — مرجع تكامل وبيانات

**Main wiki:** https://wiki.anidb.net/Main_Page  
**Software:** https://anidb.net/software  
**الحالة:** المرجع الرسمي العام يشرح خدمات متعددة، لكن هذا الملف لا يثبت endpoint schema كاملًا لكل بروتوكول. اقرأ صفحات API التفصيلية واتفاقية الاستخدام قبل التنفيذ.

## 1. لماذا AniDB؟
AniDB قاعدة بيانات أنمي متخصصة؛ يمكن أن تكون مفيدة في:
- عناوين بديلة متعددة اللغات.
- ربط العمل بالـ episodes.
- ترقيم الحلقات الخاص بالعمل.
- معلومات المجموعات والإصدارات عندما تتوفر عبر واجهات/عملاء AniDB.
- cross-reference مع قواعد أخرى عند وجود mapping.

## 2. واجهات التكامل
### HTTP API
استخدمها للقراءة عندما تكون المعلومات متاحة عبر endpoints الرسمية. يجب مراجعة وثائق HTTP API الحالية لتحديد المسارات والحقول والقيود الدقيقة. لا تعتمد على scraping إذا كان endpoint موثقًا.

### UDP API
بروتوكول UDP موجه للعميل/البرنامج، وليس REST JSON. يتطلب التعامل مع:
- handshake/session.
- login credentials حسب نمط البروتوكول.
- أوامر نصية خاصة بالبروتوكول.
- session timeout/keepalive.
- throttling وسياسات العميل.
لا تضع UDP adapter داخل طبقة HTTP العامة.

## 3. تصميم البيانات
احفظ:
- `anidb_id`
- `title` مع language/type/source
- `episode_id` و`episode_number` و`episode_type` إن توفرت
- aliases منفصلة عن العنوان الرئيسي
- mappings إلى AniList/MAL مع مصدر mapping وتاريخ التحقق.

## 4. مخاطر الترقيم
AniDB قد يميز أنواع الحلقات مثل regular, special, credit, trailer وغيرها. لا تحوّل رقم episode إلى integer وحيد وتفقد النوع. استخدم `episode_type + episode_number` أو مفتاحًا مكافئًا موثقًا.

## 5. سياسة الاستخدام
راجع شروط AniDB وسياسات معدل الطلبات قبل تشغيل crawler. لا تفترض أن بيانات الواجهة أو قواعد البيانات قابلة لإعادة النشر دون شروط.

## 6. مصادر مطلوبة قبل تفعيل Adapter
- صفحات HTTP API التفصيلية.
- UDP API protocol documentation.
- software/client docs ذات الصلة.
- أي endpoint رسمي للـ anime/episode/group mapping.
إذا تعذر الوصول إلى schema الحالي، اجعل adapter معطلًا افتراضيًا ولا تخترع parameters.


---

# AnimeTosho — RSS/JSON API والأثر التشغيلي

**About:** https://animetosho.org/about  
**Shutdown notice:** https://animetosho.org/about/shutdown  
**News:** https://animetosho.org/about/news  
**الحالة بتاريخ 2026-12-27:** أعلن الموقع أن إضافة ومعالجة تورنتات جديدة ستتوقف بدءًا من 2026-05-09، بينما ستظل الواجهة والموجز/API تعمل لفترة لقراءة البيانات القديمة. اعتبره مصدرًا أرشيفيًا لا مصدرًا حيًا للإصدارات الجديدة.

## 1. API
لا يتطلب AnimeTosho API key؛ إذا كانت مكتبة العميل تفرض قيمة، تذكر صفحة About أن قيمة dummy مثل `0` مقبولة.
- صفحات القوائم توفر RSS icon يمكن استخدامه لاستخراج feed URL.
- يمكن استبدال `rss2` أو `atom` بـ `json` في feed URL للحصول على JSON.
- JSON API يدعم أيضًا طلب معلومات torrent/file عند تزويده بمعرف torrent.
- تتوفر daily database exports وفق صفحة About.

## 2. تصميم الاستهلاك
- لا تفترض أن الـ feed يتحدث بعد تاريخ توقف الإضافات.
- خزّن `observed_at` منفصلًا عن `uploaded_at`.
- عند استيراد بيانات قديمة، أضف `source_status=archival`.
- افصل معرف AnimeTosho عن معرف TsukiHime؛ قد يستورد TsukiHime سجلات قديمة مع IDs كبيرة وflag خاص.

## 3. صيغة feeds
RSS/Atom وJSON feed متاحة من listing pages. تفاصيل query params تعتمد على feed URL الخاص بالقائمة. لا تبنِ URL query غير موثق؛ استخرج feed URL من الأيقونة/الموقع أو وثائق المصدر.

## 4. حالات فشل
- API قد يستمر في خدمة البيانات التاريخية بعد توقف ingest.
- المرفقات/الصور/الـ feeds قد تتأثر بقيود الخادم أو bandwidth.
- نتيجة فارغة لا تعني بالضرورة عدم وجود إصدار؛ تحقق من حالة المصدر.

## 5. الاستخدام داخل Anime Picker
احتفظ به في طبقة archive/backfill فقط. لا تمنح نتائجه أولوية freshness على Nyaa/nekoBT/TsukiHime الحاليين. يمكن استخدامه لمطابقة infohash قديم أو إثراء metadata.


---

# TokyoTosho — تكامل RSS/HTML

**Pages:** https://www.tokyotosho.info/pico/ و https://www.tokyotosho.info/?cat=1  
**الحالة:** لم تتوفر في مراجعة المصادر مواصفة REST/OpenAPI رسمية كاملة يمكن اعتمادها. تعامل معه كمصدر listing/RSS/HTML تكميلي، وليس API بعقد ثابت.

## 1. استراتيجية Adapter
1. ابدأ من صفحة الفئة أو listing الرسمية.
2. استخدم RSS إذا كان متاحًا من الصفحة؛ لا تستنتج query parameters من أسماء الفئات وحدها.
3. حلّل title/link/date/category مع حفظ raw source payload.
4. استخرج torrent ID من الرابط وفق شكل URL الفعلي بعد اختبارات fixtures.
5. اجعل HTML parser resilient للتغييرات، ولا تستخدم selector واحدًا دون fallback.

## 2. حدود
- لا يوجد هنا توثيق رسمي مثبت لمعدل الطلبات أو pagination أو schema JSON.
- صفحة `pico` قد تكون واجهة مبسطة وليست API contract.
- لا تفترض أن category ID متطابق مع AnimeTosho أو TsukiHime.
- عند HTTP 403/Cloudflare أو HTML غير متوقع، أبلغ `blocked` لا `empty`.

## 3. ربط TsukiHime
TsukiHime يوثق lookup عبر `/v1/torrents/tt/{eid}`. عند الحصول على upstream ID من TokyoTosho يمكن محاولة هذا المسار؛ تحقق من أن ID المقصود هو EID وليس رقمًا داخليًا آخر.


---

# TokyoInsider وTokyo Downloader

**Site:** https://tokyoinsider.com/  
**Downloader:** https://github.com/MaJoRX0/Tokyo-Downloader  
**Extension:** https://github.com/yoohusky/Tokyo-Downloader-Extension  
**الحالة:** لا توجد في الروابط المتاحة مواصفة API عامة مستقرة. مشروع Tokyo Downloader الموثق يصرح بأن Cloudflare protection جعل أداة الاستخراج غير عاملة في الحالة التي وصفها README؛ حالة الموقع قد تتغير.

## 1. Tokyo Downloader — الوظائف التي يشرحها المشروع
أداة Python تستخرج روابط تنزيل من صفحات TokyoInsider وتكتبها في `links.txt`. README يصف:
- حلقات، OVA، أفلام، Specials.
- اختيار نطاق حلقات.
- ترتيب الخيارات: Biggest Size / Most Downloaded / Latest.
- تنفيذ متعدد الخيوط.
- استخدام الناتج مع IDM أو wget أو yt-dlp.

المشروع يشير إلى Python 3.8+، تثبيت requirements ثم تشغيل `main.py`. هذه تفاصيل مشروع طرف ثالث وليست مواصفة رسمية للموقع.

## 2. حالة Cloudflare
README يذكر أن الحماية تمنع scraper من استلام صفحة الأنمي المتوقعة، ويعيد صفحة challenge بدلًا منها. لذلك:
- لا تحاول تجاوز آليات الحماية أو access controls.
- لا تضع adapter على افتراض أن HTML متاح دائمًا.
- افحص `Content-Type`, status, title، ومحتوى الصفحة قبل parsing.
- سجل `blocked_by_challenge` كحالة منفصلة.

## 3. توصية
لا تجعل TokyoInsider جزءًا أساسيًا من مسار اختيار الإصدار. إن استُخدم، فليكن plugin اختياريًا، مع graceful degradation، واحترام شروط الموقع.


---

# AniRena — Guide, RSS and API

**Guide:** https://www.anirena.com/guide  
**RSS:** https://www.anirena.com/rss  
**الحالة:** Guide متاح ويعرض وصف API، لكن تفاصيل endpoints الدقيقة تحتاج مراجعة قسم AniRena API داخل الدليل/حساب مستخدم قبل الإنتاج.

## 1. طبيعة الخدمة
AniRena tracker/index للأنمي والمانغا/الكوميكس والصوت والأدب وLive Action والصور والبرمجيات وفئات أخرى. التصفح والتنزيل ممكنان دون حساب وفق الدليل؛ رفع الملفات والنشر في المجموعات واستخدام API يتطلب حسابًا.

## 2. البحث
- يدعم استبعاد المصطلحات ببادئة `!`.
- يمكن دمج عدة exclusions مع كلمات البحث.
- مثال من الدليل: `naruto !group:erai-raws !720p`.
- توجد فئات وفئات فرعية، مثل Anime ثم RAW أو Sub/Audio أو Music Video.
- فرز القائمة حسب date/name/size/completed downloads.
- seeders/leechers live counts لا تصلح للفرز وفق الدليل.

## 3. RSS
`/rss` يعيد أحدث الرفوعات. يمكن تقييد الفئة مثل:
`/rss?category=anime`
والـ category slug قد يكون إحدى الفئات المعروضة في الدليل. استخدم RSS للـ polling منخفض التواتر بدل scraping المتكرر.

## 4. API والمصادقة
الدليل يذكر أن استخدام API يتطلب حسابًا، وأن API key متاح من profile/account menu. لا تخترع header أو endpoint path قبل مراجعة قسم API الكامل؛ خزّن key في secret manager.

## 5. سياسة الاستخدام
- NSFW category مخفية افتراضيًا ويمكن أن تظهر بإعدادات الحساب؛ لا تعرض محتوى بالغًا افتراضيًا في واجهة عامة.
- احترم سياسات tracker وحدود المعدل.
- تعامل مع RSS كـ discovery feed، وليس قاعدة بيانات كاملة.


---

# Aniworks Mapping Standard

**Docs:** https://aniworks.net/docs/mapping  
**Mapping JSON:** https://api.aniworks.net/records/api/mapping/anime.json  
**Manga mapping:** https://api.aniworks.net/records/api/mapping/manga.json  
**الحالة:** مواصفة mapping رسمية منشورة.

## 1. الهدف
تسمح المواصفة لموقع عرض أنمي/مانغا بإخبار Aniworks بمعرفاته المحلية وقوالب URLs، ليتمكن extension من التعرف على صفحات الحلقات وربطها بمناقشات/تقدم المشاهدة. لا يلزم API key أو اتفاق خاص وفق الدليل.

## 2. الملفات المطلوبة
### Manifest
ينشر على:
`https://<your-domain>/.well-known/aniworks.json`
ويصف الموقع، أقسام anime/manga، URL templates، patterns، ومواقع catalogs.

### Catalog
JSON list تربط معرّف الموقع المحلي بمعرف Aniworks. مثال بنيوي مختصر:
```json
[
  {"id":"local-series-id","aniworks":9269}
]
```
المثال يوضح شكل الربط فقط؛ راجع JSON Schema الرسمية للتحقق من كل الحقول المطلوبة.

## 3. Placeholders وseason mapping
- `{id}` لمعرف السلسلة المحلي.
- `{ep}` لرقم الحلقة في الأنمي.
- `{ch}` لرقم الفصل في المانغا.
- كل Aniworks anime series تمثل موسمًا واحدًا.
- إذا كان ID محلي واحد يغطي مواسم متعددة بترقيم متصل، توضح المواصفة أن Aniworks يتبع ترتيب المواسم: إذا انتهى الموسم الأول عند 12، فالحلقة 15 تقابل الموسم الثاني الحلقة 3.
هذه قاعدة mapping خاصة بالمواصفة وليست قاعدة عامة لتحليل release names.

## 4. ID mappings
Aniworks ينشر ملفات ترجمة معرفات AniList وMAL إلى Aniworks IDs:
- anime mapping JSON
- manga mapping JSON
المعرفات مفصولة حسب anime/manga؛ لا تستخدم ملف manga لترجمة anime ID.

## 5. الاستضافة والقيود
- HTTPS فقط.
- استجابة 200 مع `Content-Type: application/json`.
- حد manifest: 64 KB.
- حد كل catalog: 20 MB uncompressed.
- gzip مقبول.
- إعادة الجلب تقريبًا مرة يوميًا؛ التغيير قد يتأخر حتى يوم.
- يدعم ETag/Last-Modified لتجنب التنزيل غير الضروري.
- يجب إتاحة User-Agent الموثق `Aniworks/1.0 (+https://aniworks.net/docs/mapping)` وعدم فرض cookies.

## 6. التحقق
تستخدم JSON Schema draft 2020-12:
- manifest schema: `https://aniworks.net/schemas/mapping-manifest-v1.json`
- catalog schema: `https://aniworks.net/schemas/mapping-catalog-v1.json`
Schema validation لا تثبت وحدها أن Aniworks IDs موجودة؛ هناك تحقق دلالي إضافي.

## 7. تكامل Anime Picker
ملفات mapping تصلح كـ crosswalk offline لتطبيع معرفات AniList/MAL، لكنها ليست بديلاً عن AniList Media metadata أو عن جدول مواسم/حلقات داخلي.


---

# MAL API v2, Jikan, Kitsu

## A. MyAnimeList API v2
**Reference:** https://myanimelist.net/apiconfig/references/api/v2  
**Base:** `https://api.myanimelist.net/v2`  
**OAuth:** `https://myanimelist.net/v1/oauth2`

### الاستخدام
الواجهة الرسمية REST API. تشمل endpoints للبحث عن الأنمي، تفاصيل anime، ranking، seasonal anime، وبيانات manga. بعض endpoints العامة قد لا تتطلب OAuth، بينما بيانات المستخدم/عمليات التعديل تتطلب OAuth2. راجع Developer Agreement ومتطلبات التطبيق قبل الاستخدام.

### تصميم الطلب
- استخدم `fields` لطلب الحقول الإضافية عند endpoint يدعم ذلك.
- استخدم `limit` و`offset` حيثما توثقها العملية.
- استخدم OAuth2 وفق وثائق MAL، ولا تستخدم client IDs مسربة أو من تطبيقات أخرى.
- لا تعتمد على مواصفات unofficial private mobile API؛ هي قابلة للتغيير وغير مدعومة رسميًا.

### هوية
`mal_id` ليس AniList ID. خزّن namespace مستقلًا. AniList `idMal` يساعد على cross-reference عندما يتوفر.

## B. Jikan API v4
**Docs:** https://docs.api.jikan.moe/ و https://docs.jikan.moe/  
**GitHub:** https://github.com/jikan-me  
Jikan واجهة غير رسمية لبيانات MyAnimeList. لا تعتبرها MAL official API ولا مصدرًا مستقلًا للبيانات الأصلية.

### اعتبارات تشغيلية
- endpoints REST منظمة حسب موارد anime/manga/characters وغيرها.
- استخدم pagination/filters وفق docs الحالية.
- راقب rate limits و429.
- نتيجة Jikan قد تتأخر أو تختلف عن MAL live data.
- عند انقطاع Jikan لا تسقط هوية AniList الأساسية.

### ملاحظة زمنية
ظهرت في نتائج البحث صفحة لمكتبة عميل طرف ثالث تشير إلى نية إيقاف public Jikan instance في 2026-10-01؛ هذا ليس بديلًا عن إعلان رسمي من Jikan نفسه. تحقق من docs/status الرسمية قبل اتخاذ قرار اعتماد طويل الأجل.

## C. Kitsu JSON:API
**Docs:** https://hummingbird-me.github.io/api-docs/  
**Base:** `https://kitsu.io/api/edge`  
**Specification:** JSON:API.

### Headers
```http
Accept: application/vnd.api+json
Content-Type: application/vnd.api+json
```

### Query features
- Filtering: `filter[attribute]=value`
- Text search لبعض الموارد عبر `filter[text]=...`
- Pagination: `page[limit]`, `page[offset]`; default 10، maximum 20 في الوثائق العامة (قد توجد استثناءات لبعض routes).
- Sorting: `sort=attribute` تصاعدي، و`sort=-attribute` تنازلي؛ يمكن comma-separated.
- Include relationships: `include=categories,mediaRelationships.destination`
- Sparse fieldsets: `fields[anime]=slug,categories` ونحوها؛ bracket characters يجب percent-encode في URL.

### Example
```http
GET https://kitsu.io/api/edge/anime?filter[text]=cowboy%20bebop&page[limit]=10
Accept: application/vnd.api+json
```
### Response model
JSON:API يستخدم `data`, `attributes`, `relationships`, وقد يتضمن `included` و`links`. لا تتعامل معه كـ `{results:[]}` عادي.

### توصيات
استخدم Kitsu كـ cross-reference وmetadata إضافي. طبّع JSON:API resources إلى نموذجك الداخلي، ولا تخلط Kitsu IDs مع IDs الأخرى.


---

# AniSearch وواجهات بيانات إضافية

## 1. AniSearch API
**Docs URL:** https://api.anisearch.com/docs/api_database.html  
الرابط مدرج في قائمة المراجع، لكن الوصول الآلي إلى صفحة docs تعذر أثناء إعداد هذه الحزمة. لا توجد هنا مواصفات endpoints أو auth مؤكدة. قبل بناء Adapter:
- افتح الوثائق يدويًا.
- استخرج base URL وطرق auth وrate limits.
- احفظ OpenAPI/schema إن وجد.
- لا تفترض أن API database تعني endpoint مفتوحًا بلا مفتاح.

## 2. Aniworks API
**Docs:** https://aniworks.net/docs/api  
المواصفة الأكثر وضوحًا المتاحة في هذه الحزمة هي Mapping Standard وملفات mapping العامة، موثقة في `10_aniworks.md`. لم يتم تأكيد جميع API routes من docs العامة؛ لا تستخدم endpoints غير موثقة.

## 3. Tenrai / Public APIs
**Reference:** https://publicapis.dev/resource/tenrai/xv5koeig  
مصدر دليل/فهرس API، وليس بالضرورة مواصفة أولية. استخدمه لاكتشاف رابط المصدر الأصلي فقط. لا تعتمد على وصف فهرس طرف ثالث لإثبات auth أو schema.

## 4. MyAnimeList community club
**Reference:** https://myanimelist.net/clubs.php?cid=13727&ref=dr-pa  
مجتمع دعم/نقاش، وليس وثيقة API normative. المرجع الرسمي للواجهة هو MAL API v2 docs.

## 5. GitHub docs repositories
- AniList docs repository: https://github.com/AniList/docs
- Jikan organization: https://github.com/jikan-me
- Kitsu docs repository: https://github.com/hummingbird-me/api-docs
استخدم GitHub لتتبع التغييرات والـ schema source، لكن لا تعتبر README قديمًا مواصفة أحدث من docs الحية.


---

# Unified Data Model — Normalization Contract

هذا نموذج داخلي مقترح. لا يمثل schema رسميًا لأي provider.

## 1. Identity
```json
{
  "canonical_id": "anilist:123",
  "external_ids": [
    {"namespace":"anilist","value":"123","verified":true},
    {"namespace":"mal","value":"456","verified":true},
    {"namespace":"anidb","value":"789","verified":false}
  ],
  "titles": [
    {"value":"Original Title","language":"ja","kind":"native"},
    {"value":"English Title","language":"en","kind":"official"}
  ],
  "format": "TV",
  "season_year": 2026,
  "episode_count": null
}
```
كل external ID نصي في التخزين لتفادي overflow أو اختلاف أنواع API.

## 2. Episode key
لا تستخدم `episode_number` وحده كمفتاح.
```text
(canonical_anime_id, season_id, episode_type, episode_number)
```
حقول إضافية:
- `absolute_number`
- `provider_episode_id`
- `title`
- `aired_at`
- `is_special`
- `numbering_scheme` مثل season/absolute/AniDB.

## 3. Release
```json
{
  "provider":"nekobt",
  "provider_id":"123456",
  "title":"[Group] Series - 01 [1080p]",
  "anime_ids":["anilist:123"],
  "episode_refs":[{"season":1,"type":"regular","number":1}],
  "is_batch":false,
  "is_hardsub":false,
  "languages":{"audio":["ja"],"subtitles":["en"]},
  "video":{"resolution":"1080p","codec":"HEVC"},
  "size_bytes":123456789,
  "info_hash":null,
  "uploaded_at":null,
  "source_url":null,
  "quality_labels":[]
}
```

## 4. File
Release قد يضم ملفات كثيرة:
- `path`
- `size_bytes`
- `episode_ref`
- `file_index`
- `crc32`/hash إن توفر
- `is_video`, `is_subtitle`, `is_sample`
لا تفترض أن release = episode.

## 5. Provenance
لكل حقل حساس خزّن:
- `value`
- `provider`
- `observed_at`
- `confidence`
- `raw_reference`
هذا يمنع خلط بيانات المصادر المختلفة أو الكتابة فوق معلومة موثقة بقيمة مستنتجة.


---

# Episode Resolution & Ranking Rules

## 1. الموسم جزء من هوية الحلقة
الخطأ الشائع:
```python
ep_pools.setdefault(item.episodes[0], []).append(item)
```
هذا يخلط S01E01 مع S02E01. المفتاح الصحيح يجب أن يشمل الأنمي والموسم والنوع:
```python
key = (
    canonical_anime_id,
    season_number,
    episode_type,
    episode_number,
)
ep_pools.setdefault(key, []).append(item)
```

## 2. Episode parsing
- افصل parsing إلى مراحل: normalize filename → detect anime/title → detect season → parse episode tokens → parse range/batch.
- ادعم `S02E03`, `2x03`, `Season 2`, absolute numbering، multi-episode `01-03`، specials/OVA/movie.
- لا تفسر `1080p`, `10bit`, `2024` كأرقام حلقات.
- لا تستخدم افتراض 12 حلقة لسد missing metadata.
- لا تجعل regex واحدًا يقرر الموسم والحلقة والأنمي في آن واحد.

## 3. Batch releases
Batch قد يحتوي:
- موسمًا واحدًا.
- عدة مواسم.
- سلسلة كاملة بترقيم مطلق.
- حلقات + specials.
يجب أن يكون `BatchFileEntry` متضمنًا season/type/episode، لا رقم الحلقة فقط. اربط الملف بالحلقة من file manifest أو provider metadata قبل التخمين من الاسم.

## 4. Ranking — فصل الأبعاد
رتّب عبر مراحل:
1. **Eligibility:** هل الملف يطابق العمل والموسم والحلقة؟
2. **Completeness:** هل يغطي الحلقة المطلوبة؟ هل هو batch مناسب؟
3. **Language:** لغة الصوت والترجمة.
4. **Video:** resolution/source/codec/bit depth، مع عدم مساواة codec وحده بالجودة.
5. **Subtitles:** script, timing, typesetting, signs/songs، إن كانت موثقة.
6. **Availability:** seeders/availability/fetchability.
7. **Size:** عامل تفضيل/كلفة، لا معيار جودة مستقل.
8. **Source confidence:** metadata موثقة أم مستنتجة؟
9. **User preferences:** الحجم، اللغة، المجموعة، format.

## 5. SeaDex
- Best: معيار جودة فيديو/ترجمة؛ الحجم لا يحدد Best.
- Alt: يأخذ الحجم والتوفر في الاعتبار.
- Unmuxed ليس ملفًا جاهزًا.
احتفظ بهذه العلامات كما هي ولا تحوّلها إلى حكم مطلق على كل الإصدارات.

## 6. Web fallback
لا تسمِّ اختيارًا `smallest_web_per_episode` إذا كان fallback يسمح بأنواع أخرى. الاسم يجب أن يعكس السلوك الحقيقي، أو غيّر المنطق ليحصر النوع فعلًا.


---

# Python Integration Patterns

## 1. Provider interface
```python
from typing import Protocol

class Provider(Protocol):
    name: str
    async def search(self, query: str, **filters): ...
    async def get_release(self, provider_id: str): ...
    async def health(self): ...
```
كل adapter يحول response إلى DTO داخلي، ولا يسمح بتسرب provider schema إلى ranking layer.

## 2. HTTP policy
- connect/read timeouts منفصلة.
- retry محدود لـ 429 و5xx وnetwork transient فقط.
- لا retry لـ 400/401/403/404 دون تغيير السبب.
- exponential backoff مع jitter.
- احترام `Retry-After` أو `retry_after`.
- circuit breaker عند تكرر فشل المصدر.
- concurrency limit لكل provider.

## 3. Cache
مفاتيح cache تشمل provider + endpoint + normalized params. استخدم TTL حسب طبيعة البيانات:
- anime identity: طويل نسبيًا.
- group metadata: متوسط.
- torrents listing: قصير.
- peer counts: قصير جدًا أو لا cache.
- errors: negative cache قصير لمنع request storms.
اجعل cache bounded (LRU/TTL) ولا تسمح بنمو RAM بلا حد.

## 4. Error taxonomy
```text
timeout
connection_error
rate_limited
unauthorized
forbidden_or_challenge
validation_error
not_found
provider_server_error
schema_changed
parse_error
empty_result
```
`empty_result` ليس مرادفًا للفشل.

## 5. Secrets
- خزّن API keys في environment/secret store.
- لا تكتب cookie `ssid` أو MAL OAuth token أو passkey في logs.
- لا تعرض torrent download URLs الخاصة في diagnostics.
- استخدم redaction على headers/query strings.

## 6. Observability
سجل metrics:
- request_count{provider,status}
- latency_ms{provider,endpoint}
- retry_count
- rate_limit_wait_seconds
- parse_failure_count
- schema_validation_failure_count
- cache_hit_ratio
- last_success_at
وفي UI اعرض لكل مصدر status منفصلًا بدل إخفاء failures.

## 7. Testing
- fixture JSON ثابت لكل provider.
- contract tests للحقول الأساسية.
- tests للـ 429 JSON و429 HTML.
- tests للـ 401 و422/400.
- tests للـ schema drift.
- property tests لرقم الموسم/الحلقة.
- regression tests تمنع دمج S01E01 وS02E01.
- اختبارات batch متعددة المواسم.
- اختبر `null`, empty arrays, missing keys, strings-as-numbers.

## 8. Data retention
احتفظ بالـ raw response عند الحاجة لأغراض debugging وفق شروط المصدر، مع حذف secrets والبيانات الشخصية. ضع timestamp وإصدار adapter على كل سجل.


---

# Source Register & Verification Notes

**Snapshot date:** 2026-12-27

| المصدر | الرابط | حالة الوصول/المراجعة | ملاحظة |
|---|---|---|---|
| TsukiHime Wiki | https://tsukihime.org/wiki | مدرج؛ لم تستخرج كل صفحات wiki | API docs هي المرجع التفصيلي هنا |
| TsukiHime API | https://tsukihime.org/api-docs | تمت المراجعة | OpenAPI/Redoc live |
| nekoBT Wiki | https://wiki.nekobt.to/ | تمت مراجعة JSON API | schema endpoints مفصلة داخل الصفحة |
| nekoBT GitHub wiki | https://github.com/nekobt/wiki | رابط مرجعي | استخدم لمتابعة تغييرات wiki |
| AniDB | https://wiki.anidb.net/Main_Page | مرجع عام | يلزم فتح صفحات API التفصيلية |
| AniDB software | https://anidb.net/software | مرجع عام | لا يعادل API spec |
| AnimeTosho | https://animetosho.org/about | تمت المراجعة | RSS/JSON وAPI |
| AnimeTosho shutdown | https://animetosho.org/about/shutdown | تمت المراجعة | توقف إضافة الجديد في مايو 2026 |
| TokyoTosho pico | https://www.tokyotosho.info/pico/ | مدرج | لم تتوفر OpenAPI |
| TokyoTosho category | https://www.tokyotosho.info/?cat=1 | مدرج | تعامل معه كـ listing |
| TokyoInsider | https://tokyoinsider.com/ | مدرج | لا API contract مثبت |
| Tokyo Downloader | https://github.com/MaJoRX0/Tokyo-Downloader | تمت مراجعة README | README يذكر عائق Cloudflare |
| Tokyo Downloader Extension | https://github.com/yoohusky/Tokyo-Downloader-Extension | مدرج | لم تستخرج المواصفة |
| AniRena guide | https://www.anirena.com/guide | تمت مراجعة نتائج الدليل | الحساب مطلوب للـ API |
| AniRena RSS | https://www.anirena.com/rss | مدرج | feed |
| AniSearch API | https://api.anisearch.com/docs/api_database.html | تعذر الوصول الآلي | لا تخمين للـ endpoints |
| AniList guide | https://docs.anilist.co/guide/introduction | مدرج | GraphQL POST |
| AniList reference | https://docs.anilist.co/reference/ | مدرج | راجع schema الحالي |
| AniList docs repo | https://github.com/AniList/docs | مرجع مصدر الوثائق | GitHub |
| Aniworks mapping | https://aniworks.net/docs/mapping | تمت المراجعة | mapping standard |
| Aniworks API | https://aniworks.net/docs/api | مدرج | يلزم تحقق إضافي |
| Tenrai listing | https://publicapis.dev/resource/tenrai/xv5koeig | فهرس طرف ثالث | لا تعتمد كمرجع أولي |
| Jikan docs | https://docs.api.jikan.moe/ | مدرج | غير رسمي بالنسبة إلى MAL |
| Jikan docs alternate | https://docs.jikan.moe/ | مدرج | تحقق من الحالة الحالية |
| Jikan GitHub | https://github.com/jikan-me | مرجع الكود | GitHub |
| MAL club | https://myanimelist.net/clubs.php?cid=13727&ref=dr-pa | مجتمع | ليس مواصفة API |
| MAL API v2 | https://myanimelist.net/apiconfig/references/api/v2 | مرجع رسمي | OAuth2 |
| Kitsu docs | https://hummingbird-me.github.io/api-docs/ | تمت المراجعة | JSON:API edge |
| Kitsu API docs | https://api-docs.kitsu.cloud/ | مدرج | خدمة/مواصفة مختلفة؛ لا تخلطها مع kitsu.io edge |
| Kitsu docs repo | https://github.com/hummingbird-me/api-docs | تمت المراجعة | OpenAPI docs |
| SeaDex About | https://seadex.moe/about/ | تمت المراجعة | Best/Alt وPocketBase collections |

## ملاحظات اختلاف مهمة
- `https://api-docs.kitsu.cloud/` و`https://kitsu.io/api/edge` ليسا بالضرورة نفس الخدمة أو نفس schema. لا توحّد الاثنين تحت adapter واحد دون إثبات.
- بعض الروابط هي صفحات دليل وليست API contracts.
- حالة التشغيل قد تختلف حسب IP أو Cloudflare أو سياسات الحساب.
- التوثيق يعكس ما أمكن التحقق منه في تاريخ snapshot، وليس ضمانًا لاستمرار الخدمة.
