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
| AnimeTosho original | https://animetosho.org/about | تمت المراجعة | توقف ingest في مايو 2026، feed/storage server انتهى في أكتوبر 2026 |
| AnimeTosho NEW | https://feed.animetosho.net/json/v1 | تمت مراجعة تكاملات حديثة | API v1: series/anidb, episodes, search, release details؛ لم يُجر live check من بيئة التشغيل |
| AnimeTosho shutdown | https://animetosho.org/about/shutdown | تمت المراجعة | توقف إضافة الجديد في مايو 2026 |
| TokyoTosho RSS | https://www.tokyotosho.info/settings.php | تمت مراجعة واجهة الموقع | RSS/Atom، autodiscovery ومحاولات RSS/HTML fallback؛ schema غير مثبت |
| TokyoTosho category | https://www.tokyotosho.info/?cat=1 | مدرج | تعامل معه كـ listing |
| TokyoInsider | https://tokyoinsider.com/ | مدرج | لا API contract مثبت |
| Tokyo Downloader | https://github.com/MaJoRX0/Tokyo-Downloader | تمت مراجعة README | README يذكر عائق Cloudflare |
| Tokyo Downloader Extension | https://github.com/yoohusky/Tokyo-Downloader-Extension | مدرج | لم تستخرج المواصفة |
| AniRena guide | https://www.anirena.com/guide | تمت مراجعة نتائج الدليل | الحساب مطلوب للـ API |
| AniRena RSS | https://www.anirena.com/rss | مدرج | feed |
| AniSearch API | https://api.anisearch.com/docs/api_database.html | تعذر الوصول المباشر | استخدمنا AniMap كـ crosswalk/cache بديل |
| AniMap | https://animap.id/docs/map | تمت مراجعة API | AniList ID → mapped source IDs |
| AniMap aniSearch | https://animap.id/docs/anisearch | تمت مراجعة API | cached aniSearch record |
| Fribb anime-lists | https://github.com/Fribb/anime-lists | تمت مراجعة README | fallback crosswalk dataset لـ AniSearch/MAL/AniDB/AniList |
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
