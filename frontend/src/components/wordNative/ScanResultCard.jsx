import {
  Alert,
  Badge,
  Box,
  Card,
  Group,
  Stack,
  Text,
  ThemeIcon,
  Title,
} from "@mantine/core";
import { IconAlertCircle, IconFileCheck, IconPercentage } from "@tabler/icons-react";

import ScanAnswerTable from "./ScanAnswerTable";

export default function ScanResultCard({ result }) {
  const isOk = result.status === "ok";

  return (
    <Card className="glass-card fade-in-up" radius="xl" p="lg">
      <Stack gap="md">
        <Group justify="space-between" align="flex-start">
          <Group gap="sm">
            <ThemeIcon
              size={44}
              radius="xl"
              variant="gradient"
              gradient={isOk ? { from: "green", to: "teal" } : { from: "red", to: "pink" }}
            >
              {isOk ? <IconFileCheck size={24} /> : <IconAlertCircle size={24} />}
            </ThemeIcon>

            <Box>
              <Title order={4}>{result.file_name || "Scan fayl"}</Title>
              <Text size="sm" c="dimmed">
                Variant: {result.variant_number || result.detected_variant_number || "aniqlanmadi"}
              </Text>
            </Box>
          </Group>

          <Badge color={isOk ? "green" : "red"} variant="light" size="lg">
            {isOk ? "Tekshirildi" : "Xatolik"}
          </Badge>
        </Group>

        {!isOk ? (
          <Alert color="red" radius="lg" icon={<IconAlertCircle size={18} />}>
            {result.error_message || "Tekshirishda xatolik yuz berdi."}
          </Alert>
        ) : (
          <>
            <Group gap="xs">
              <Badge color="green" variant="light">To‘g‘ri: {result.correct_count || 0}</Badge>
              <Badge color="red" variant="light">Noto‘g‘ri: {result.wrong_count || 0}</Badge>
              <Badge color="gray" variant="light">Bo‘sh: {result.blank_count || 0}</Badge>
              <Badge color="yellow" variant="light">2 ta javob: {result.multiple_count || 0}</Badge>
              <Badge color="blue" variant="light" leftSection={<IconPercentage size={12} />}>
                {result.score_percent || 0}%
              </Badge>
            </Group>

            <ScanAnswerTable details={result.question_details || []} />
          </>
        )}
      </Stack>
    </Card>
  );
}
