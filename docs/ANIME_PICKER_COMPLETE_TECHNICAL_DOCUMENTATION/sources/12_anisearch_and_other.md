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
