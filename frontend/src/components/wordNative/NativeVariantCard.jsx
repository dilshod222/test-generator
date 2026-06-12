import {
  Badge,
  Box,
  Card,
  Group,
  Stack,
  Text,
  ThemeIcon,
  Title,
} from "@mantine/core";
import {
  IconDownload,
  IconFileDescription,
  IconKey,
} from "@tabler/icons-react";

import { apiUrl } from "../../api/client";
import ActionButton from "../ui/ActionButton";

function normalizeAnswerKey(answerKey) {
  if (!answerKey) {
    return [];
  }

  if (Array.isArray(answerKey)) {
    return answerKey
      .map((answer, index) => ({
        questionNumber: index + 1,
        answer,
      }))
      .filter((item) => item.answer);
  }

  return Object.entries(answerKey)
    .map(([questionNumber, answer]) => ({
      questionNumber: Number(questionNumber),
      answer,
    }))
    .filter((item) => item.questionNumber && item.answer)
    .sort((a, b) => a.questionNumber - b.questionNumber);
}

export default function NativeVariantCard({ variant }) {
  const answers = normalizeAnswerKey(variant.answer_key);

  return (
    <Card className="glass-card fade-in-up" radius="xl" p="lg">
      <Stack gap="md">
        <Group justify="space-between" align="flex-start">
          <Group gap="sm">
            <ThemeIcon
              radius="xl"
              size={42}
              variant="gradient"
              gradient={{ from: "blue", to: "cyan" }}
            >
              <IconFileDescription size={22} />
            </ThemeIcon>

            <Box>
              <Title order={4}>Variant {variant.variant_number}</Title>
              <Text size="sm" c="dimmed">
                Test varianti va javob kaliti
              </Text>
            </Box>
          </Group>

          <ActionButton
            label="Variantni yuklab olish"
            color="blue"
            icon={<IconDownload size={18} />}
            onClick={(event) => {
              event.stopPropagation();
              window.open(
                apiUrl(`/word-native/variants/${variant.id}/download/`),
                "_blank"
              );
            }}
          />
        </Group>

        <Box>
          <Group gap="xs" mb="xs">
            <ThemeIcon size={28} radius="md" color="green" variant="light">
              <IconKey size={16} />
            </ThemeIcon>

            <Text fw={700} size="sm">
              To‘g‘ri javoblar
            </Text>
          </Group>

          {answers.length > 0 ? (
            <Group gap={6}>
              {answers.map((item) => (
                <Badge
                  key={`${variant.id}-${item.questionNumber}`}
                  variant="light"
                  color="green"
                  radius="md"
                >
                  {item.questionNumber}: {item.answer}
                </Badge>
              ))}
            </Group>
          ) : (
            <Text size="sm" c="dimmed">
              Javob kaliti topilmadi.
            </Text>
          )}
        </Box>
      </Stack>
    </Card>
  );
}
