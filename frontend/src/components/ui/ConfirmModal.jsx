import { Button, Group, Modal, Stack, Text } from "@mantine/core";

export default function ConfirmModal({
  opened,
  title,
  message,
  confirmLabel = "Tasdiqlash",
  cancelLabel = "Bekor qilish",
  color = "red",
  loading = false,
  onClose,
  onConfirm,
}) {
  return (
    <Modal
      opened={opened}
      onClose={onClose}
      title={title}
      radius="xl"
      centered
      overlayProps={{ blur: 3 }}
    >
      <Stack gap="lg">
        <Text c="dimmed">{message}</Text>

        <Group justify="flex-end">
          <Button variant="light" radius="xl" onClick={onClose} disabled={loading}>
            {cancelLabel}
          </Button>

          <Button color={color} radius="xl" loading={loading} onClick={onConfirm}>
            {confirmLabel}
          </Button>
        </Group>
      </Stack>
    </Modal>
  );
}
