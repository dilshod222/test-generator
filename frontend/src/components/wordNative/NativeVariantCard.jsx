import { formatAnswerKey, isAnswerKeyReady } from "../../utils/answerKey";
import { useMemo } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  ActionIcon,
  Box,
  Button,
  Card,
  Divider,
  Group,
  SimpleGrid,
  Stack,
  Text,
  Tooltip,
} from "@mantine/core";
import {
  IconDownload,
  IconKey,
  IconPlayerPlay,
} from "@tabler/icons-react";

import { Bubble } from "../ui/Bubbles";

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

  const canSolveOnline = Boolean(testId && variant?.id && answerItems.length && answerItems.every(item => isAnswerKeyReady(item.answer)));

  function openOnlineTest() {
    if (!canSolveOnline) return;
    navigate(`/dashboard/${testId}/online/${variant.id}`);
  }

  return (
    <Card className="glass-card" radius="xl" p="lg">
      <Stack gap="md">
        <Group justify="space-between" align="flex-start" wrap="nowrap">
          <Group align="flex-start" gap="md" wrap="nowrap">
            <div className="variant-tile">{variant?.variant_number}</div>

            <Box>
              <Text fw={700} size="lg" ff="var(--font-display)">
                Variant {variant?.variant_number}
              </Text>

              {variant?.student_id_number || variant?.student_full_name ? (
                <Text size="sm" c="dimmed">
                  ID: {variant?.student_id_number ? String(variant.student_id_number).padStart(4, "0") : "-"}
                  {variant?.student_full_name ? ` · ${variant.student_full_name}` : ""}
                </Text>
              ) : (
                <Text size="sm" c="dimmed">
                  Test varianti va javob kaliti
                </Text>
              )}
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
            <IconKey size={18} />
            <Text fw={700}>To‘g‘ri javoblar</Text>
          </Group>

          {answerItems.length ? (
            <div className="key-grid">
              {answerItems.map((item) => (
                <span className="key-chip" key={item.questionNumber}>
                  {item.questionNumber}
                  <Bubble filled size={26}>
                    {formatAnswerKey(item.answer)}
                  </Bubble>
                </span>
              ))}
            </div>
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
