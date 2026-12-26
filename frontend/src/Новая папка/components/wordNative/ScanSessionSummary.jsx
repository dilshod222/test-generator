import { Card, Group, SimpleGrid, Text, ThemeIcon, Title } from "@mantine/core";
import {
  IconAlertTriangle,
  IconChecks,
  IconFiles,
  IconTargetArrow,
  IconX,
} from "@tabler/icons-react";

function SummaryCard({ label, value, icon, color = "blue" }) {
  return (
    <Card className="glass-card fade-in-up" radius="xl" p="lg">
      <Group justify="space-between" align="center">
        <div>
          <Text c="dimmed" size="sm">
            {label}
          </Text>
          <Title order={3}>{value}</Title>
        </div>

        <ThemeIcon size={42} radius="xl" color={color} variant="light">
          {icon}
        </ThemeIcon>
      </Group>
    </Card>
  );
}

export default function ScanSessionSummary({ results = [] }) {
  const okCount = results.filter((item) => item.status === "ok").length;
  const errorCount = results.filter((item) => item.status !== "ok").length;

  const totalCorrect = results.reduce(
    (sum, item) => sum + Number(item.correct_count || 0),
    0
  );

  const totalWrong = results.reduce(
    (sum, item) => sum + Number(item.wrong_count || 0),
    0
  );

  return (
    <SimpleGrid cols={{ base: 1, sm: 2, md: 5 }}>
      <SummaryCard
        label="Fayllar"
        value={results.length}
        color="blue"
        icon={<IconFiles size={22} />}
      />

      <SummaryCard
        label="Tekshirildi"
        value={okCount}
        color="green"
        icon={<IconChecks size={22} />}
      />

      <SummaryCard
        label="Xatolik"
        value={errorCount}
        color="red"
        icon={<IconAlertTriangle size={22} />}
      />

      <SummaryCard
        label="Jami to‘g‘ri"
        value={totalCorrect}
        color="green"
        icon={<IconTargetArrow size={22} />}
      />

      <SummaryCard
        label="Jami xato"
        value={totalWrong}
        color="red"
        icon={<IconX size={22} />}
      />
    </SimpleGrid>
  );
}