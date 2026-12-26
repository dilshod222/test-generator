import { useState } from "react";
import { ActionIcon, Button, Group, Modal, Stack, Text, TextInput } from "@mantine/core";
import { IconPencil } from "@tabler/icons-react";
import { updateScanStudentName } from "../../api/wordNativeApi";
import { useToast } from "../ui/ToastProvider";

function studentName(result) {
  return [result.student_family_name, result.student_first_name].filter(Boolean).join(" ");
}

export function StudentNameButton({ result, onEdit }) {
  return (
    <Group gap={5} wrap="nowrap">
      <Text size="sm" fw={600} c={result.student_name_needs_review ? "red" : undefined}>
        {studentName(result) || "F.I.Sh. kiritilmagan"}
      </Text>
      <ActionIcon variant="light" color="blue" onClick={() => onEdit(result.id)}
        aria-label="F.I.Sh.ni tahrirlash" title="Tahrirlash">
        <IconPencil size={16} />
      </ActionIcon>
    </Group>
  );
}

export default function StudentNameEditor({ result, onSaved, onAdvance, onClose, hasNext, position, total }) {
  const [fullName, setFullName] = useState(result.student_name_needs_review ? "" : studentName(result));
  const [saving, setSaving] = useState(false);
  const { showToast } = useToast();

  async function save(event) {
    event.preventDefault();
    if (!fullName.trim()) {
      if (hasNext) onAdvance();
      else onClose();
      return;
    }
    setSaving(true);
    try {
      const updated = await updateScanStudentName(result.id, fullName.trim());
      onSaved?.(updated);
      onAdvance();
    } catch (error) {
      showToast({ type: "error", title: "Saqlanmadi", message: error?.response?.data?.detail || error.message });
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal opened onClose={onClose} title={`F.I.Sh. · ${position} / ${total}`} centered>
      <form onSubmit={save}>
        <Stack>
          {result.student_name_preview ? (
            <img src={result.student_name_preview} alt="Varaqdagi ism va familiya"
              style={{ width: "100%", maxHeight: 180, objectFit: "contain" }} />
          ) : <Text size="sm" c="dimmed">Rasm bu sessiyada mavjud emas.</Text>}
          <TextInput label="F.I.Sh." value={fullName} maxLength={200} autoFocus
            onChange={(event) => setFullName(event.currentTarget.value)} />
          <Group justify="flex-end">
            <Button variant="subtle" onClick={onClose} disabled={saving}>Yopish</Button>
            <Button type="submit" loading={saving}>
              {hasNext ? "Keyingisi" : "Saqlash va yopish"}
            </Button>
          </Group>
          <Text size="xs" c="dimmed">Enter bosilsa, yozilgan ism saqlanib keyingisiga o‘tiladi.</Text>
        </Stack>
      </form>
    </Modal>
  );
}
