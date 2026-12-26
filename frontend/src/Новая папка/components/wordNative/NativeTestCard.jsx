import {
  Badge,
  Box,
  Button,
  Card,
  Group,
  Stack,
  Text,
  ThemeIcon,
  Title,
} from "@mantine/core";
import {
  IconEdit,
  IconEye,
  IconListCheck,
  IconTrash,
} from "@tabler/icons-react";

import ActionButton from "../ui/ActionButton";

export default function NativeTestCard({
  test,
  onOpen,
  onEdit,
  onDelete,
}) {
  function stopAndRun(event, callback) {
    event.stopPropagation();
    callback();
  }

  return (
    <Card
      className="glass-card clickable-card fade-in-up"
      radius="xl"
      p="lg"
      onClick={onOpen}
      style={{ cursor: "pointer" }}
    >
      <Stack gap="md">
        <Group justify="space-between" align="flex-start">
          <ThemeIcon
            size={48}
            radius="xl"
            variant="gradient"
            gradient={{ from: "indigo", to: "cyan" }}
          >
            <IconListCheck size={24} />
          </ThemeIcon>

          <Group gap={6}>
            <ActionButton
              label="Ochish"
              color="blue"
              icon={<IconEye size={18} />}
              onClick={(event) => stopAndRun(event, onOpen)}
            />

            <ActionButton
              label="Tahrirlash"
              color="yellow"
              icon={<IconEdit size={18} />}
              onClick={(event) => stopAndRun(event, onEdit)}
            />

            <ActionButton
              label="O‘chirish"
              color="red"
              icon={<IconTrash size={18} />}
              onClick={(event) => stopAndRun(event, onDelete)}
            />
          </Group>
        </Group>

        <Box>
          <Title order={4} lineClamp={2}>
            {test.title}
          </Title>

          <Text c="dimmed" size="sm" lineClamp={1} mt={4}>
            {test.subject || "Fan kiritilmagan"}
          </Text>
        </Box>

        <Group gap="xs">
          <Badge color="blue" variant="light">
            {test.question_count || 0} savol
          </Badge>

          <Badge variant="light">
            {test.variant_count || test.variants_count || 0} variant
          </Badge>

          <Badge color={test.include_answer_sheet ? "green" : "gray"} variant="light">
            {test.include_answer_sheet ? "Javob varaqasi bor" : "Varaqasiz"}
          </Badge>
        </Group>

        <Button
          variant="light"
          fullWidth
          radius="xl"
          onClick={(event) => stopAndRun(event, onOpen)}
        >
          Batafsil ko‘rish
        </Button>
      </Stack>
    </Card>
  );
}
