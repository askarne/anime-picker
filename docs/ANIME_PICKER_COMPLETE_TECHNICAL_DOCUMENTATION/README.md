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
