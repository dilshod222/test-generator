import StudentNameEditor, { StudentNameButton } from "./StudentNameEditor";
import { useState } from "react";
import { useMediaQuery } from "@mantine/hooks";
import { formatAnswerKey } from "../../utils/answerKey";
import {
  Badge,
  Button,
  Collapse,
  Divider,
  Box,
  Card,
  Group,
  Menu,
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

function getIdNumber(result) {
  const rawId =
    result.detected_id_number ||
    result.student_id_number ||
    result.variant?.student_id_number ||
    null;

  if (!rawId) {
    return "-";
  }

  return String(rawId).padStart(4, "0");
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
  if (item.status === "correct") return "green";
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

function StudentAnswerChips({ result, onCorrectAnswerChange }) {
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

        const choices = [
          ["A", "A"], ["B", "B"], ["C", "C"], ["D", "D"],
          ["BLANK", "Bo‘sh"], ["MULTIPLE", "Bir nechta"],
        ];

        return (
          <Menu key={`${result.id || result.file_name}-student-${item.question_number}`} position="bottom-start" withinPortal>
            <Menu.Target>
              <Badge
                component="button"
                type="button"
                color={getAnswerColor(item)}
                variant={isSpecial ? "filled" : "light"}
                radius="xl"
                size="md"
                title={item.manually_corrected ? "Qo‘lda tuzatilgan. O‘zgartirish uchun bosing." : "Javobni tuzatish uchun bosing."}
                style={{ cursor: "pointer", textTransform: "none", fontWeight: 800 }}
              >
                {item.question_number}-{answer}{item.manually_corrected ? " ✎" : ""}
              </Badge>
            </Menu.Target>
            <Menu.Dropdown>
              <Menu.Label>{item.question_number}-savol javobini tuzatish</Menu.Label>
              {choices.map(([value, label]) => (
                <Menu.Item
                  key={value}
                  disabled={answer === value}
                  onClick={() => onCorrectAnswerChange?.(result, item.question_number, value)}
                >
                  {label}
                </Menu.Item>
              ))}
              {item.manually_corrected ? (
                <Menu.Item onClick={() => onCorrectAnswerChange?.(result, item.question_number, "AUTO")}>Skan javobini tiklash</Menu.Item>
              ) : null}
            </Menu.Dropdown>
          </Menu>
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
          {item.question_number}-{formatAnswerKey(item.correct_answer)}
        </Badge>
      ))}
    </Group>
  );
}

function ResultRow({ result, onCorrectAnswerChange, onEditName }) {
  const isOk = result.status === "ok";

  return (
    <Table.Tr>
      <Table.Td>
        <Group gap="md" wrap="nowrap">
          <ResultStatusIcon result={result} />

          <Box>
            <StudentNameButton result={result} onEdit={onEditName} />

            {result.error_message ? (
              <Text size="xs" c="red" mt={3}>
                {result.error_message}
              </Text>
            ) : (
              <Text size="xs" c="dimmed" mt={3}>Tekshirildi</Text>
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
        <Badge
          color={isOk ? "cyan" : "gray"}
          variant="light"
          radius="xl"
          size="lg"
        >
          ID {getIdNumber(result)}
        </Badge>
      </Table.Td>

      <Table.Td>
        <ScoreBadge result={result} />
      </Table.Td>

      <Table.Td>
        <StudentAnswerChips result={result} onCorrectAnswerChange={onCorrectAnswerChange} />
      </Table.Td>

      <Table.Td>
        <CorrectAnswerChips result={result} />
      </Table.Td>
    </Table.Tr>
  );
}

// Telefon uchun: har bir varaq alohida karta ko'rinishida.
function ResultCard({ result, onCorrectAnswerChange, onEditName }) {
  const isOk = result.status === "ok";
  const [showAnswers, setShowAnswers] = useState(false);

  return (
    <Card withBorder radius="lg" p="sm">
      <Stack gap={8}>
        <Group gap="sm" wrap="nowrap" align="flex-start">
          <ResultStatusIcon result={result} />
          <Box style={{ flex: 1, minWidth: 0 }}>
            <StudentNameButton result={result} onEdit={onEditName} />
            {result.error_message ? (
              <Text size="xs" c="red" mt={2}>
                {result.error_message}
              </Text>
            ) : null}
          </Box>
        </Group>

        {isOk ? <ScoreBadge result={result} /> : null}

        <Group gap={6}>
          <Badge color={isOk ? "blue" : "gray"} variant="light" radius="xl">
            Variant {getVariantNumber(result)}
          </Badge>
          <Badge color={isOk ? "cyan" : "gray"} variant="light" radius="xl">
            ID {getIdNumber(result)}
          </Badge>
        </Group>

        <Button
          variant="light"
          size="xs"
          radius="xl"
          onClick={() => setShowAnswers((value) => !value)}
        >
          {showAnswers ? "Javoblarni yashirish" : "Javoblarni ko‘rish / tuzatish"}
        </Button>

        <Collapse in={showAnswers}>
          <Stack gap={8} pt={4}>
            <Text size="xs" fw={700} c="dimmed">
              O‘quvchi javoblari · tuzatish uchun bosing
            </Text>
            <StudentAnswerChips result={result} onCorrectAnswerChange={onCorrectAnswerChange} />
            <Divider />
            <Text size="xs" fw={700} c="dimmed">
              To‘g‘ri javoblar
            </Text>
            <CorrectAnswerChips result={result} />
          </Stack>
        </Collapse>
      </Stack>
    </Card>
  );
}

export default function ScanResultsTable({ results = [], onCorrectAnswerChange, onNameSaved }) {
  const isPhone = useMediaQuery("(max-width: 760px)");
  const [editingId, setEditingId] = useState(null);
  const editingIndex = results.findIndex((item) => item.id === editingId);
  const editing = results[editingIndex];
  const nextIndex = results.findIndex((item, index) => index > editingIndex && item.student_name_needs_review);
  const pendingIndex = results.findIndex((item) => item.student_name_needs_review);
  const editor = editing ? (
    <StudentNameEditor key={editing.id} result={editing} onSaved={onNameSaved}
      position={editingIndex + 1} total={results.length} hasNext={nextIndex >= 0}
      onClose={() => setEditingId(null)}
      onAdvance={() => setEditingId(nextIndex >= 0 ? results[nextIndex].id : null)} />
  ) : null;


  if (!results.length) {
    return null;
  }

  if (isPhone) {
    return (
      <Card className="glass-card fade-in-up" radius="xl" p="md">
        <Stack gap="sm">
          <Box>
            <Title order={3}>Tekshiruv natijalari</Title>
            <Text c="dimmed" size="sm">
              Javobni tuzatish uchun kartani oching va belgini bosing.
            </Text>
          </Box>
          {pendingIndex >= 0 && <Button onClick={() => setEditingId(results[pendingIndex].id)}>F.I.Sh.larni ketma-ket kiritish</Button>}
          {results.map((result) => (
            <ResultCard
              key={result.id || result.file_name}
              result={result}
              onCorrectAnswerChange={onCorrectAnswerChange}
              onEditName={setEditingId}
            />
          ))}
          {editor}
        </Stack>
      </Card>
    );
  }

  return (
    <Card className="glass-card fade-in-up" radius="xl" p="lg">
      <Stack gap="md">
        <Group justify="space-between" align="flex-start">
          <Box>
            <Title order={3}>Tekshiruv natijalari</Title>
            <Text c="dimmed" size="sm">
              Javob belgisini bosing va o‘quvchi javobini qo‘lda tuzating. Natija darhol qayta hisoblanadi.
            </Text>
          </Box>

          <ThemeIcon size={46} radius="xl" color="blue" variant="light">
            <IconCircleCheck size={24} />
          </ThemeIcon>
        </Group>

        {pendingIndex >= 0 && <Button w="fit-content" onClick={() => setEditingId(results[pendingIndex].id)}>F.I.Sh.larni ketma-ket kiritish</Button>}
        {editor}
        <ScrollArea>
          <Table
            withTableBorder
            withColumnBorders
            highlightOnHover
            verticalSpacing="lg"
            horizontalSpacing="md"
            miw={1360}
          >
            <Table.Thead>
              <Table.Tr>
                <Table.Th style={{ width: 250 }}>O‘quvchi</Table.Th>
                <Table.Th style={{ width: 130 }}>Variant</Table.Th>
                <Table.Th style={{ width: 120 }}>ID</Table.Th>
                <Table.Th style={{ width: 190 }}>Natija</Table.Th>
                <Table.Th>O‘quvchi javoblari · tahrirlash uchun bosing</Table.Th>
                <Table.Th>To‘g‘ri javoblar</Table.Th>
              </Table.Tr>
            </Table.Thead>

            <Table.Tbody>
              {results.map((result) => (
                <ResultRow key={result.id || result.file_name} result={result} onCorrectAnswerChange={onCorrectAnswerChange} onEditName={setEditingId} />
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