import { ActionIcon, Badge, Box, Button, Card, Group, Menu, Stack, Text, Title } from "@mantine/core";
import { IconArchive, IconDownload, IconEdit, IconEye, IconFileText, IconFileTypePdf, IconRestore, IconTrash } from "@tabler/icons-react";

import ActionButton from "../ui/ActionButton";

export default function NativeTestCard({
  test,
  tone = 0,
  onOpen,
  onEdit,
  onDelete,
  onDownloadZip,
  onDownloadQuestions,
  onDownloadQuestionsOnly,
  onDownloadAnswerSheets,
  onDownloadBackup,
}) {
  function stopAndRun(event, callback) {
    event.stopPropagation();
    callback();
  }

  const variantCount = test.variant_count || test.variants_count || 0;

  return (
    <Card
      className={`tile tone-${tone % 5} clickable-card tile-in`}
      radius="xl"
      p="xl"
      onClick={onOpen}
      style={{ cursor: "pointer", "--i": tone }}
    >
      <Stack gap="md">
        <Group justify="space-between" align="flex-start" wrap="nowrap">
          <div className="tile__count">
            <strong>{test.question_count || 0}</strong>
            <span>savol</span>
          </div>

          <Group gap={6} wrap="nowrap">
            <Menu position="bottom-end" shadow="md" withinPortal>
              <Menu.Target>
                <ActionIcon
                  size="lg"
                  radius="xl"
                  color="teal"
                  variant="white"
                  aria-label="Yuklab olish"
                  onClick={(event) => event.stopPropagation()}
                >
                  <IconDownload size={18} />
                </ActionIcon>
              </Menu.Target>
              <Menu.Dropdown onClick={(event) => event.stopPropagation()}>
                <Menu.Item leftSection={<IconFileTypePdf size={17} />} onClick={(event) => stopAndRun(event, onDownloadQuestions)}>
                  Barcha savollarni titul bilan PDF yuklash
                </Menu.Item>
                <Menu.Item leftSection={<IconFileTypePdf size={17} />} onClick={(event) => stopAndRun(event, onDownloadQuestionsOnly)}>
                  Barcha savollarni titulsiz PDF yuklash
                </Menu.Item>
                <Menu.Item leftSection={<IconFileText size={17} />} onClick={(event) => stopAndRun(event, onDownloadAnswerSheets)}>
                  Titul varaqlarini PDF yuklab olish
                </Menu.Item>
                <Menu.Divider />
                <Menu.Item leftSection={<IconArchive size={17} />} onClick={(event) => stopAndRun(event, onDownloadZip)}>
                  ZIP qilib yuklab olish
                </Menu.Item>
                <Menu.Item leftSection={<IconRestore size={17} />} onClick={(event) => stopAndRun(event, onDownloadBackup)}>
                  Tiklash faylini yuklab olish
                </Menu.Item>
              </Menu.Dropdown>
            </Menu>
            <ActionButton
              label="Ochish"
              color="dark"
              variant="white"
              icon={<IconEye size={18} />}
              onClick={(event) => stopAndRun(event, onOpen)}
            />

            <ActionButton
              label="Tahrirlash"
              color="dark"
              variant="white"
              icon={<IconEdit size={18} />}
              onClick={(event) => stopAndRun(event, onEdit)}
            />

            <ActionButton
              label="O‘chirish"
              color="red"
              variant="white"
              icon={<IconTrash size={18} />}
              onClick={(event) => stopAndRun(event, onDelete)}
            />
          </Group>
        </Group>

        <Box>
          <Title order={4} lineClamp={2}>
            {test.title}
          </Title>

          <Text c="dimmed" size="sm" lineClamp={1} mt={6}>
            {test.subject || "Fan kiritilmagan"}
          </Text>
        </Box>

        <Group gap="xs">
          <Badge color="dark" variant="white">
            {variantCount} variant
          </Badge>

          <Badge color="dark" variant="white">
            {test.include_answer_sheet ? "Javob varaqasi bor" : "Varaqasiz"}
          </Badge>
        </Group>

        <Button
          className="desktop-only"
          color="dark"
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
