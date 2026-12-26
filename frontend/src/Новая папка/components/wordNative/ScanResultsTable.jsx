import {
  Badge,
  Box,
  Card,
  Group,
  ScrollArea,
  Stack,
  Table,
  Text,
  ThemeIcon,
  Title,
} from "@mantine/core";
import {
  IconAlertTriangle,
  IconCircleCheck,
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

function normalizeAnswer(value) {
  if (!value || value === "BLANK") {
    return "BLANK";
  }

  if (value === "MULTIPLE") {
    return "MULTIPLE";
  }

  return String(value).toUpperCase();
}

function getAnswerColor(item) {
  const answer = normalizeAnswer(item.student_answer);

  if (answer === "BLANK" || answer === "MULTIPLE") {
    return "yellow";
  }

  if (item.status === "correct") {
    return "green";
  }

  return "red";
}

function getStudentAnswers(result) {
  if (Array.isArray(result.question_details) && result.question_details.length > 0) {
    return result.question_details;
  }

  if (Array.isArray(result.detected_summary) && result.detected_summary.length > 0) {
    return result.detected_summary.map((item) => ({
      question_number: item.question_number,
      student_answer: item.answer,
      status: item.is_correct ? "correct" : "wrong",
    }));
  }

  if (result.detected_answers && typeof result.detected_answers === "object") {
    return Object.entries(result.detected_answers)
      .map(([questionNumber, answer]) => ({
        question_number: Number(questionNumber),
        student_answer: answer,
        status: "wrong",
      }))
      .sort((a, b) => a.question_number - b.question_number);
  }

  return [];
}

function getCorrectAnswers(result) {
  if (Array.isArray(result.question_details) && result.question_details.length > 0) {
    return result.question_details.map((item) => ({
      question_number: item.question_number,
      correct_answer: item.correct_answer,
    }));
  }

  if (Array.isArray(result.answer_key_summary) && result.answer_key_summary.length > 0) {
    return result.answer_key_summary.map((item) => ({
      question_number: item.question_number,
      correct_answer: item.answer,
    }));
  }

  if (result.answer_key && typeof result.answer_key === "object") {
    return Object.entries(result.answer_key)
      .map(([questionNumber, answer]) => ({
        question_number: Number(questionNumber),
        correct_answer: answer,
      }))
      .sort((a, b) => a.question_number - b.question_number);
  }

  return [];
}

function ResultStatusIcon({ result }) {
  const isOk = result.status === "ok";

  return (
    <ThemeIcon
      size={42}
      radius="xl"
      color={isOk ? "green" : "red"}
      variant="light"
    >
      {isOk ? <IconFileCheck size={22} /> : <IconFileX size={22} />}
    </ThemeIcon>
  );
}

function ScoreBadge({ result }) {
  const isOk = result.status === "ok";
  const correct = Number(result.correct_count || 0);
  const total = Number(result.total_questions || 0);
  const percent = Number(result.score_percent || 0);

  return (
    <Stack gap={3}>
      <Group gap="xs">
        <Text fw={900} size="lg">
          {getScoreText(result)}
        </Text>

        <Badge color={isOk ? "green" : "red"} variant="light" radius="xl">
          {isOk ? "TEKSHIRILDI" : "XATO"}
        </Badge>
      </Group>

      <Text size="xs" c="dimmed">
        {total ? `${correct} ta to‘g‘ri · ${percent.toFixed(1)}%` : "Natija yo‘q"}
      </Text>
    </Stack>
  );
}

function StudentAnswerChips({ result }) {
  const answers = getStudentAnswers(result);

  if (!answers.length) {
    return (
      <Text size="sm" c="dimmed">
        Belgilangan javoblar topilmadi.
      </Text>
    );
  }

  return (
    <Group gap={6}>
      {answers.map((item) => {
        const answer = normalizeAnswer(item.student_answer);
        const isSpecial = answer === "BLANK" || answer === "MULTIPLE";

        return (
          <Badge
            key={`${result.id || result.file_name}-student-${item.question_number}`}
            color={getAnswerColor(item)}
            variant={isSpecial ? "filled" : "light"}
            radius="xl"
            size="md"
            style={{
              textTransform: "none",
              fontWeight: 800,
            }}
          >
            {item.question_number}-{answer}
          </Badge>
        );
      })}
    </Group>
  );
}

function CorrectAnswerChips({ result }) {
  const answers = getCorrectAnswers(result);

  if (!answers.length) {
    return (
      <Text size="sm" c="dimmed">
        To‘g‘ri javoblar topilmadi.
      </Text>
    );
  }

  return (
    <Group gap={6}>
      {answers.map((item) => (
        <Badge
          key={`${result.id || result.file_name}-correct-${item.question_number}`}
          color="blue"
          variant="light"
          radius="xl"
          size="md"
          style={{
            textTransform: "none",
            fontWeight: 800,
          }}
        >
          {item.question_number}-{normalizeAnswer(item.correct_answer)}
        </Badge>
      ))}
    </Group>
  );
}

function ResultRow({ result }) {
  const isOk = result.status === "ok";

  return (
    <Table.Tr>
      <Table.Td>
        <Group gap="md" wrap="nowrap">
          <ResultStatusIcon result={result} />

          <Box>
            <Text fw={900}>{result.file_name || "Scan fayl"}</Text>

            {result.error_message ? (
              <Text size="xs" c="red" mt={3}>
                {result.error_message}
              </Text>
            ) : (
              <Text size="xs" c="dimmed" mt={3}>
                Fayl muvaffaqiyatli o‘qildi
              </Text>
            )}
          </Box>
        </Group>
      </Table.Td>

      <Table.Td>
        <Badge
          color={isOk ? "blue" : "gray"}
          variant="light"
          radius="xl"
          size="lg"
        >
          Variant {getVariantNumber(result)}
        </Badge>
      </Table.Td>

      <Table.Td>
        <ScoreBadge result={result} />
      </Table.Td>

      <Table.Td>
        <StudentAnswerChips result={result} />
      </Table.Td>

      <Table.Td>
        <CorrectAnswerChips result={result} />
      </Table.Td>
    </Table.Tr>
  );
}

export default function ScanResultsTable({ results = [] }) {
  if (!results.length) {
    return null;
  }

  return (
    <Card className="glass-card fade-in-up" radius="xl" p="lg">
      <Stack gap="md">
        <Group justify="space-between" align="flex-start">
          <Box>
            <Title order={3}>Tekshiruv natijalari</Title>
            <Text c="dimmed" size="sm">
              Fayl, variant, natija, o‘quvchi javoblari va bazadagi to‘g‘ri javoblar.
            </Text>
          </Box>

          <ThemeIcon size={46} radius="xl" color="blue" variant="light">
            <IconCircleCheck size={24} />
          </ThemeIcon>
        </Group>

        <ScrollArea>
          <Table
            withTableBorder
            withColumnBorders
            highlightOnHover
            verticalSpacing="lg"
            horizontalSpacing="md"
            miw={1250}
          >
            <Table.Thead>
              <Table.Tr>
                <Table.Th style={{ width: 250 }}>Fayl nomi</Table.Th>
                <Table.Th style={{ width: 130 }}>Variant</Table.Th>
                <Table.Th style={{ width: 190 }}>Natija</Table.Th>
                <Table.Th>Fayldagi javoblar</Table.Th>
                <Table.Th>To‘g‘ri javoblar</Table.Th>
              </Table.Tr>
            </Table.Thead>

            <Table.Tbody>
              {results.map((result) => (
                <ResultRow key={result.id || result.file_name} result={result} />
              ))}
            </Table.Tbody>
          </Table>
        </ScrollArea>

        <Group gap="xs">
          <Badge color="green" variant="light">
            Yashil — to‘g‘ri
          </Badge>

          <Badge color="red" variant="light">
            Qizil — noto‘g‘ri
          </Badge>

          <Badge color="yellow" variant="filled">
            BLANK / MULTIPLE
          </Badge>

          <Badge color="blue" variant="light">
            Ko‘k — bazadagi to‘g‘ri javob
          </Badge>

          <Badge color="gray" variant="light" leftSection={<IconAlertTriangle size={12} />}>
            Variant topilmasa to‘g‘ri javob bilan solishtirib bo‘lmaydi
          </Badge>
        </Group>
      </Stack>
    </Card>
  );
}