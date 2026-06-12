import { Alert, Box, Paper, Table, Text, ThemeIcon, Group } from "@mantine/core";
import { IconInfoCircle, IconTable, IconFileTypeDocx } from "@tabler/icons-react";

export default function WordFileGuide() {
  const rows = [
    { col: "1-ustun", value: "Savol matni" },
    { col: "2-ustun", value: "A javob" },
    { col: "3-ustun", value: "B javob" },
    { col: "4-ustun", value: "C javob" },
    { col: "5-ustun", value: "D javob" },
    { col: "6-ustun", value: "To‘g‘ri javob (faqat A, B, C yoki D)" },
  ];

  return (
    <Paper
      shadow="sm"
      radius="xl"
      p="lg"
      withBorder
      style={{
        background:
          "linear-gradient(135deg, rgba(239,246,255,0.95) 0%, rgba(248,250,252,1) 100%)",
        borderColor: "#dbeafe",
      }}
    >
      <Group align="flex-start" mb="md">
        <ThemeIcon size={44} radius="xl" variant="light" color="blue">
          <IconFileTypeDocx size={24} />
        </ThemeIcon>

        <Box style={{ flex: 1 }}>
          <Text fw={800} size="lg">
            Qanday Word fayl yuklash kerak?
          </Text>

          <Text size="sm" c="dimmed" mt={4}>
            Fayl <b>.docx</b> formatda bo‘lishi kerak. Savollar Word ichida{" "}
            <b>jadval ko‘rinishida</b> beriladi.
          </Text>
        </Box>
      </Group>

      <Alert
        radius="lg"
        variant="light"
        color="blue"
        icon={<IconInfoCircle size={18} />}
        mb="md"
      >
        Tizim Word fayl ichidagi jadval ustunlarini quyidagi tartibda o‘qiydi.
        Jadval tuzilmasi o‘zgarsa importda xatolik chiqishi mumkin.
      </Alert>

      <Paper radius="lg" withBorder p="xs" bg="white">
        <Table
          striped
          highlightOnHover
          withTableBorder
          withColumnBorders
          verticalSpacing="sm"
          horizontalSpacing="md"
        >
          <Table.Thead>
            <Table.Tr>
              <Table.Th style={{ width: 180 }}>Ustun</Table.Th>
              <Table.Th>Ichidagi ma’lumot</Table.Th>
            </Table.Tr>
          </Table.Thead>

          <Table.Tbody>
            {rows.map((item) => (
              <Table.Tr key={item.col}>
                <Table.Td>
                  <Group gap="xs">
                    <ThemeIcon size={28} radius="md" variant="light" color="blue">
                      <IconTable size={16} />
                    </ThemeIcon>
                    <Text fw={600}>{item.col}</Text>
                  </Group>
                </Table.Td>

                <Table.Td>
                  <Text size="sm">{item.value}</Text>
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Paper>

      <Box
        mt="md"
        p="md"
        style={{
          borderRadius: "16px",
          background: "#f8fafc",
          border: "1px dashed #cbd5e1",
        }}
      >
        <Text fw={700} size="sm" mb={6}>
          Namuna mantiqi:
        </Text>

        <Text size="sm" c="dimmed">
          Har bir <b>qator</b> — bitta savol. Har bir <b>ustun</b> esa savolning
          tarkibiy qismlari.
        </Text>
      </Box>
    </Paper>
  );}