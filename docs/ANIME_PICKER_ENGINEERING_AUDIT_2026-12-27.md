# تقرير المراجعة الهندسية الأولية — Anime Picker

**تاريخ المراجعة:** 2026-12-27  
**النطاق:** `v5.8.15-tested-fixes-and-demo.zip`، `v6.2.0-guided-meta.zip`، `ANIME_PICKER_COMPLETE_TECHNICAL_DOCUMENTATION.zip`  
**الحالة:** مراجعة قراءة وتشغيل واختبارات تشخيصية؛ لم يتم تعديل أي ملف من ملفات المشروع.

## 1. ملخص تنفيذي

النسخة 6.2.0 هي نقطة البداية الأنسب لإعادة البناء؛ لأنها تفصل النماذج والمحلل والترتيب ومزودي البيانات. لكنها ليست جاهزة للاعتماد: فيها أخطاء مؤكدة في تكامل nekoBT، ومفاتيح تجميع تفقد هوية الموسم/العمل، وأخطاء في تصنيف specials، ومخاطر أمنية في URL المخصص لـ RSS وفي تمرير مفتاح API وفي بناء HTML.

النسخة 5.8.15 أغنى في عدد مسارات الجمع، ولديها معالجة HTML/RSS وتوسعة ملفات batch، لكنها أحادية الملف وتحتوي افتراضات تصنيف قد تفسد بيانات الموسم والحلقات، كما أن استخراج infohash لديه fallback غير صحيح إلى رقم صفحة Nyaa.

**التوصية:** لا ندمج النسختين مباشرة ولا نضيف مزودين عشوائيًا. نعتمد v6 كأساس معماري، وننقل فقط الوظائف المفيدة من v5 بعد فصلها واختبارها، مع إعادة تصميم نموذج الهوية والحلقة والترتيب والأمان.

## 2. ما تم فحصه وتشغيله

- فُك ضغط الأرشيفات الثلاثة وفُحصت الملفات الداخلية.
- v5: ملف Python واحد `anime-picker/app.py` (87,156 bytes).
- v6: 15 ملفًا، بينها 12 ملف Python وواجهة `static/index.html` وملفات README/requirements.
- الوثائق: 20 ملفًا، منها ملفات مستقلة للمصادر والتصميم.
- `python -m compileall -q .` على v6 نجح.
- `python -m unittest -v` على v6 فشل عند استيراد `VERSION` من `app.py`؛ ملف الاختبار يستورد كذلك دوال قديمة غير موجودة في النسخة الحالية.
- `python -m compileall -q app.py` على v5 نجح، لكن أرشيف v5 لا يحتوي مجموعة اختبارات.
- شُغّلت اختبارات تشخيصية صغيرة على parser وranking وcatalog؛ النتائج موضحة أدناه.

## 3. نتائج حرجة — v6.2.0

### 3.1 SSRF عبر عنوان RSS مخصص — أولوية حرجة

- `app.py:269-272` يقبل `nyaa_rss_url` من Query.
- `app.py:281-282` يختار قيمة المستخدم دون allowlist.
- `app.py:325-326` يمررها إلى `search_rss_provider`.
- `providers/rss_providers.py:54-58` ينفذ طلب HTTP إلى العنوان الممرر.

يمكن لمستخدم يصل إلى التطبيق أن يطلب من الخادم جلب عنوان داخلي أو خدمة غير مقصودة. يجب حذف هذا الحقل العام أو تقييده بقائمة مضيفين HTTPS ثابتة، مع منع عناوين loopback/private/link-local والتحقق بعد DNS والتحويلات.

### 3.2 تسريب مفتاح nekoBT في URL — أولوية عالية

- `static/index.html:246-258` يضع `nekobt_api_key` في `URLSearchParams`.
- `static/index.html:261-271` يرسلها في URL لواجهات resolve/search.
- `static/index.html:319-325` يرسلها كذلك إلى candidates.
- `app.py:186-190`, `198-211`, `269-290` يستقبل المفتاح كـ Query.

هذا يعرّض المفتاح لسجلات URL والـ reverse proxy ووسائل الرصد. لا يجب وضع أسرار في Query. والأهم: توثيق nekoBT الحالي يقول إن `/torrents/search` و`/media/search` و`/media/resolve` متاحة دون مصادقة؛ لذلك لا ينبغي طلب المفتاح للبحث الأساسي أصلًا. إذا احتجنا وظيفة خاصة تتطلب مصادقة، تُرسل Cookie من الخادم فقط ولا تظهر في الواجهة أو السجلات.

### 3.3 XSS / خلط سياقات HTML وJavaScript — أولوية عالية

- `static/index.html:265-266` يعرض `canonical_titles` داخل `innerHTML` دون `esc()`.
- `static/index.html:213-216`, `231`, `238-240` يضع قيمًا مصدرية داخل inline event handlers بعد HTML escaping فقط.
- `esc()` في `static/index.html:172-174` مناسب لنص HTML، لكنه ليس ترميزًا آمنًا لسياق JavaScript داخل خاصية `onclick`.

يجب حذف inline handlers، وربط الأحداث عبر `addEventListener`، واستخدام `textContent` حيثما أمكن، وعدم تركيب HTML من قيم مصادر خارجية.

## 4. أخطاء مؤكدة في تكامل nekoBT — v6

### 4.1 البحث يرفض العمل بلا مفتاح رغم أن المصادقة اختيارية

`providers/nekobt.py:53-59` يرجع `ok=False` عند غياب المفتاح. وثائق nekoBT الحالية تصف `/torrents/search` بأنه **Auth Optional**. هذا يعطل البحث العام بلا داعٍ.

### 4.2 معامل الترتيب غير صحيح

`providers/nekobt.py:61-62` يرسل `sort`; المعامل الموثق هو `sort_by`، وقيمه تشمل `best`, `latest`, `oldest`, `seeders`, `filesize` وغيرها.

### 4.3 حل المعرف الخارجي يرسل معاملات غير صحيحة

`providers/meta_resolver.py:295-306` يرسل `media_id` أو `anidb_id` إلى `/media/resolve`. الوثائق الحالية تحدد معاملًا اسمه `id` بقيمة مثل `anidb-10376` أو `anilist-20594`. هذا يجعل مسار الربط الحالي غير مطابق للعقد المنشور.

### 4.4 فقد بيانات الحلقات الأصلية

استجابة nekoBT توثق `media_id` و`media_episode_ids` و`anilist_id` و`anilist_ids` وبيانات `batch`، لكن `providers/nekobt.py:129-150` يحتفظ فقط ببعض الحقول العامة ولا يحفظ `media_episode_ids` ولا يربطها بجدول حلقات المصدر. هذا يهدر بيانات أدق من Regex أسماء الملفات.

## 5. أخطاء الموسم والحلقة والترتيب — v6

### 5.1 تداخل المواسم والأعمال في ranking

- `ranking.py:41-45` مفتاح `ep_pools` هو رقم الحلقة وحده.
- `classifier.py:83-112` مفاتيح `episodes_map` و`batch_file_sizes_by_ep` هي رقم الحلقة وحده.

اختبار تشخيصي ببيانات S01E01 وS02E01 أعاد الحلقة 1 كمجموعة واحدة واختار ملف الموسم الثاني باعتباره الأصغر، مع إدراج الموسم الأول ضمن البدائل. تكرر الأمر عند إدخال عملين مختلفين لهما الحلقة 1.

المفتاح الصحيح يجب أن يضم على الأقل هوية الأنمي، الموسم، نوع الحلقة (TV/Special/OVA/Movie)، ورقم الحلقة. وملفات batch تحتاج الموسم أيضًا، لا رقم الحلقة وحده.

### 5.2 استخراج رقم الحلقة يلتقط رقم الموسم

- `providers/meta_resolver.py:16` يعرّف `EP_NUM_RE` عامًا.
- `providers/meta_resolver.py:48-54` يستخدم أول تطابق بعد التقاط الموسم.
- `classifier.py:11-12`, `27-54` لديه نمط مشابه.

الاختبار: `Anime Season 2 Episode 03 WEB-DL` أعاد `(season=2, episodes=[2])` بدل الحلقة 3. وفي مصنف الميتا أعاد `('S02', 2, 2)` بدل `('S02', 2, 3)`. يجب إعطاء أولوية صريحة لـ `SxxEyy` و`Episode yy` قبل أي رقم منفرد، واستبعاد أرقام الموسم/الدقة/السنة.

### 5.3 specials تُدرج ضمن seasons

- `providers/meta_resolver.py:27-40` يعيد bucket مثل `SPECIAL_S02`.
- `app.py:45-55` يفحص `bucket.startswith("S")` قبل شرط `bucket.startswith("SPECIAL")`.

اختبار `Anime OVA S02E01 WEB-DL` انتهى داخل `catalog.seasons.S02`، بينما `catalog.specials` بقي فارغًا. يجب فحص `SPECIAL` قبل `Sxx`، أو استخدام enum/نوع مصنف بدل بادئات نصية متداخلة.

### 5.4 عنوان smallest WEB غير مضمون أنه WEB

`ranking.py:47-55`: إذا لم توجد نتائج WEB للحلقة، يختار أصغر نتيجة من كل الأنواع، ثم يضعها تحت `smallest_web_per_episode`. يجب أن تكون النتيجة فارغة عند غياب WEB، أو تسمى fallback صراحةً ولا تختلط بمقياس WEB.

### 5.5 SeaDex لا يستهلك API مستقلًا

الكود يقرأ boolean مثل `is_seadex` من نتيجة مزود آخر، لكنه لا يحتوي adapter مباشرًا لـ SeaDex collections. كما أن `_alt_rank_key` في `ranking.py:28-35` يعطي كل `is_seadex=True` أولوية واحدة قبل النوع والجودة؛ بينما SeaDex يميز Best وAlt وUnmuxed، ويؤكد أن حجم الملف ليس معيار اختيار Best. لا يجوز تحويل هذه الحالات إلى Boolean واحد أو مساواتها تلقائيًا.

## 6. نتائج v5.8.15

### 6.1 infohash قد يصبح رقم صفحة Nyaa — خطأ وظيفي خطير

`app.py:165-170` إذا لم يجد BTIH في magnet، يستخرج `/view/<id>` من GUID ويرجعه كأنه infohash. ثم `app.py:173-181` يبني magnet من هذه القيمة. اختبار `https://nyaa.si/view/123456` أعاد infohash يساوي `123456`، ثم أنتج magnet غير صالح بصيغة `urn:btih:123456`. رقم صفحة Nyaa ليس infohash ويجب عدم استخدامه بديلًا عنه.

### 6.2 الموسم الافتراضي S01 يطمس حالة unknown

`app.py:111-120` يعيد `S01` عند عدم العثور على موسم. `app.py:790-804` يستخدم ذلك في تحليل أسماء ملفات batch. هذا يجعل الملف الذي لا يحمل موسمًا صريحًا يبدو كأنه S01، ويمنع توريث موسم الباتش بصورة صحيحة. يجب أن تكون القيمة `None/UNKNOWN` حتى تتوفر قرينة.

### 6.3 تقدير 12 حلقة افتراضيًا

`app.py:123-134` يعيد 12 عند وجود Sxx فقط. الدالة لا تظهر مستخدمة حاليًا خارج تعريفها، لكن منطقها غير صالح للاعتماد المستقبلي؛ عدد الحلقات لا يُستنتج من رقم الموسم. يترك مجهولًا إلى أن يرد من metadata موثوقة.

### 6.4 Cache غير محدود ومؤشر حالة متناقض

- `_RAM_CACHE` في `app.py:26-27` قاموس عالمي بلا حد أقصى أو تنظيف دوري شامل.
- `app.py:1299-1391` يضيف كل query إلى الذاكرة مع TTL 120 ثانية، لكن المفاتيح المنتهية لا تزال قد تبقى ما لم يُطلب المفتاح نفسه مجددًا.
- `app.py:1405-1410` يعيد `cache_enabled: False` رغم وجود cache فعلي و`ram_cache_hit`.

يجب استخدام cache محدود السعة مع TTL وeviction وsingle-flight، وإظهار حالة cache الحقيقية.

### 6.5 هشاشة HTML scraping وTorznab

v5 يعتمد على Regex لتحليل HTML الخاص بـ Nyaa (`app.py:189-251`) وعلى XML Torznab لـ nekoBT (`app.py:636-707`). هذه الطرق قابلة للكسر عند تغيّر markup أو XML namespace/حقول المصدر. يفضل اعتماد JSON API الموثق لـ nekoBT، والإبقاء على HTML كـ fallback مراقب لا كمسار أساسي.

## 7. الاختبارات والاتساق بين الملفات

- v6 `app.py` يعلن الإصدار `6.2.0-guided-meta`، بينما README يصف `v6.0.0-live`.
- `test_app.py` يستورد `VERSION` ودوال `deduplicate_releases`, `estimate_episodes_count`, `extract_info_hash`, `parse_release`, `parse_size_gb`؛ هذه واجهة اختبار من إصدار قديم وغير موجودة في التطبيق الحالي.
- لا توجد اختبارات وحدات للمحلل أو ترتيب النتائج أو محولات المصادر.
- v5 لا يرفق اختبارات ضمن ZIP.

يلزم بناء test suite من الصفر حول fixtures ثابتة لكل مصدر، ثم اختبارات parser/ranking/security/integration بمزودات HTTP mock.

## 8. حالة المصادر والوثائق الخارجية

### nekoBT

الوثائق الحية الحالية مفصلة وتؤكد:
- Base URL: `https://nekobt.to/api/v1`.
- المصادقة لمعظم المسارات عبر Cookie `ssid`، لكن `/torrents/search`, `/media/search`, `/media/resolve` موثقة كـ Auth Optional.
- API rate limits غير منشورة رقميًا، ويجب احترام `retry_after` في 429.
- البحث يدعم `sort_by`, `media_id`, `batch`, `hardsub`, `otl`, `mtl`, `group_id` وغيرها.

### TsukiHime

Redoc الحالي يؤكد `/v1/search/torrents` مع `q`, `limit`, `offset`, `anime_id`, `group_id`, `audiolang`, `sublang`، ويؤكد `/v1/animes/anidb/{aid}` و`/v1/animes/{aid}/groups`. كود v6 يستخدم مسار البحث الأساسي بصورة صحيحة إجمالًا، لكنه لا يستفيد من pagination.

### SeaDex

الصفحة الرسمية تؤكد REST API تحت `/api/collections` مع collections `entries`, `torrents`, `releaseGroups`. وتوضح أن Best مبني على جودة الفيديو والترجمة لا على حجم الملف، وأن Alt يراعي الحجم والتوفر، وقد توجد حالة Unmuxed. يلزم adapter مستقل يحتفظ بهذه الحالات.

### AniList

GraphQL POST على `https://graphql.anilist.co`. وثائق rate limit الحية تعرض تحذيرًا بأن الخدمة في وضع degraded ومحدودة مؤقتًا إلى 30 طلبًا في الدقيقة بدل 90، وتطلب احترام `Retry-After` وburst limits. يجب ألا تعتمد نسخة جديدة على 90 ثابتة.

### AnimeTosho / Anime Tosho NEW

يجب فصل مشروعين لا دمجهما تحت اسم مزود واحد:
- Anime Tosho الأصلي على `animetosho.org`: أعلن توقف ingest في 2026-05-09، ثم تحديث الإغلاق ذكر أن feed/storage server كان متوقعًا أن تنتهي استضافته في أكتوبر 2026، وأن الموقع سيبقى أرشيفًا؛ لذلك لا يصنف مصدرًا حيًا جديدًا.
- `feed.animetosho.net`: يظهر في تكاملات حديثة باسم Anime Tosho NEW، وهو استمرار/مشروع منفصل عن الخادم الأصلي. كود v6 يستخدم هذا النطاق بالفعل في `providers/animetosho.py` و`meta_resolver.py`. لم أتمكن من تأكيد عقد API رسمي شامل له عبر صفحة توثيق رسمية؛ يجب تسميته `animetosho_new` والتحقق من schema وavailability بعينات فعلية قبل اعتماده.

## 9. المعمارية المقترحة للنسخة التالية

1. **Identity layer:** `AnimeIdentity` مع معرفات namespace/value (AniList, AniDB, MAL, Kitsu, TsukiHime, nekoBT, SeaDex)، لا أرقام عامة غير موسومة.
2. **Candidate resolver:** يرجع عدة مرشحين مع score وأسباب المطابقة (ID، alias، سنة، format، نوع العمل، علاقات franchise). لا يعتمد أول نتيجة تلقائيًا عند تشابه الاسم فقط.
3. **Canonical media graph:** تخزين العمل، المواسم، الحلقات، specials، الأفلام، والعلاقات. تُحفظ معرفات الحلقات من المصادر قبل regex.
4. **Provider adapters:** Adapter مستقل لكل مصدر، مع schema validation وpagination وtimeouts وRetry-After وProviderResult موحد.
5. **Release model:** فصل torrent عن release وعن file؛ batch يحتوي ملفات متعددة، وكل ملف يحمل season/episode/type/absolute number/confidence.
6. **Classification:** regex كخطة أخيرة مع confidence وevidence، وليس مصدر الحقيقة الأول.
7. **Ranking:** فصل `quality_rank`, `availability_rank`, `smallest_web`, `smallest_bluray_batch`, `best_overall`; عدم خلط best/alt/unmuxed أو المواسم أو الأعمال.
8. **SeaDex adapter:** استيراد بيانات Best/Alt/Unmuxed وقيود الخصوصية، ثم ربطها بالتورنتات عبر hash/IDs.
9. **Cache and observability:** TTL لكل مزود، bounded cache، request IDs، metrics، status/errors، schema version، دون أسرار في logs.
10. **Security:** allowlist للمضيفين، منع SSRF، عدم إرسال مفاتيح في URL، إزالة inline JS handlers، تحديد query lengths والـ concurrency.

## 10. هل نحتاج منك مصادر أو API إضافية؟

**لا أحتاج منك الآن أي Wiki أو مصدر إضافي أو API Key.** الوثائق الموجودة كافية لتصميم وإصلاح المسارات الأساسية. بحث المصادر الحي أضاف التحقق المطلوب من nekoBT وTsukiHime وSeaDex وAniList.

قد نحتاج لاحقًا إلى شيء واحد فقط إذا أردنا اعتماد مصادقة خاصة في nekoBT: مفتاح API، لكن البحث العام لا يحتاجه حسب الوثائق الحالية؛ لذلك لا ترسله الآن. كما أن Anime Tosho NEW يحتاج تحققًا عمليًا من API contract، وليس كلمة مرور من المستخدم.

## 11. روابط التحقق الأساسية

- nekoBT JSON API: https://wiki.nekobt.to/technical-details/json/
- TsukiHime Redoc: https://api.tsukihime.org/redoc
- SeaDex About/API: https://seadex.moe/about/
- AniList rate limits: https://docs.anilist.co/guide/rate-limiting
- AniList GraphQL guide: https://docs.anilist.co/guide/graphql/
- Anime Tosho shutdown update: https://animetosho.org/about/shutdown2
- Anime Tosho NEW references (third-party integrations; not official API contract): https://github.com/sinnafuls/hayase-ext

---

**ملاحظة مهمة:** هذا التقرير لا يغيّر ملفات ZIP الأصلية. هو نتيجة تدقيق أولي قائم على قراءة الكود وتشغيل اختبارات تشخيصية صغيرة والتحقق من الوثائق العامة الحالية. الخطوة الهندسية التالية هي تحويل النتائج إلى مواصفات واختبارات قبول، ثم تنفيذ v7 على فرع جديد دون كسر النسختين المرجعيتين.
