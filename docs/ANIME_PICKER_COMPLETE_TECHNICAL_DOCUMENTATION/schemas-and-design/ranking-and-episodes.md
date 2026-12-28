# Episode Resolution & Ranking Rules

## 1. الموسم جزء من هوية الحلقة
الخطأ الشائع:
```python
ep_pools.setdefault(item.episodes[0], []).append(item)
```
هذا يخلط S01E01 مع S02E01. المفتاح الصحيح يجب أن يشمل الأنمي والموسم والنوع:
```python
key = (
    canonical_anime_id,
    season_number,
    episode_type,
    episode_number,
)
ep_pools.setdefault(key, []).append(item)
```

## 2. Episode parsing
- افصل parsing إلى مراحل: normalize filename → detect anime/title → detect season → parse episode tokens → parse range/batch.
- ادعم `S02E03`, `2x03`, `Season 2`, absolute numbering، multi-episode `01-03`، specials/OVA/movie.
- لا تفسر `1080p`, `10bit`, `2024` كأرقام حلقات.
- لا تستخدم افتراض 12 حلقة لسد missing metadata.
- لا تجعل regex واحدًا يقرر الموسم والحلقة والأنمي في آن واحد.

## 3. Batch releases
Batch قد يحتوي:
- موسمًا واحدًا.
- عدة مواسم.
- سلسلة كاملة بترقيم مطلق.
- حلقات + specials.
يجب أن يكون `BatchFileEntry` متضمنًا season/type/episode، لا رقم الحلقة فقط. اربط الملف بالحلقة من file manifest أو provider metadata قبل التخمين من الاسم.

## 4. Ranking — فصل الأبعاد
رتّب عبر مراحل:
1. **Eligibility:** هل الملف يطابق العمل والموسم والحلقة؟
2. **Completeness:** هل يغطي الحلقة المطلوبة؟ هل هو batch مناسب؟
3. **Language:** لغة الصوت والترجمة.
4. **Video:** resolution/source/codec/bit depth، مع عدم مساواة codec وحده بالجودة.
5. **Subtitles:** script, timing, typesetting, signs/songs، إن كانت موثقة.
6. **Availability:** seeders/availability/fetchability.
7. **Size:** عامل تفضيل/كلفة، لا معيار جودة مستقل.
8. **Source confidence:** metadata موثقة أم مستنتجة؟
9. **User preferences:** الحجم، اللغة، المجموعة، format.

## 5. SeaDex
- Best: معيار جودة فيديو/ترجمة؛ الحجم لا يحدد Best.
- Alt: يأخذ الحجم والتوفر في الاعتبار.
- Unmuxed ليس ملفًا جاهزًا.
احتفظ بهذه العلامات كما هي ولا تحوّلها إلى حكم مطلق على كل الإصدارات.

## 6. Web fallback
لا تسمِّ اختيارًا `smallest_web_per_episode` إذا كان fallback يسمح بأنواع أخرى. الاسم يجب أن يعكس السلوك الحقيقي، أو غيّر المنطق ليحصر النوع فعلًا.
