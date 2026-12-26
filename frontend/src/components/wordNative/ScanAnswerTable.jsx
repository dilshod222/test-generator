import { formatAnswerKey } from "../../utils/answerKey";
import { useState } from "react";
import {
  Badge,
  Box,
  Button,
  Card,
  Collapse,
  Group,
  Paper,
  ScrollArea,
  Stack,
  Table,
  Text,
  ThemeIcon,
  Title,
} from "@mantine/core";
import {
  IconChevronDown,
  IconChevronUp,
  IconFileCheck,
  IconFileX,
} from "@tabler/icons-react";

function getVariantNumber(result) {
  return result.variant_number || result.detected_variant_number || "-";
}

function getScoreText(result) {
  const correct = Number(result.correct_count || 0);
  const total = Number(result.total_questions || 0);

  if (!total) {
    return `${correct}`;
  }

  return `${correct}/${total}`;
}

function getAnswerColor(item) {
  if (item.status === "correct") {
    return "green";
  }

  if (item.status === "blank") {
    return "yellow";
  }

  if (item.status === "multiple") {
    return "orange";
  }

  return "red";
}

function normalizeAnswer(value) {
  if (!value || value === "BLANK") {
    return "BLANK";
  }

  if (value === "MULTIPLE") {
    return "MULTIPLE";
  }

  return value;
}

function AnswerChip({ children, color = "blue" }) {
  return (
    <Badge
      color={color}
      variant="filled"
      radius="xl"
      size="md"
      style={{ textTransform: "none" }}
    >
      {children}
    </Badge>
  );
}

function StatusBadge({ result }) {
  const isOk = result.status === "ok";

  return (
    <Badge color={isOk ? "green" : "red"} variant="filled" radius="md">
      {isOk ? "OK" : "XATO"}
    </Badge>
  );
}

function QuestionDetailsTable({ details = [] }) {
  if (!details.length) {
    return (
      <Text c="dimmed" size="sm">
        Savollar bo‘yicha tafsilot topilmadi.
      </Text>
    );
  }

  return (
    <ScrollArea>
      <Table
        withTableBorder
        withColumnBorders
        striped
        highlightOnHover
        verticalSpacing={6}
        horizontalSpacing="sm"
        fz="sm"
        miw={620}
      >
        <Table.Thead>
          <Table.Tr>
            <Table.Th style={{ width: 70 }}>№</Table.Th>
            <Table.Th>O‘quvchi javobi</Table.Th>
            <Table.Th>To‘g‘ri javob</Table.Th>
            <Table.Th style={{ width: 130 }}>Holat</Table.Th>
          </Table.Tr>
        </Table.Thead>

        <Table.Tbody>
          {details.map((item) => (
            <Table.Tr key={item.question_number}>
              <Table.Td>{item.question_number}</Table.Td>

              <Table.Td>
                <Badge color="blue" variant="light">
                  {normalizeAnswer(item.student_answer)}
                </Badge>
              </Table.Td>

              <Table.Td>
                <Badge color="green" variant="light">
                  {formatAnswerKey(item.correct_answer)}
                </Badge>
              </Table.Td>

              <Table.Td>
                <Badge color={getAnswerColor(item)} variant="light">
                  {item.status_label || item.status}
                </Badge>
              </Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </ScrollArea>
  );
}

function AnswerComparisonBlock({ result }) {
  const details = result.question_details || [];

  if (!details.length) {
    return (
      <Text c="dimmed" size="sm">
        Javoblar ro‘yxati topilmadi.
      </Text>
    );
  }

  return (
    <Stack gap="md">
      <Group align="flex-start" gap="xl">
        <Box style={{ flex: 1 }}>
          <Text fw={800} size="sm" mb="xs">
            O‘quvchi belgilagan javoblari:
          </Text>

          <Group gap={6}>
            {details.map((item) => (
              <AnswerChip
                key={`student-${item.question_number}`}
                color={getAnswerColor(item)}
              >
                {item.question_number}-{normalizeAnswer(item.student_answer)}
              </AnswerChip>
            ))}
          </Group>
        </Box>

        <Box style={{ flex: 1 }}>
          <Text fw={800} size="sm" mb="xs">
            Bazadagi to‘g‘ri javoblar:
          </Text>

          <Group gap={6}>
            {details.map((item) => (
              <AnswerChip
                key={`correct-${item.question_number}`}
                color="blue"
              >
                {item.question_number}-{formatAnswerKey(item.correct_answer)}
              </AnswerChip>
            ))}
          </Group>
        </Box>
      </Group>
    </Stack>
  );
}

function ResultRow({ result }) {
  const [opened, setOpened] = useState(false);

  const isOk = result.status === "ok";
  const details = result.question_details || [];

  return (
    <>
      <Table.Tr>
        <Table.Td>
          <Group gap="sm" wrap="nowrap">
            <ThemeIcon
              size={36}
              radius="xl"
              color={isOk ? "green" : "red"}
              variant="light"
            >
              {isOk ? <IconFileCheck size={20} /> : <IconFileX size={20} />}
            </ThemeIcon>

            <Box>
              <Text fw={800}>{result.file_name || "Scan fayl"}</Text>

              {result.error_message ? (
                <Text size="xs" c="red">
                  {result.error_message}
                </Text>
              ) : null}
            </Box>
          </Group>
        </Table.Td>

        <Table.Td>Variant {getVariantNumber(result)}</Table.Td>

        <Table.Td>
          <StatusBadge result={result} />
        </Table.Td>

        <Table.Td>
          <Text fw={800}>{getScoreText(result)}</Text>
        </Table.Td>

        <Table.Td>
          <Text>{Number(result.score_percent || 0).toFixed(1)}%</Text>
        </Table.Td>

        <Table.Td>
          <Group gap={5}>
            {details
              .filter((item) => item.status === "correct")
              .map((item) => (
                <Badge
                  key={item.question_number}
                  color="green"
                  variant="filled"
                  radius="xl"
                >
                  {item.question_number}
                </Badge>
              ))}
          </Group>
        </Table.Td>

        <Table.Td>
          <Group gap={5}>
            {details
              .filter((item) => item.status !== "correct")
              .map((item) => (
                <Badge
                  key={item.question_number}
                  color={getAnswerColor(item)}
                  variant="light"
                  radius="xl"
                >
                  {item.question_number}
                </Badge>
              ))}
          </Group>
        </Table.Td>

        <Table.Td>
          <Text fw={800}>
            {Number(result.blank_count || 0) + Number(result.multiple_count || 0)}
          </Text>

          <Text size="xs" c="dimmed">
            Bo‘sh: {result.blank_count || 0} · 2 ta:{" "}
            {result.multiple_count || 0}
          </Text>
        </Table.Td>

        <Table.Td>
          <Button
            size="xs"
            radius="xl"
            variant="light"
            rightSection={
              opened ? <IconChevronUp size={14} /> : <IconChevronDown size={14} />
            }
            onClick={() => setOpened((current) => !current)}
          >
            Tafsilot
          </Button>
        </Table.Td>
      </Table.Tr>

      <Table.Tr>
        <Table.Td colSpan={9} p={0}>
          <Collapse in={opened}>
            <Paper radius={0} p="md" bg="gray.0">
              <Stack gap="md">
                <AnswerComparisonBlock result={result} />
                <QuestionDetailsTable details={details} />
              </Stack>
            </Paper>
          </Collapse>
        </Table.Td>
      </Table.Tr>
    </>
  );
}

export default function ScanResultsTable({ results = [] }) {
  if (!results.length) {
    return null;
  }

  return (
    <Card className="glass-card fade-in-up" radius="xl" p="lg">
      <Stack gap="md">
        <Box>
          <Title order={3}>Tekshiruv natijalari</Title>

          <Text c="dimmed" size="sm">
            Har bir fayl bo‘yicha umumiy natija va javoblar solishtirmasi.
          </Text>
        </Box>

        <ScrollArea>
          <Table
            withTableBorder
            withColumnBorders
            striped
            highlightOnHover
            verticalSpacing="md"
            horizontalSpacing="sm"
            miw={1180}
          >
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Fayl</Table.Th>
                <Table.Th style={{ width: 110 }}>Variant</Table.Th>
                <Table.Th style={{ width: 90 }}>Status</Table.Th>
                <Table.Th style={{ width: 90 }}>Natija</Table.Th>
                <Table.Th style={{ width: 90 }}>Foiz</Table.Th>
                <Table.Th>To‘g‘ri savollar</Table.Th>
                <Table.Th>Xato savollar</Table.Th>
                <Table.Th style={{ width: 130 }}>Bo‘sh / 2 ta</Table.Th>
                <Table.Th style={{ width: 110 }}>Amal</Table.Th>
              </Table.Tr>
            </Table.Thead>

            <Table.Tbody>
              {results.map((result) => (
                <ResultRow key={result.id || result.file_name} result={result} />
              ))}
            </Table.Tbody>
          </Table>
        </ScrollArea>
      </Stack>
    </Card>
  );
}