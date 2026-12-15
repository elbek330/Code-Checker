# CodeRank — o‘qituvchi va o‘quvchilar platformasi

## Ishga tushirish (Windows)
1. Python 3.10 yoki yangiroq versiyasini o‘rnating.
2. ZIP faylni oching va shu papkada Terminal/CMD oching.
3. Kutubxonani o‘rnating:
   ```bash
   py -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   ```
4. Birinchi bosh administratorni yaratish uchun CMD oynasida o‘zingizning Telegram ID va kuchli parolingizni belgilang:
   ```cmd
   set ADMIN_TELEGRAM_ID=123456789
   set ADMIN_PASSWORD=BuYergaKamida12BelgiliParol
   set ADMIN_NAME=Bosh Administrator
   set SECRET_KEY=uzun-tasodifiy-maxfiy-kalit
   ```
   `ADMIN_TELEGRAM_ID` o‘rniga o‘z ID raqamingizni, `ADMIN_PASSWORD` o‘rniga kamida 12 belgili maxfiy parolni yozing. Birinchi ishga tushishda bosh admin avtomatik yaratiladi.
5. Serverni ishga tushiring:
   ```bash
   python app.py
   ```
6. Brauzerda `http://127.0.0.1:5000` manzilini oching.

## Boshqa kompyuterdan kirish
Server ishlayotgan kompyuterning lokal IP manzilini aniqlang (`ipconfig`).
Boshqa kompyuter brauzerida `http://SERVER_IP:5000` ni oching.
Windows Firewall'da Python uchun Private network ruxsatini bering yoki TCP 5000 portiga ruxsat yarating. Ikkala kompyuter bir tarmoqda bo‘lishi kerak.

## Rollar
- O‘quvchi: Telegram ID bilan ro‘yxatdan o‘tadi, kod faylini yuboradi va natijani ko‘radi.
- Bosh admin: `/login` sahifasida `ADMIN_TELEGRAM_ID` va `ADMIN_PASSWORD` bilan kiradi. `/admin` panelida o‘qituvchilar uchun bir martalik kalit yaratadi, ishlatilganini ko‘radi va ishlatilmagan kalitni bekor qiladi.
- O‘qituvchi: bosh admin bergan bir martalik kalit bilan ro‘yxatdan o‘tadi; kalit faqat bir marta ishlatiladi. So‘ng kodlarni yuklab olib, qabul/rad etish va 1–5 yulduz berish mumkin.

## Muhim eslatmalar
- Hozirgi versiyada Telegram ID foydalanuvchi identifikatori sifatida kiritiladi; Telegram akkaunti bilan haqiqiy tasdiqlash (Telegram Login Widget/bot) ulanmagan.
- Reyting joriy oyda qabul qilingan ishlar yulduzlari yig‘indisi bo‘yicha hisoblanadi.
- Kod fayllari ishga tushirilmaydi; faqat yuklab olinadi va o‘qituvchi tomonidan ko‘rib chiqiladi.
- Yuklash limiti 2 MB. Faqat `.py`, `.js`, `.html`, `.css`, `.java`, `.cpp`, `.c`, `.txt`, `.sql`, `.php` fayllari qabul qilinadi.
- Internetga ommaviy joylashdan oldin HTTPS, kuchli maxfiy kalit, ma’lumotlar bazasi zaxirasi, rate limiting va haqiqiy Telegram autentifikatsiyasini sozlang.
