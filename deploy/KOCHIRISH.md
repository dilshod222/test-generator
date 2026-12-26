# Saytni va botni doimiy serverga ko'chirish

Server: Ubuntu 24.04, Arm yoki Intel, 2 CPU, 4 GB+ RAM, 50 GB+ disk. Oracle panelida 80 va 443-portlar ochiq
(Security List) va IP manzil doimiy (Reserved public IP) bo'lishi shart: IP o'zgarsa, sayt manzili ham o'zgaradi.

## Nima ko'chadi (26.12.2026 holati)

| | Hajmi | |
|---|---|---|
| Baza | 400 MB, siqilganda ~260 MB | hisoblar, testlar, kalitlar, natijalar |
| Word fayllar | ~1100 MB, 3170 ta | oldindan yuboriladi, sayt ishlab turadi |
| PDF/ZIP keshi | 357 MB | yuborilmaydi, server qayta tayyorlaydi |

## Tartib

1. **O'rnatish** (sayt to'xtamaydi). Kod `/opt/test-generator` ga, `deploy/env.namuna` asosida `deploy/.env`.
   `TELEGRAM_BOT_TOKEN` hozircha bo'sh. Keyin `sudo bash deploy/ornatish.sh`.
2. **Haqiqiy testlarni solishtirish** (egasi rozi bo'lgach). `python deploy/kochirish.py nusxa ubuntu@IP`, keyin
   bir necha testning PDF'i Word natijasi bilan solishtiriladi: formulalar, rasmlar, 2 bet.
3. **Ko'chish**. `deploy/.env` ga bot tokeni yoziladi, kompyuterdagi sayt oynasi yopiladi,
   `python deploy/kochirish.py yakun ubuntu@IP`. Baza yaxlitligi va qatorlar soni solishtiriladi, farq bo'lsa to'xtaydi.
   Bot tugmasi doimiy manzilga o'tadi. Uzilish: asosan ~260 MB yuborish vaqti (10 Mbit/s da ~4 daqiqa) va ishga tushish.
4. **Tekshirish**. Havola brauzerda, test yaratish, botdan 3 ta fayl, skaner, serverni qayta yoqish.
5. **Zaxira**. Serverda har kuni 03:30 da (oxirgi 7 kun). Kompyuterga: `deploy/zaxirani_olish.ps1 -Server ubuntu@IP`.

## Orqaga qaytish

`python deploy/kochirish.py qaytish ubuntu@IP`, keyin `internetga_chiqarish.bat`. Kompyuterdagi baza va fayllar
o'chirilmagani uchun sayt ko'chishdan oldingi holatda ochiladi. Serverda keyin yaratilgan testlar `.testgen` bilan olinadi.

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
