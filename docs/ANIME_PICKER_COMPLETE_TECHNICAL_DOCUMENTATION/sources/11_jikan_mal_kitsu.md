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
