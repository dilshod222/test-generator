import { Button, Card, Stack, Text, Title } from "@mantine/core";

import { BubbleRow } from "./Bubbles";

export default function EmptyState({
  title,
  description,
  buttonLabel,
  onButtonClick,
}) {
  return (
    <Card className="glass-card empty-state" radius="xl" p="xl">
      <Stack align="center" py="xl" gap="lg">
        <BubbleRow filledIndex={2} size={40} />

        <Stack gap={6} align="center">
          <Title order={3} ta="center">
            {title}
          </Title>
          <Text c="dimmed" ta="center" maw={480}>
            {description}
          </Text>
        </Stack>

        {buttonLabel ? (
          <Button size="md" radius="xl" onClick={onButtonClick}>
            {buttonLabel}
          </Button>
        ) : null}
      </Stack>
    </Card>
  );
}
