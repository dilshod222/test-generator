# TestGenerator: hajm o'sishini kamaytirish

Bu ZIP 2026-09-28 kuni `test_project` papkasidagi koddan tayyorlangan. ZIP ichidagi
papka tuzilishini saqlagan holda fayllarni loyihangizga ko'chiring. Bu to'liq
loyiha emas; faqat o'zgargan va yangi fayllar bor.

## Avval

1. Ilovani yoping.
2. `db.sqlite3` va `media` papkasini **birga** zaxiralang.
3. Agar `dist/TestGenerator/data` yoki `dist/TestGenerator/media` mavjud bo'lsa,
   ularni ham zaxiralang. `build_all.bat` endi shu papkalar turganda buildni
   to'xtatadi. Ularni xavfsiz joyga ko'chirib, builddan keyin yangi
   `dist/TestGenerator` ichiga qaytaring.
4. ZIPdagi fayllarni loyiha ildiziga, shu papka tuzilishini saqlab ko'chiring.

## Nima o'zgardi

- `TestGenerator.spec`: `db.sqlite3` va `media` yig'ilgan dastur ichiga qayta
  qo'shilmaydi. Ilova ishlash vaqtida ma'lumotlarni exe yonidagi `data` va
  `media` papkalarida saqlaydi.
- `build_all.bat`: eski `dist` ichida foydalanuvchi ma'lumotlari bo'lsa, ularni
  tasodifan o'chirib yubormaslik uchun build to'xtaydi.
- `api/views.py` va `exams/web_views/word_native.py`: tekshirilgan skan ZIP/rasmlari
  doimiy `media/word_native/scans` ga yozilmaydi. Natijalar va javoblar bazada
  saqlanaveradi. Avvalgi skan fayllari o'z joyida qoladi.
- `exams/apps.py` va yangi `exams/signals.py`: test, variant yoki skan sessiyasi
  o'chirilganda unga bog'langan fayl ham baza tranzaksiyasi muvaffaqiyatli
  tugagach o'chiriladi. Variantlar qayta yaratilganda ham eski DOCX fayllar
  qolib ketmaydi.
- `exams/web_views/word_native.py`: variantlarning hamma DOCXlari avval tayyorlanadi;
  shundan so'ng eskilari baza tranzaksiyasi ichida almashtiriladi. Tayyorlash
  xato bersa eski variantlar saqlanadi.
- `media_audit.py`: faqat o'qiydigan tekshiruv. Bazaga bog'lanmagan fayllar va
  yo'qolgan fayl havolalari sonini ko'rsatadi; hech narsani o'chirmaydi.

## Tekshirish

Loyiha ildizida `python media_audit.py` ni ishga tushiring. Keyin mavjud
testingizdan bir nechta variant yarating, ZIP yoki rasm yuklab tekshiring va
natijalar ochilishini tasdiqlang. Testni o'chirishni faqat zaxiradan keyin
tekshiring. So'ng `build_all.bat` bilan yangi `dist` yarating.

Eski, bazaga bog'lanmagan media fayllari bu ZIP orqali avtomatik o'chirilmaydi.
Ularni alohida tekshirish kerak. Bazada mavjud bo'lmagan fayllarga ishora
qiladigan yozuvlar ham bor; tozalashdan oldin ularni ko'rib chiqish muhim.

Yangi skan sessiyalarida `upload_file` maydoni bo'sh bo'ladi. Agar keyinchalik
o'sha asl ZIPni yana qayta tekshirish kerak bo'lsa, o'zingiz saqlagan asl
faylni qayta yuklaysiz.
