# Saytni va botni doimiy serverga ko'chirish

Server: Ubuntu 24.04, Arm yoki Intel, 2 CPU, 4 GB+ RAM, 50 GB+ disk. Oracle panelida 80 va 443-portlar ochiq
(Security List) va IP manzil doimiy (Reserved public IP) bo'lishi shart: IP o'zgarsa, sayt manzili ham o'zgaradi.

## Nima o'tadi (egasining qarori, 26.12.2026)

Serverga faqat barcha hisoblar (login, parol hashi, ism, Telegram bog'lanishi) va egasining oxirgi monitoringi
(testlari, variantlari, javob kalitlari) o'tadi. Boshqa testlar, monitoringlar, tekshirilgan varaqlar, natijalar va
o'quvchi ismlari kompyuterda qoladi. Kompyuterdan hech narsa o'chirilmaydi.

## Tartib

1. **O'rnatish** (sayt to'xtamaydi). Kod `/opt/test-generator` ga, `deploy/env.namuna` asosida `deploy/.env`.
   `SECRET_KEY` va `ADMIN_API_KEY` yangi yaratiladi, `SITE_PASSWORD` va bot tokeni hozircha bo'sh.
   Keyin `sudo bash deploy/ornatish.sh`.
2. **Boshlash** (sayt to'xtamaydi). `python manage.py start_data export tools/start.zip --monitoring RAQAM`, keyin
   `python deploy/kochirish.py boshlash ubuntu@IP tools/start.zip`. Server bo'sh bo'lmasa, buyruq rad etadi.
   `tools/start.zip` ichida parol hashlari bor, yuklangach o'chiriladi.
3. **Tekshirish**. Kirish, PDF (formulalar, rasmlar, 2 bet), varaq tekshirish, serverni qayta yoqish.
4. **Bot**. `deploy/.env` ga bot tokeni va webhook siri yoziladi, kompyuterdagi sayt oynasi yopiladi,
   `python deploy/kochirish.py bot ubuntu@IP`. Bot tugmasi yangi manzilga o'tadi.
5. **Admin panel**. Kompyuterdagi `.env.server` ga `SERVER_URL=https://...` va `SERVER_ADMIN_KEY=` (serverdagi
   `ADMIN_API_KEY`) yoziladi. Localhostdagi Admin panelda serverdagi foydalanuvchilar ko'rinadi.
6. **Kuzatuv**. `deploy/kuzatuvchi.sh` har daqiqada sayt va botni tekshiradi, muzlab qolsa qayta yoqadi, tuzalmasa
   egasiga Telegramda yozadi. Server butunlay o'chsa, bu xabar kelmaydi: uni tashqaridan kuzatish kerak.
7. **Zaxira**. Serverda har kuni 03:30 da (oxirgi 7 kun). Kompyuterga: `deploy/zaxirani_olish.ps1 -Server ubuntu@IP`.

## Kodni yangilash

`desktop-offline-test` shoxiga yuklangan (push) kodni server o'zi o'rnatadi: `yangilash.sh` har 2 daqiqada qaraydi, yangi
kodni alohida yig'adi, testlardan va bazaning nusxasidan o'tkazadi. Xato bo'lsa eski versiya qoladi yoki qaytariladi.
Odatda 3-5 daqiqa ketadi, almashish paytida sayt bir necha soniya to'xtaydi. Bir marta rad etilgan kod qayta
sinalmaydi, tuzatib yana yuklash kerak. Natija egasiga Telegramda keladi, jurnal: `deploy/zaxira/yangilash.txt`, xato matni: `deploy/zaxira/yangilash_xato.txt`.

## Tayyor fayllar

PDF va ZIP nusxalari `data/media/word_native/cache` da turadi, 3 GB dan oshsa eng uzoq ishlatilmagani o'chadi
(`CACHE_LIMIT_MB`). Ular o'chsa, qayta tayyorlanadi, ma'lumot yo'qolmaydi.

## Orqaga qaytish

`python deploy/kochirish.py qaytish ubuntu@IP`, keyin `internetga_chiqarish.bat`. Kompyuterdagi baza o'zgarmagani
uchun hammasi avvalgidek ochiladi. Serverda keyin yaratilgan testlar serverda qoladi.

## Serverdan serverga (sinov muddati tugashidan oldin)

Yangi serverga ham shu tartibda o'rnatiladi. `deploy/.env` dagi `SECRET_KEY`, parol va bot sozlamalari eskisidan
olinadi, `SAYT` esa yangi manzil bo'ladi. Keyin `nusxa ubuntu@ESKI ubuntu@YANGI` va `yakun ubuntu@ESKI ubuntu@YANGI`.
Ma'lumot eski serverdan olinadi, kompyuterdagi eski nusxadan emas. Bot tugmasi yangi manzilga o'zi o'tadi, brauzerda
saqlangan eski havola esa ishlamay qoladi. Eski server o'chirilishidan oldin zaxira kompyuterga olinadi.

## Botni faqat bitta joy boshqaradi

Ko'chishda `tools/bot_serverda.txt` paydo bo'ladi, u turganda kompyuterdagi `internet_xizmati.py` yoqilmaydi.
Serverda bot `bot` profili bilan alohida yoqiladi, shuning uchun sinov paytida u ishlamaydi.

## Ko'chgandan keyin localhost

Localhost va server ikki alohida baza: birida yaratilgan test ikkinchisida ko'rinmaydi, bot faqat serverdagi
testlarni yuboradi. Kerakli test `.testgen` fayli orqali o'tkaziladi.
