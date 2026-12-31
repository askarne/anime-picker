# Anime Picker — السجل الهندسي الشامل
تاريخ التوثيق: 2026-12-31
المستودع: https://github.com/askarne/anime-picker
فرع العمل: `fix/provider-recovery-2026`
لقطة الكود: `2c5c25b1872ddb2b60c850945886e8d0de8112c6`

## 1. الغرض من هذه الوثيقة
مرجع موحد لما بُني، ولماذا، وما جُرّب وفشل، وما لم يثبت بعد. ليس إعلان إصدار نهائي. السجل التاريخي في PROCESS.txt وIMPLEMENTATION_STATUS.md ومواصفات docs يبقى مرجعاً للأدلة التفصيلية؛ الحالات القديمة لا تعني الحالة الحالية. لا تُسجل الأسرار أو بيانات الحساب أو المغناطيسات الخاصة أو الحمولات الخام في الوثائق العامة.

## 2. الهدف ومتطلبات المستخدم
تطبيق محلي للبحث عن إصدارات الأنمي، اختيار العمل والموسم الصحيحين، مقارنة الإصدارات بحسب الحلقة والنوع والحجم والجودة وبيانات SeaDex، مع روابط المصدر وتشخيص المصادر. لا يكفي تشابه العنوان لإثبات الهوية. المستخدم يريد جدول حلقات بأرقامها فقط دون أسماء الحلقات، وفصل WEB وBlu-ray، وعدم جعل seeders شرطاً حاسماً. الضغط على اسم الإصدار يفتح صفحة المصدر الأصلية؛ زر تنزيل torrent منفصل بجانب Copy magnet في الواجهة الأساسية حيث تتوفر روابط صحيحة. لا تُختلق روابط أو معرفات. صفحة إضافية للفرز الأبجدي لا تغيّر نتائج البحث الدقيق. الاعتماد المفضل على NekoBT وTsukiHime للهوية والبيانات مع إبقاء فشل المصادر مرئياً.

## 3. الأصول والتدقيق الأولي
- v5.8.15: تطبيق Python أحادي الملف، غني بمسارات الجمع وHTML/RSS وتوسيع batch، بلا حزمة اختبارات مرفقة. compileall نجح، لكنه ليس اختبار صحة وظيفية.
- v6.2.0: أساس طبقي أفضل (15 ملفاً، منها 12 Python)، compileall ناجح، لكن unittest فشل بسبب استيراد VERSION ودوال قديمة غير موجودة. لا دمج مباشر للنسختين.
- حزمة ANIME_PICKER_COMPLETE_TECHNICAL_DOCUMENTATION: 20 ملفاً تشمل سجل المصادر وعقودها وتصميم التطبيع والترتيب.
- تقرير ANIME_PICKER_ENGINEERING_AUDIT_2026-12-27.md: مراجعة أولية لا تعدّل الأرشيفات. راجع التقرير الأصلي لتفاصيل الأدلة.
- قرار البناء: v7 معزول، نقل الوظائف المفيدة فقط بعد اختبارها، مع إبقاء v5/v6 دون تعديل.

### ما فشل في النسخ القديمة
- v5: رقم صفحة Nyaa استُخدم خطأ كـ infohash؛ افتراض S01 وعدد 12 حلقة دون دليل؛ cache غير محدود ومؤشر حالة متناقض؛ هشاشة scraping.
- v6: البحث العام في NekoBT كان يتطلب مفتاحاً بلا داع، ومعامل sort بدل sort_by، ومعاملات resolve غير مطابقة للعقد، وفقد media_episode_ids.
- مفاتيح التجميع برقم الحلقة وحده خلطت الأعمال والمواسم؛ parser التقط رقم الموسم بدل الحلقة؛ specials دخلت seasons؛ smallest WEB استعمل fallback غير WEB؛ SeaDex اختزل إلى boolean.
- التدقيق أشار إلى مخاطر إعدادات وروابط وأسرار وعرض HTML في النسخ القديمة. لا تُعتبر هذه النسخ صالحة للنشر العام دون مراجعة مستقلة.

## 4. المعمارية والقرارات
- ExternalId يحمل namespace/value؛ لا مساواة بين AniList/MAL/AniDB ومعرفات المزودين المحلية.
- اختيار المرشح صريح من المستخدم؛ العنوان والسنة والمرادفات تساعد في الاختيار ولا تثبت الهوية وحدها.
- EpisodeKey يضم هوية العمل والموسم ونوع الحلقة ورقمها، مع absolute number عند توفر دليل.
- ربط AniList→AniDB عبر crosswalk موثق وMAL مطابق؛ لا ربط media_episode_ids بترتيب المصفوفة.
- Release وFileEntry منفصلان؛ manifest يحفظ المسارات والأحجام والإزاحات المتاحة. OP/ED إضافات تدخل حساب الحجم ولا تُعد حلقات تلقائياً.
- تصنيف الاسم fallback محافظ، لا يساوي إثبات الهوية. الموسم المجهول يبقى مجهولاً.
- dedup عبر BTIH canonical صالح أو fingerprint محافظ؛ الاحتفاظ بالمصادر، وعدم دمج hashes مختلفة بسبب الاسم. لا يُرقّى manifest بين مصدرين إلا بتطابق BTIH وفحوص الاتساق.
- SeaDex BEST/ALT/UNMUXED/NONE حالات مختلفة؛ enrichment عبر الهوية وBTIH المطابق، لا تعني BEST أصغر حجم، ولا يعني غياب الملفات UNMUXED.
- smallest WEB يقتصر على WEB؛ Blu-ray batch يحتاج موسماً وmanifest وربط حلقات صالحاً. best_overall له سياسة منفصلة وتفسير.
- أخطاء المصادر وحالات PARTIAL/EMPTY/RATE_LIMITED/UNAVAILABLE/INVALID_SCHEMA تظهر ولا تتحول إلى نجاح صامت.

## 5. المراحل التاريخية
1. Gate 1: SeaDex adapter وحقول الحالة والتعامل المحافظ مع البيانات الناقصة.
2. Gate 2: AniList GraphQL candidates، مرادفات وعلاقات وبيانات الموسم، لا اختيار تلقائي.
3. Gate 3: identity resolver، scoring وconfirmation صريح؛ كل المعرفات المقدمة يجب أن تتطابق.
4. Gate 4: AniDB XML adapter، pacing/cache/single-flight، episode IDs وأنواعها، crosswalk عبر MAL.
5. Gate 5: EpisodeResolver وEpisodeBinding؛ baseline المستخدم 77/77 على Python 3.14.10.
6. Gate 6: discovery، normalization، dedup، manifest integrity، ranking، diagnostics. سجل القبول التاريخي: 173 اختباراً، live provider smoke 6/6، crosswalk وmanifest resolver ناجحة؛ Push #364 وPR #366. انظر IMPLEMENTATION_STATUS.md للأدلة.
7. Gate 7: FastAPI وواجهة البحث والإعدادات، اختيار صريح، browser smoke، provider diagnostics، تشغيل محلي. تطور بعد ذلك على فرع الإصلاح الحالي؛ لا يعني ذلك قبول إنتاج عام.
8. Gate 8: مراجعة الإصدار والانحدار الشامل؛ لا يوجد هنا إعلان قبول نهائي لها.

## 6. المصادر والعقود
- AniList: مرجع اختيار العمل والهوية؛ GraphQL مع variables، احترام حدود المعدل وRetry-After.
- AniDB: XML وحلقات typed IDs؛ client مسجل مطلوب للوصول المعني. لا تخمين absolute numbering.
- NekoBT: البحث العام دون مفتاح إلزامي؛ sort_by وmedia_id، حل media عبر AniList والتحقق من التطابق؛ حفظ media_episode_ids وdetail manifests.
- TsukiHime: بحث q/limit/offset وanime_id محلي للمصدر؛ crosswalk مستقل إلى AniList، تفاصيل الملفات. ID المصدر ليس AniList ID.
- SeaDex: entries مع trs، ربط exact BTIH؛ الحالات مستقلة والبيانات الخاصة لا تتحول إلى روابط عامة.
- AniRena: MAL أو AniList صريح قد يثبت الهوية؛ غياب رقم/manifest الحلقة يبقي النتيجة خارج ترتيب الحلقات.
- AnimeTosho legacy وAnimeTosho NEW منفصلان؛ لا تفترض استمرارية الخدمة أو تطابق العقد بين النطاقين.
- TokyoTosho وTokyoInsider ومصادر metadata مثل Jikan/MAL/Kitsu/Tenrai/AniWorks/AniMap: قدرات وحالات مختلفة؛ metadata المساعدة لا تتجاوز الهوية المختارة. راجع docs/PROVIDER_CONTRACTS.md وحالة الإعداد الفعلية لكل مصدر.
- حالات المصدر ونتائج البحث تعتمد على الوقت والاستعلام والإعدادات؛ نجاح health probe لا يثبت اكتمال كل نتائج العمل.

## 7. مشكلات التكامل التي واجهناها وإصلاحاتها
- نتائج ناقصة أو فارغة بسبب mapping غير متوفر: حل معرف المزود قبل البحث المقيد؛ لا fallback عشوائي يثبت الهوية بالعنوان.
- Frieren: استخراج token ياباني طويل بدلاً من Frieren أفسد البحث؛ تعديل اختيار token إلى ASCII مع إبقاء scope بالمعرف.
- NekoBT: حذف query عند وجود media_id وسّع البحث أو غيّر سلوكه؛ الحفاظ على query وmedia_id معاً.
- TsukiHime: اختلاف أشكال JSON وcrosswalk؛ دعم الأشكال المرصودة والتحقق من المعرفات.
- WEB: SubsPlease وErai-raws، ونطاقات الحلقات - 01 - 12، وdash episode؛ أضيفت اختبارات التصنيف مع أولوية Blu-ray.
- مصادر جزئية: PARTIAL لا يساوي فشلاً تشغيلياً؛ إظهار counts وأسباب الرفض وتشخيص Blu-ray.
- رابط المصدر: فصل فتح صفحة المصدر عن تنزيل torrent ونسخ magnet؛ عدم اختلاق URL عندما لا يرسله المزود.
- AniRena: exact MAL قد يثبت هوية العمل دون إثبات الحلقة؛ لا ترقية إلى ranking عند غياب الحلقة/manifest.
- نتائج متشابهة بالعنوان: تجربة Claude كانت تعيّن anime_identity من matches_title؛ رُفض هذا المنطق لأنه يخلط الأعمال والمواسم.

## 8. أدلة واختبارات حية تاريخية
Frieren: S01 AniList 154587 / MAL 52991 / AniDB 17617 (28 حلقة)، S02 AniList 182255 / MAL 59978 / AniDB 18886 (10 حلقات). لا تخلطها مع ONA 170068 أو موسم تالٍ 209939.
- CI #343/#344: 48/48 ملف حلقة عبر 3 manifests: NekoBT S02 10/10 مع OP3/ED3 إضافات غير مربوطة، TsukiHime S01 28/28 وS02 10/10. ربط filename SxxEyy مع AniDB IDs، لا ترتيب المصفوفة. https://github.com/askarne/anime-picker/actions/runs/52248522531
- #364/#366: 173 اختباراً وقبول Gate 6 وفق المصفوفة. #468: 187 اختباراً وbrowser smoke؛ #485/#486: live browser journey؛ #521/#522: 189 اختباراً مع ضوابط التزامن.
- Ryoumin 0-Nin Start no Henkyou Ryoushu-sama، AniList 196218: في تجربة المستخدم 576 مرشحاً، 292 identity-verified، WEB 15، BLU-RAY 0؛ لا يثبت ذلك غياب Blu-ray من الإنترنت. AniRena 30 نتيجة بلا إثبات ID في تلك العينة.
- Frieren Part 2 في تجربة المستخدم: اختيار ONA 2025 AniList 189513، 33 مرشحاً و0 verified؛ NekoBT صفر وTsukiHime mapping unavailable وAniRena 3 وAnimeTosho NEW 30. هذا اختيار مختلف عن S02 TV أعلاه، وليس دليلاً على تعطل كل المزودين.
- الاختبارات الوحدوية بالمحاكاة لا تثبت صلاحية كل API حي. نجاح job فحص المصدر لا يثبت وجود إصدار معين.

## 9. مقارنة نسخة Claude
الأرشيف anime-picker-completed.zip تضمن identity layer وnamespaced IDs وEpisodeKey وAniDB resolver وSeaDex وNekoBT وdiagnostics و82 اختباراً محلياً. لم يختبر البحث الحي في تلك النسخة. episode_resolver.py وsecurity.py مطابقان عند المقارنة؛ نسخ identity/classifier/ranking وnekobt/tsukihime/seadex في فرعنا كانت أحدث أو أوسع. لا تستبدلها. أفكار مفيدة: contract fixtures، حالات المصدر، single-flight، metadata evidence، لكن لا تكرر الموجود ولا تعتمد title-only identity.

## 10. صفحة التصفح الأبجدي
أضيف /names مع names.html وnames.js وربط من الصفحة الرئيسية وتنسيق app.css. البحث يختار AniList صراحة ويعرض كل المرشحين المتاحين من تقرير البحث، مرتبين حسب الاسم فقط، مع المصدر والحجم وحالة التحقق ورابط الصفحة الأصلي إن توفر. القائمة name_sorted_releases مستقلة عن report والترتيب الدقيق، ولا تخضع لحد unverified_releases[:50]. العدد يظل محدوداً بما جلبته المصادر وإعداد limit، وليس فهرساً كاملاً لكل مواقع الإنترنت. الصفحة ليست بديلاً عن التحقق أو وعداً بتنزيل كل نتيجة.
- اختبارات مضافة: 60 مرشحاً، 55 غير مؤكدة، ترتيب الاسم، عدم إدخال غير المؤكد في ranking، وتقديم الصفحة والسكريبت.
- CI #52618195164: 317 passed، test وlive-optional-source-health ناجحان.
- HEAD 2c5c25b: CI #52618269050: 317 passed، 75 warnings؛ test وlive-optional-source-health ناجحان. https://github.com/askarne/anime-picker/actions/runs/52618269050
- تنبيه مراجعة جديد: في api.py عند هذه اللقطة، identity_states يُسجل في فرع unverified فقط؛ فرع identity_match لا يسجل الحالة. لذلك قد تعرض صفحة /names نتائج مؤكدة على أنها غير مؤكدة. كذلك حالة batch تعتمد على أي file ذي confidence مرتفع، لا إثبات اكتمال كل الحزمة. نجاح CI لا ينفي هذا الخلل؛ يلزم اختبار وإصلاح مستقلان. لا يغير هذا التنبيه ترتيب الصفحة الأصلية. لم يُنفذ إصلاح ضمن توثيق هذه اللقطة.

## 11. تشغيل محلي
من مجلد gate5/anime-picker-v7-alpha:
```bash
git pull --ff-only origin fix/provider-recovery-2026
bash run-linux.sh
```
الصفحة الأساسية http://127.0.0.1:8000/ ، التصفح http://127.0.0.1:8000/names ، الإعدادات /settings. الإيقاف bash stop-linux.sh. إعادة التشغيل بعد تحديث الكود أو الإعدادات. لا ترفع .env أو .run أو .venv أو الأسرار.
اختبارات: python -m pytest -q؛ التحقق المحلي لا يغني عن تجربة المصادر الحية.

## 12. ما لم يُحسم وخطة العمل
1. إصلاح حالة التحقق في /names واختبار exact identity وAniRena identity-only وbatch جزئي، ثم browser smoke للصفحة الجديدة.
2. التحقق من Frieren والنتائج المفقودة في كل مصدر مع التفريق بين العمل/الموسم والـ mapping والـ pagination.
3. Blu-ray صفر: تحليل أسباب الرفض والمصادر وmanifest، لا اختلاق نتائج ولا تخفيف الهوية دون دليل.
4. مراجعة عقود المصادر المتغيرة وpagination وقيود المعدل بعينات حية منزوعة البيانات الخاصة؛ فشل المصدر يبقى ظاهراً.
5. مراجعة الروابط والتحميل وواجهة المستخدم على متصفح حقيقي، وتحقق من توافر الرابط الأصلي لكل مصدر.
6. Gate 7: مراجعة تشغيل محلي وعبر المتصفحات؛ Gate 8: خطة إصدار وانحدار ومراجعة نشر مستقلة. لا نشر عام أو دمج PR دون موافقة المستخدم.
7. أفكار لاحقة: فلاتر اختيارية في صفحة الاسم، حفظ تفضيلات العرض، pagination للواجهة، تحسين تشخيص المصدر، دون تغيير سياسة الهوية أو ترتيب الصفحة الأصلية.

## 13. قواعد استئناف العمل
اقرأ هذا السجل وPROCESS.txt والكود الحالي، تحقق من HEAD وCI قبل التعديل. لا تساوِ بين IMPLEMENTED وVERIFIED. لا تغيّر الاختبارات لإخفاء خلل، ولا تدّع نجاحاً حياً بناءً على mocks. احتفظ ببيانات المصدر دون أسرار، ولا تدمج أو تغلق PR دون موافقة. بعد كل تعديل سجّل السبب والملفات والاختبارات والـ commit/run والقيود المتبقية. إذا تعارض سجل قديم مع الكود الحالي فالكود والأدلة الحديثة أولى.
