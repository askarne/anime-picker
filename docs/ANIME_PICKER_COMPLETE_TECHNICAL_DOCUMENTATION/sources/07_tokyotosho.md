# TokyoTosho — تكامل RSS/HTML

**Pages:** https://www.tokyotosho.info/pico/ و https://www.tokyotosho.info/?cat=1  
**الحالة:** لم تتوفر في مراجعة المصادر مواصفة REST/OpenAPI رسمية كاملة يمكن اعتمادها. تعامل معه كمصدر listing/RSS/HTML تكميلي، وليس API بعقد ثابت.

## 1. استراتيجية Adapter
1. ابدأ من صفحة الفئة أو listing الرسمية.
2. استخدم RSS إذا كان متاحًا من الصفحة؛ لا تستنتج query parameters من أسماء الفئات وحدها.
3. حلّل title/link/date/category مع حفظ raw source payload.
4. استخرج torrent ID من الرابط وفق شكل URL الفعلي بعد اختبارات fixtures.
5. اجعل HTML parser resilient للتغييرات، ولا تستخدم selector واحدًا دون fallback.

## 2. حدود
- لا يوجد هنا توثيق رسمي مثبت لمعدل الطلبات أو pagination أو schema JSON.
- صفحة `pico` قد تكون واجهة مبسطة وليست API contract.
- لا تفترض أن category ID متطابق مع AnimeTosho أو TsukiHime.
- عند HTTP 403/Cloudflare أو HTML غير متوقع، أبلغ `blocked` لا `empty`.

## 3. ربط TsukiHime
TsukiHime يوثق lookup عبر `/v1/torrents/tt/{eid}`. عند الحصول على upstream ID من TokyoTosho يمكن محاولة هذا المسار؛ تحقق من أن ID المقصود هو EID وليس رقمًا داخليًا آخر.
