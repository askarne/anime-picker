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
