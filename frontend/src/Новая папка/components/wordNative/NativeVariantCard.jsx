import { useMemo } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  ActionIcon,
  Badge,
  Box,
  Button,
  Card,
  Divider,
  Group,
  SimpleGrid,
  Stack,
  Text,
  ThemeIcon,
  Tooltip,
} from "@mantine/core";
import {
  IconDownload,
  IconFileText,
  IconKey,
  IconPlayerPlay,
} from "@tabler/icons-react";

import { apiUrl } from "../../api/client";

function normalizeAnswerKey(answerKey) {
  if (!answerKey || typeof answerKey !== "object") {
    return [];
  }

  return Object.entries(answerKey)
    .map(([questionNumber, answer]) => ({
      questionNumber: Number(questionNumber),
      answer: String(answer || "").trim().toUpperCase(),
    }))
    .filter((item) => Number.isFinite(item.questionNumber) && item.questionNumber > 0)
    .sort((a, b) => a.questionNumber - b.questionNumber);
}

export default function NativeVariantCard({ variant, testId: propTestId }) {
  const navigate = useNavigate();
  const params = useParams();

  const testId = propTestId || params.testId || params.id || variant?.native_test;
  const answerItems = useMemo(
    () => normalizeAnswerKey(variant?.answer_key),
    [variant?.answer_key]
  );

  const downloadUrl =
    variant?.download_url ||
    (variant?.id ? apiUrl(`/word-native/variants/${variant.id}/download/`) : "#");

  const canSolveOnline = Boolean(testId && variant?.id);

  function openOnlineTest() {
    if (!canSolveOnline) return;
    navigate(`/dashboard/${testId}/online/${variant.id}`);
  }

  return (
    <Card className="glass-card" radius="xl" p="lg" withBorder>
      <Stack gap="md">
        <Group justify="space-between" align="flex-start" wrap="nowrap">
          <Group align="flex-start" gap="md" wrap="nowrap">
            <ThemeIcon size={50} radius="xl" variant="filled" color="cyan">
              <IconFileText size={25} />
            </ThemeIcon>

            <Box>
              <Text fw={800} size="lg">
                Variant {variant?.variant_number}
              </Text>
              <Text size="sm" c="dimmed">
                Test varianti va javob kaliti
              </Text>
            </Box>
          </Group>

          <Tooltip label="DOCX yuklab olish">
            <ActionIcon
              component="a"
              href={downloadUrl}
              target="_blank"
              rel="noreferrer"
              variant="light"
              color="blue"
              radius="xl"
              size="lg"
            >
              <IconDownload size={20} />
            </ActionIcon>
          </Tooltip>
        </Group>

        <Box>
          <Group gap="xs" mb="sm">
            <ThemeIcon size={34} radius="md" variant="light" color="green">
              <IconKey size={18} />
            </ThemeIcon>
            <Text fw={800}>To‘g‘ri javoblar</Text>
          </Group>

          {answerItems.length ? (
            <Group gap={8} align="center">
              {answerItems.map((item) => (
                <Badge
                  key={item.questionNumber}
                  color="green"
                  variant="light"
                  radius="md"
                  size="lg"
                  styles={{ label: { textTransform: "none" } }}
                >
                  {item.questionNumber}: {item.answer || "-"}
                </Badge>
              ))}
            </Group>
          ) : (
            <Text size="sm" c="dimmed">
              Javob kaliti topilmadi.
            </Text>
          )}
        </Box>

        <Divider />

        <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="sm">
          <Button
            radius="xl"
            size="md"
            leftSection={<IconPlayerPlay size={18} />}
            onClick={openOnlineTest}
            disabled={!canSolveOnline}
          >
            Testni ishlash
          </Button>

          <Button
            component="a"
            href={downloadUrl}
            target="_blank"
            rel="noreferrer"
            radius="xl"
            size="md"
            variant="light"
            leftSection={<IconDownload size={18} />}
          >
            DOCX yuklash
          </Button>
        </SimpleGrid>
      </Stack>
    </Card>
  );
}