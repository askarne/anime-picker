# Master Index — Anime Picker

## 1. هندسة الاعتماد المقترحة
قسّم النظام إلى طبقات مستقلة:
1. **Identity resolution:** AniList أساسًا، ثم AniDB/MAL/Kitsu/AniSearch كمرجع بديل.
2. **Release metadata:** TsukiHime وnekoBT وSeaDex ومصادر RSS.
3. **Provider adapters:** Adapter لكل مصدر مع schema خاص به.
4. **Normalization:** تحويل كل النتائج إلى `Anime`, `Episode`, `Release`, `File`, `Group`.
5. **Episode resolver:** حل الموسم/الحلقة/النطاق/الحزم دون افتراض أن رقم الحلقة فريد عالميًا.
6. **Ranking:** تصنيف الجودة، اللغة، اكتمال الملفات، التوفر، الحجم، ثم تفضيلات المستخدم.
7. **Cache/observability:** TTL منفصل لكل مصدر، metrics، وأسباب الفشل.

## 2. مصفوفة المصدر والاستخدام
| المصدر | النوع | أفضل استخدام | المصادقة | الثقة |
|---|---|---|---|---|
| TsukiHime | REST JSON + RSS/Torznab | فهرس موحد للتورنتات والأنمي والمجموعات | القراءة بلا مفتاح حسب الوثائق | مرتفعة للحقول المنشورة |
| nekoBT | REST JSON | نتائج tracker وبيانات الوسائط والملفات | معظم المسارات تتطلب ssid API key | مرتفعة بعد التحقق |
| SeaDex | PocketBase REST + RSS | مرجع جودة Best/Alt وبيانات المجموعات | عام | مرتفعة لمعيار التحرير، لا للتوفر اللحظي |
| AniList | GraphQL | الهوية، الأسماء، المواسم، العلاقات، عدد الحلقات | غالبًا قراءة عامة؛ OAuth للوظائف الخاصة | مرتفعة |
| AniDB | HTTP/UDP ومجتمع metadata | aliases، episode numbering، relations | بحسب الواجهة | مرتفعة لكن التكامل أعقد |
| AnimeTosho | RSS/JSON/exports | مصدر أرشيفي ومرآة بيانات | لا API key | متراجع: توقف إضافة الجديد معلن |
| TokyoTosho | RSS/HTML | مصدر تكميلي | حسب الوصول | متوسطة/غير مكتملة |
| TokyoInsider | HTML/download pages | مصدر روابط ويب فقط إذا كان الوصول مسموحًا | لا مواصفة API عامة مؤكدة | منخفضة/هش |
| AniRena | RSS + API | مصدر tracker إضافي | API يتطلب حسابًا وفق الدليل | متوسطة |
| Aniworks | mapping files + standard | ربط معرفات مواقع الأنمي بمعرف Aniworks | لا مفتاح وفق المواصفة | مرتفعة للـ mapping |
| MAL/Jikan/Kitsu | REST | cross-reference وبيانات تكميلية | متغير | حسب الواجهة |

## 3. سياسة هوية الأنمي
- لا تساوِ بين `AniList ID`, `MAL ID`, `AniDB ID`, `Kitsu ID`, `SeaDex alID`, `TsukiHime anime_id`, `nekoBT media_id`.
- خزّن كل معرف مع `namespace` و`value`، وليس كعدد عارٍ.
- لا تعتمد مطابقة الاسم وحدها. استخدم: معرف خارجي، نوع العمل، سنة/موسم، format، aliases، relations، وعدد الحلقات كقرائن.
- عندما يعيد المصدر أكثر من مرشح، أعد `confidence` وأسباب المطابقة، واطلب اختيار المستخدم عند تعارض قوي.

## 4. ترتيب الثقة
1. معرف خارجي صريح مطابق.
2. معرف داخلي موثق عبر mapping رسمي.
3. تطابق الاسم الأصلي/البديل مع السنة والنوع.
4. تشابه الاسم فقط — لا يُقبل تلقائيًا.

## 5. صفحات المصدر الأساسية
كل ملف في `sources/` يضم روابط مباشرة وملاحظات تشغيلية. راجع `SOURCE_REGISTER.md` لسجل الوصول.
