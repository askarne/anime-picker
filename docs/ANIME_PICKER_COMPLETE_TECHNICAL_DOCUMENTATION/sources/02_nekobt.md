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
