# AniRena — Guide, RSS and API

**Guide:** https://www.anirena.com/guide  
**RSS:** https://www.anirena.com/rss  
**الحالة:** Guide متاح ويعرض وصف API، لكن تفاصيل endpoints الدقيقة تحتاج مراجعة قسم AniRena API داخل الدليل/حساب مستخدم قبل الإنتاج.

## 1. طبيعة الخدمة
AniRena tracker/index للأنمي والمانغا/الكوميكس والصوت والأدب وLive Action والصور والبرمجيات وفئات أخرى. التصفح والتنزيل ممكنان دون حساب وفق الدليل؛ رفع الملفات والنشر في المجموعات واستخدام API يتطلب حسابًا.

## 2. البحث
- يدعم استبعاد المصطلحات ببادئة `!`.
- يمكن دمج عدة exclusions مع كلمات البحث.
- مثال من الدليل: `naruto !group:erai-raws !720p`.
- توجد فئات وفئات فرعية، مثل Anime ثم RAW أو Sub/Audio أو Music Video.
- فرز القائمة حسب date/name/size/completed downloads.
- seeders/leechers live counts لا تصلح للفرز وفق الدليل.

## 3. RSS
`/rss` يعيد أحدث الرفوعات. يمكن تقييد الفئة مثل:
`/rss?category=anime`
والـ category slug قد يكون إحدى الفئات المعروضة في الدليل. استخدم RSS للـ polling منخفض التواتر بدل scraping المتكرر.

## 4. API والمصادقة
الدليل يذكر أن استخدام API يتطلب حسابًا، وأن API key متاح من profile/account menu. لا تخترع header أو endpoint path قبل مراجعة قسم API الكامل؛ خزّن key في secret manager.

## 5. سياسة الاستخدام
- NSFW category مخفية افتراضيًا ويمكن أن تظهر بإعدادات الحساب؛ لا تعرض محتوى بالغًا افتراضيًا في واجهة عامة.
- احترم سياسات tracker وحدود المعدل.
- تعامل مع RSS كـ discovery feed، وليس قاعدة بيانات كاملة.
