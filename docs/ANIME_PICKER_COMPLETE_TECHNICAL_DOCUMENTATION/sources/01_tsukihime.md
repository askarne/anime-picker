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
