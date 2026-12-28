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
