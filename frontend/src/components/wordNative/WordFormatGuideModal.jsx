import { Alert, Code, Modal, Stack, Text, Title } from "@mantine/core";

export default function WordFormatGuideModal({ opened, onClose }) {
  return <Modal opened={opened} onClose={onClose} title="Word yoki PDF faylni tayyorlash" size="lg">
    <Stack>
      <Title order={4}>1. Oddiy raqamlangan test</Title>
      <Code block>{`1.Ifodaning qiymatini toping: 24 : 6 + 3 · 5. A)19 B)15 C)12 D)9

2. Keyingi savol matni.
A) Birinchi javob
B) Ikkinchi javob
C) Uchinchi javob
D) To‘rtinchi javob`}</Code>
      <Text size="sm">Savol raqamidan keyingi bo‘sh joy ixtiyoriy: 1.Savol yoki 1. Savol.
        Javoblar A), B), C), D) tartibida bo‘lsin. Savol va barcha javoblarni Enter bosmasdan bir qatorda yozish mumkin.
        Javoblarni alohida satrlarda yozish ham mumkin. Har bir yangi savolni yangi satrdan boshlang.
        Formulalar, rasmlar va Wordning ikki ustunli sahifa joylashuvi qo‘llanadi.
        Har bir savol raqami fayl ichida yagona bo‘lsin.</Text>
      <Text size="sm">Savol ichida 1), 2), 3) yoki kichik harfli a), b), c) bandlar bo‘lishi mumkin.
        Ular savol matni sifatida saqlanadi. Javob variantlari bosh harfli A), B), C), D) bilan yoziladi.</Text>
      <Title order={4}>2. Jadval shaklidagi test</Title>
      <Text size="sm">Birinchi qatorda sarlavhalar: Savol matni | A | B | C | D | To‘g‘ri javob.
        Boshida qo‘shimcha № ustuni ham bo‘lishi mumkin. Har bir savol alohida qatorda yoziladi.</Text>
      <Title order={4}>3. PDF fayl</Title>
      <Text size="sm">PDF ham shu ikki ko‘rinishdan birida bo‘lsin. Formula va rasmli savollar PDFdagi ko‘rinishida olinadi.
        Qog‘ozdan skanerlangan yoki rasmga olingan PDF o‘qilmaydi.</Text>
      <Alert color="blue">To‘g‘ri javobni hozir kiritish shart emas. Jadvaldagi kalit ustunini ham bo‘sh qoldirishingiz mumkin.
        Avval variantlarni yarating va yuklab oling. Keyin test sahifasidagi “Javoblarni kiritish” tugmasi orqali
        original Word raqamlari bo‘yicha javoblarni saqlang.</Alert>
      <Text size="sm" c="dimmed">Eski .doc faylini o‘qish uchun kompyuterda Microsoft Word yoki LibreOffice o‘rnatilgan bo‘lishi kerak. .docx faylni esa to‘g‘ridan-to‘g‘ri yuklash mumkin. Oddiy formatda ichki jadvallar va Text Box ishlatmang.
        Savol matni ichida A), B), C), D) belgilarini javobdan boshqa maqsadda ishlatmang.
        Avtomatik ro‘yxatda savollar 1., javoblar A) dan boshlansin.</Text>
    </Stack>
  </Modal>;
}
