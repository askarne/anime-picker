# Python Integration Patterns

## 1. Provider interface
```python
from typing import Protocol

class Provider(Protocol):
    name: str
    async def search(self, query: str, **filters): ...
    async def get_release(self, provider_id: str): ...
    async def health(self): ...
```
كل adapter يحول response إلى DTO داخلي، ولا يسمح بتسرب provider schema إلى ranking layer.

## 2. HTTP policy
- connect/read timeouts منفصلة.
- retry محدود لـ 429 و5xx وnetwork transient فقط.
- لا retry لـ 400/401/403/404 دون تغيير السبب.
- exponential backoff مع jitter.
- احترام `Retry-After` أو `retry_after`.
- circuit breaker عند تكرر فشل المصدر.
- concurrency limit لكل provider.

## 3. Cache
مفاتيح cache تشمل provider + endpoint + normalized params. استخدم TTL حسب طبيعة البيانات:
- anime identity: طويل نسبيًا.
- group metadata: متوسط.
- torrents listing: قصير.
- peer counts: قصير جدًا أو لا cache.
- errors: negative cache قصير لمنع request storms.
اجعل cache bounded (LRU/TTL) ولا تسمح بنمو RAM بلا حد.

## 4. Error taxonomy
```text
timeout
connection_error
rate_limited
unauthorized
forbidden_or_challenge
validation_error
not_found
provider_server_error
schema_changed
parse_error
empty_result
```
`empty_result` ليس مرادفًا للفشل.

## 5. Secrets
- خزّن API keys في environment/secret store.
- لا تكتب cookie `ssid` أو MAL OAuth token أو passkey في logs.
- لا تعرض torrent download URLs الخاصة في diagnostics.
- استخدم redaction على headers/query strings.

## 6. Observability
سجل metrics:
- request_count{provider,status}
- latency_ms{provider,endpoint}
- retry_count
- rate_limit_wait_seconds
- parse_failure_count
- schema_validation_failure_count
- cache_hit_ratio
- last_success_at
وفي UI اعرض لكل مصدر status منفصلًا بدل إخفاء failures.

## 7. Testing
- fixture JSON ثابت لكل provider.
- contract tests للحقول الأساسية.
- tests للـ 429 JSON و429 HTML.
- tests للـ 401 و422/400.
- tests للـ schema drift.
- property tests لرقم الموسم/الحلقة.
- regression tests تمنع دمج S01E01 وS02E01.
- اختبارات batch متعددة المواسم.
- اختبر `null`, empty arrays, missing keys, strings-as-numbers.

## 8. Data retention
احتفظ بالـ raw response عند الحاجة لأغراض debugging وفق شروط المصدر، مع حذف secrets والبيانات الشخصية. ضع timestamp وإصدار adapter على كل سجل.
