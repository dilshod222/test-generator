import {
  Alert,
  Badge,
  Box,
  Button,
  Group,
  Modal,
  Paper,
  SimpleGrid,
  Table,
  Text,
  ThemeIcon,
  Title,
} from "@mantine/core";
import {
  IconAlertCircle,
  IconCheck,
  IconFileTypeDocx,
  IconInfoCircle,
  IconTable,
} from "@tabler/icons-react";

export default function WordFormatGuideModal({ opened, onClose }) {
  const columns = [
    { name: "T/R", description: "Tartib raqami" },
    { name: "TEST MATNI", description: "Savol matni" },
    { name: "A JAVOB", description: "A varianti" },
    { name: "B JAVOB", description: "B varianti" },
    { name: "C JAVOB", description: "C varianti" },
    { name: "D JAVOB", description: "D varianti" },
    { name: "TO‘G‘RI JAVOB", description: "A/B/C/D" },
  ];

  return (
    <Modal
      opened={opened}
      onClose={onClose}
      title={null}
      centered
      size="90%"
      radius="xl"
      overlayProps={{ blur: 3 }}
      styles={{
        content: {
          maxHeight: "92vh",
          overflow: "hidden",
        },
        body: {
          padding: "22px",
        },
      }}
    >
      <Box>
        <Group justify="space-between" align="flex-start" mb="md">
          <Group gap="sm">
            <ThemeIcon
              size={44}
              radius="xl"
              variant="gradient"
              gradient={{ from: "blue", to: "cyan" }}
            >
              <IconFileTypeDocx size={24} />
            </ThemeIcon>

            <Box>
              <Title order={3}>Word fayl qanday ko‘rinishda bo‘lishi kerak?</Title>
              <Text size="sm" c="dimmed">
                Yuklanadigan fayl <b>.docx</b> formatda va jadval shaklida bo‘lishi kerak.
              </Text>
            </Box>
          </Group>

          <Badge size="lg" color="blue" variant="light">
            .docx format
          </Badge>
        </Group>

        <SimpleGrid cols={{ base: 1, md: 2 }} spacing="md" mb="md">
          <Alert
            icon={<IconInfoCircle size={18} />}
            color="blue"
            radius="lg"
            variant="light"
          >
            Har bir qator — bitta savol. Har bir ustun — savolning alohida qismi.
          </Alert>

          <Alert
            icon={<IconAlertCircle size={18} />}
            color="yellow"
            radius="lg"
            variant="light"
          >
            Savolga rasm kerak bo‘lsa, rasm faqat <b>TEST MATNI</b> katagida bo‘lsin.
          </Alert>
        </SimpleGrid>

        <Paper radius="lg" withBorder p="xs" mb="md">
          <Table
            withTableBorder
            withColumnBorders
            striped
            highlightOnHover
            verticalSpacing={6}
            horizontalSpacing="xs"
            fz="sm"
          >
            <Table.Thead>
              <Table.Tr>
                <Table.Th>T/R</Table.Th>
                <Table.Th>TEST MATNI</Table.Th>
                <Table.Th>A JAVOB</Table.Th>
                <Table.Th>B JAVOB</Table.Th>
                <Table.Th>C JAVOB</Table.Th>
                <Table.Th>D JAVOB</Table.Th>
                <Table.Th>TO‘G‘RI JAVOB</Table.Th>
              </Table.Tr>
            </Table.Thead>

            <Table.Tbody>
              <Table.Tr>
                <Table.Td>1</Table.Td>
                <Table.Td>a; b; c sonlarining o‘rta arifmetigi 10 ga teng...</Table.Td>
                <Table.Td>2</Table.Td>
                <Table.Td>0</Table.Td>
                <Table.Td>-6</Table.Td>
                <Table.Td>-3</Table.Td>
                <Table.Td>
                  <Badge color="green" variant="light">B</Badge>
                </Table.Td>
              </Table.Tr>

              <Table.Tr>
                <Table.Td>2</Table.Td>
                <Table.Td>a va b sonlari uchun ifoda berilgan bo‘lsa, a · b = ?</Table.Td>
                <Table.Td>1</Table.Td>
                <Table.Td>-1</Table.Td>
                <Table.Td>1/2</Table.Td>
                <Table.Td>0</Table.Td>
                <Table.Td>
                  <Badge color="green" variant="light">D</Badge>
                </Table.Td>
              </Table.Tr>
            </Table.Tbody>
          </Table>
        </Paper>

        <SimpleGrid cols={{ base: 1, sm: 2, md: 4 }} spacing="xs" mb="md">
          {columns.map((column) => (
            <Paper key={column.name} radius="lg" p="sm" withBorder>
              <Group gap="xs" wrap="nowrap">
                <ThemeIcon size={28} radius="md" variant="light" color="blue">
                  <IconTable size={15} />
                </ThemeIcon>

                <Box>
                  <Text fw={700} size="sm">{column.name}</Text>
                  <Text size="xs" c="dimmed">{column.description}</Text>
                </Box>
              </Group>
            </Paper>
          ))}
        </SimpleGrid>

        <Alert icon={<IconCheck size={18} />} color="green" radius="lg" variant="light" mb="md">
          To‘g‘ri javob ustunida faqat <b>A</b>, <b>B</b>, <b>C</b> yoki <b>D</b> yoziladi.
        </Alert>

        <Group justify="flex-end">
          <Button radius="xl" size="md" onClick={onClose}>Tushunarli</Button>
        </Group>
      </Box>
    </Modal>
  );
}
