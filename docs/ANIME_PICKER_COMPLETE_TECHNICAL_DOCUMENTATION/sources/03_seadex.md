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
