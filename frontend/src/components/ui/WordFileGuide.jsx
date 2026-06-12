import { Alert, List, Text } from "@mantine/core";
import { IconInfoCircle } from "@tabler/icons-react";

export default function WordFileGuide() {
  return (
    <Alert
      radius="lg"
      color="blue"
      variant="light"
      icon={<IconInfoCircle size={20} />}
      title="Qanday Word fayl yuklash kerak?"
    >
      <Text size="sm" mb="xs">
        Fayl <b>.docx</b> formatda bo‘lishi kerak. Word ichida savollar jadval
        ko‘rinishida beriladi.
      </Text>

      <List size="sm" spacing={4}>
        <List.Item>1-ustun: savol matni</List.Item>
        <List.Item>2-ustun: A javob</List.Item>
        <List.Item>3-ustun: B javob</List.Item>
        <List.Item>4-ustun: C javob</List.Item>
        <List.Item>5-ustun: D javob</List.Item>
        <List.Item>6-ustun: to‘g‘ri javob — faqat A, B, C yoki D</List.Item>
      </List>
    </Alert>
  );
}