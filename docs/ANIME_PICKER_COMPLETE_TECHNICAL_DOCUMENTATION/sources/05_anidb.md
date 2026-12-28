# AniDB — مرجع تكامل وبيانات

**Main wiki:** https://wiki.anidb.net/Main_Page  
**Software:** https://anidb.net/software  
**الحالة:** المرجع الرسمي العام يشرح خدمات متعددة، لكن هذا الملف لا يثبت endpoint schema كاملًا لكل بروتوكول. اقرأ صفحات API التفصيلية واتفاقية الاستخدام قبل التنفيذ.

## 1. لماذا AniDB؟
AniDB قاعدة بيانات أنمي متخصصة؛ يمكن أن تكون مفيدة في:
- عناوين بديلة متعددة اللغات.
- ربط العمل بالـ episodes.
- ترقيم الحلقات الخاص بالعمل.
- معلومات المجموعات والإصدارات عندما تتوفر عبر واجهات/عملاء AniDB.
- cross-reference مع قواعد أخرى عند وجود mapping.

## 2. واجهات التكامل
### HTTP API
استخدمها للقراءة عندما تكون المعلومات متاحة عبر endpoints الرسمية. يجب مراجعة وثائق HTTP API الحالية لتحديد المسارات والحقول والقيود الدقيقة. لا تعتمد على scraping إذا كان endpoint موثقًا.

### UDP API
بروتوكول UDP موجه للعميل/البرنامج، وليس REST JSON. يتطلب التعامل مع:
- handshake/session.
- login credentials حسب نمط البروتوكول.
- أوامر نصية خاصة بالبروتوكول.
- session timeout/keepalive.
- throttling وسياسات العميل.
لا تضع UDP adapter داخل طبقة HTTP العامة.

## 3. تصميم البيانات
احفظ:
- `anidb_id`
- `title` مع language/type/source
- `episode_id` و`episode_number` و`episode_type` إن توفرت
- aliases منفصلة عن العنوان الرئيسي
- mappings إلى AniList/MAL مع مصدر mapping وتاريخ التحقق.

## 4. مخاطر الترقيم
AniDB قد يميز أنواع الحلقات مثل regular, special, credit, trailer وغيرها. لا تحوّل رقم episode إلى integer وحيد وتفقد النوع. استخدم `episode_type + episode_number` أو مفتاحًا مكافئًا موثقًا.

## 5. سياسة الاستخدام
راجع شروط AniDB وسياسات معدل الطلبات قبل تشغيل crawler. لا تفترض أن بيانات الواجهة أو قواعد البيانات قابلة لإعادة النشر دون شروط.

## 6. مصادر مطلوبة قبل تفعيل Adapter
- صفحات HTTP API التفصيلية.
- UDP API protocol documentation.
- software/client docs ذات الصلة.
- أي endpoint رسمي للـ anime/episode/group mapping.
إذا تعذر الوصول إلى schema الحالي، اجعل adapter معطلًا افتراضيًا ولا تخترع parameters.
