# Unified Data Model — Normalization Contract

هذا نموذج داخلي مقترح. لا يمثل schema رسميًا لأي provider.

## 1. Identity
```json
{
  "canonical_id": "anilist:123",
  "external_ids": [
    {"namespace":"anilist","value":"123","verified":true},
    {"namespace":"mal","value":"456","verified":true},
    {"namespace":"anidb","value":"789","verified":false}
  ],
  "titles": [
    {"value":"Original Title","language":"ja","kind":"native"},
    {"value":"English Title","language":"en","kind":"official"}
  ],
  "format": "TV",
  "season_year": 2026,
  "episode_count": null
}
```
كل external ID نصي في التخزين لتفادي overflow أو اختلاف أنواع API.

## 2. Episode key
لا تستخدم `episode_number` وحده كمفتاح.
```text
(canonical_anime_id, season_id, episode_type, episode_number)
```
حقول إضافية:
- `absolute_number`
- `provider_episode_id`
- `title`
- `aired_at`
- `is_special`
- `numbering_scheme` مثل season/absolute/AniDB.

## 3. Release
```json
{
  "provider":"nekobt",
  "provider_id":"123456",
  "title":"[Group] Series - 01 [1080p]",
  "anime_ids":["anilist:123"],
  "episode_refs":[{"season":1,"type":"regular","number":1}],
  "is_batch":false,
  "is_hardsub":false,
  "languages":{"audio":["ja"],"subtitles":["en"]},
  "video":{"resolution":"1080p","codec":"HEVC"},
  "size_bytes":123456789,
  "info_hash":null,
  "uploaded_at":null,
  "source_url":null,
  "quality_labels":[]
}
```

## 4. File
Release قد يضم ملفات كثيرة:
- `path`
- `size_bytes`
- `episode_ref`
- `file_index`
- `crc32`/hash إن توفر
- `is_video`, `is_subtitle`, `is_sample`
لا تفترض أن release = episode.

## 5. Provenance
لكل حقل حساس خزّن:
- `value`
- `provider`
- `observed_at`
- `confidence`
- `raw_reference`
هذا يمنع خلط بيانات المصادر المختلفة أو الكتابة فوق معلومة موثقة بقيمة مستنتجة.
