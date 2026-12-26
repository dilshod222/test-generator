import { Button, Card, Stack, Text, ThemeIcon, Title } from "@mantine/core";
import { IconFileText } from "@tabler/icons-react";

export default function EmptyState({
  title,
  description,
  buttonLabel,
  onButtonClick,
}) {
  return (
    <Card className="glass-card" radius="xl" p="xl">
      <Stack align="center" py="xl">
        <ThemeIcon
          size={72}
          radius="xl"
          variant="gradient"
          gradient={{ from: "blue", to: "cyan" }}
        >
          <IconFileText size={38} />
        </ThemeIcon>

        <Stack gap={4} align="center">
          <Title order={3}>{title}</Title>
          <Text c="dimmed" ta="center" maw={520}>
            {description}
          </Text>
        </Stack>

        {buttonLabel ? (
          <Button mt="sm" radius="xl" onClick={onButtonClick}>
            {buttonLabel}
          </Button>
        ) : null}
      </Stack>
    </Card>
  );
}
