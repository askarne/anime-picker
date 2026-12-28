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
