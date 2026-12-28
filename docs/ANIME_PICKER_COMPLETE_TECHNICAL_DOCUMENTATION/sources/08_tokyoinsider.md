# TokyoInsider وTokyo Downloader

**Site:** https://tokyoinsider.com/  
**Downloader:** https://github.com/MaJoRX0/Tokyo-Downloader  
**Extension:** https://github.com/yoohusky/Tokyo-Downloader-Extension  
**الحالة:** لا توجد في الروابط المتاحة مواصفة API عامة مستقرة. مشروع Tokyo Downloader الموثق يصرح بأن Cloudflare protection جعل أداة الاستخراج غير عاملة في الحالة التي وصفها README؛ حالة الموقع قد تتغير.

## 1. Tokyo Downloader — الوظائف التي يشرحها المشروع
أداة Python تستخرج روابط تنزيل من صفحات TokyoInsider وتكتبها في `links.txt`. README يصف:
- حلقات، OVA، أفلام، Specials.
- اختيار نطاق حلقات.
- ترتيب الخيارات: Biggest Size / Most Downloaded / Latest.
- تنفيذ متعدد الخيوط.
- استخدام الناتج مع IDM أو wget أو yt-dlp.

المشروع يشير إلى Python 3.8+، تثبيت requirements ثم تشغيل `main.py`. هذه تفاصيل مشروع طرف ثالث وليست مواصفة رسمية للموقع.

## 2. حالة Cloudflare
README يذكر أن الحماية تمنع scraper من استلام صفحة الأنمي المتوقعة، ويعيد صفحة challenge بدلًا منها. لذلك:
- لا تحاول تجاوز آليات الحماية أو access controls.
- لا تضع adapter على افتراض أن HTML متاح دائمًا.
- افحص `Content-Type`, status, title، ومحتوى الصفحة قبل parsing.
- سجل `blocked_by_challenge` كحالة منفصلة.

## 3. توصية
لا تجعل TokyoInsider جزءًا أساسيًا من مسار اختيار الإصدار. إن استُخدم، فليكن plugin اختياريًا، مع graceful degradation، واحترام شروط الموقع.
