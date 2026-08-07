# Ovozli AI tahlil: navigatsiya va tasdiqlangan xabarlar

## Maqsad

Yandex SpeechKit orqali berilgan ovozli savolga tizim har doim matnli va TTS
ovozli javob qaytaradi. Savolning maqsadiga qarab mos topshiriqlar ro'yxati
yoki tasdiqlangan dashboard avtomatik ochiladi.

## Foydalanuvchi oqimi

`AI tahlil` modal emas, doim ko'rinadigan kichik mikrofon tugmasi bo'ladi:

1. Birinchi bosish ovoz yozishni boshlaydi.
2. Ikkinchi bosish nutqni yuboradi.
3. STT → tahlil → TTS ishlaydi; javob matni kichik kartochkada ham ko'rinadi.
4. `navigation` natijasi bo'lsa, frontend kerakli URLni avtomatik ochadi.

## Ma'lumot savollari

Backend savolni faqat foydalanuvchi ko'ra oladigan ma'lumotlar asosida
tasniflaydi va strukturaviy natija qaytaradi:

- topshiriq soni, ijrochi, bo'lim, manba, muddat va holat savollari uchun
  topshiriqlar sahifasi tegishli query-filtrlar bilan ochiladi;
- dashboard/hisobot savoli uchun tegishli tasdiqlangan dashboard ochiladi;
  javobga uning `summary_text` xulosasi kontekst sifatida qo'shiladi;
- aniq sahifa topilmasa, faqat javob kartochkasi qoladi.

TTS har bir muvaffaqiyatli savol natijasida ishga tushiriladi. TTS ishlamasa,
matn va navigatsiya baribir ishlaydi.

## Xabar buyruqlari

“Falonga / bo'limga / hammaga xabar jo'nat” so'rovi xabar rejasiga aylanadi:
qabul qiluvchilar, sarlavha va matn kartochkada ko'rsatiladi. Hech qanday
xabar avtomatik yuborilmaydi. Faqat foydalanuvchi `Jo'natish`ni bosganda
mavjud `POST /notifications/manual-send` chaqiriladi. Bu mexanizm mavjud
in-app push hamda `manual.broadcast` Telegram uzatishidan foydalanadi.

Faqat `admin:fcm` ruxsatiga yoki `can_send_manual_fcm` huquqiga ega
foydalanuvchi xabar rejasini ko'rishi va yuborishi mumkin. “Hammaga” barcha
faol foydalanuvchilar sifatida serverda yechiladi.

## Xavfsizlik va tekshiruv

- So'rovlar hozirgi foydalanuvchining mavjud task/dashboard ko'rish
chegarasidan tashqariga chiqmaydi.
- Qabul qiluvchilar serverda faol foydalanuvchilar bo'yicha qayta tekshiriladi.
- Jo'natishdan avval foydalanuvchi tasdig'i majburiy.
- Backend testlari: task-filtr/navigatsiya, dashboard tanlash, xabar rejasining
ruxsat tekshiruvi va yuborish tasdig'i.
- Frontend: ovozli javob ijrosi, avtomatik navigatsiya hamda jo'natish kartasi.
