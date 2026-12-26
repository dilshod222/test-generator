import { Box, Group, Text, Title } from "@mantine/core";

export default function PageHeader({
  title,
  description,
  rightSection,
}) {
  return (
    <Group justify="space-between" align="flex-start" gap="lg">
      <Box>
        <Title order={2}>{title}</Title>

        {description ? (
          <Text c="dimmed" mt={4}>
            {description}
          </Text>
        ) : null}
      </Box>

      {rightSection ? <Box>{rightSection}</Box> : null}
    </Group>
  );
}
