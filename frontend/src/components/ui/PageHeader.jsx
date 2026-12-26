import { Box, Group, Text, Title } from "@mantine/core";

export default function PageHeader({
  title,
  description,
  rightSection,
}) {
  return (
    <Group
      className="page-header"
      justify="space-between"
      align="flex-end"
      gap="lg"
    >
      <Box maw={640}>
        <Title order={2}>{title}</Title>

        {description ? (
          <Text c="dimmed" mt={6}>
            {description}
          </Text>
        ) : null}
      </Box>

      {rightSection ? <Box>{rightSection}</Box> : null}
    </Group>
  );
}
