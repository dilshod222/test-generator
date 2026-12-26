import { useEffect, useState } from "react";
import {
  Button,
  Checkbox,
  Group,
  Modal,
  NumberInput,
  Stack,
  TextInput,
} from "@mantine/core";

export default function NativeTestEditModal({
  opened,
  test,
  submitting,
  onClose,
  onSubmit,
}) {
  const [title, setTitle] = useState("");
  const [subject, setSubject] = useState("");
  const [variantCount, setVariantCount] = useState(1);
  const [shuffleQuestions, setShuffleQuestions] = useState(true);
  const [shuffleOptions, setShuffleOptions] = useState(true);
  const [includeAnswerSheet, setIncludeAnswerSheet] = useState(true);

  useEffect(() => {
    if (!test) {
      return;
    }

    setTitle(test.title || "");
    setSubject(test.subject || "");
    setVariantCount(test.variant_count || 1);
    setShuffleQuestions(Boolean(test.shuffle_questions));
    setShuffleOptions(Boolean(test.shuffle_options));
    setIncludeAnswerSheet(Boolean(test.include_answer_sheet));
  }, [test]);

  function handleSubmit(event) {
    event.preventDefault();

    onSubmit({
      title,
      subject,
      variant_count: variantCount,
      shuffle_questions: shuffleQuestions,
      shuffle_options: shuffleOptions,
      include_answer_sheet: includeAnswerSheet,
    });
  }

  return (
    <Modal
      opened={opened}
      onClose={onClose}
      title="Testni tahrirlash"
      radius="xl"
      centered
      overlayProps={{ blur: 3 }}
    >
      <form onSubmit={handleSubmit}>
        <Stack>
          <TextInput
            label="Test nomi"
            value={title}
            onChange={(event) => setTitle(event.currentTarget.value)}
            required
          />

          <TextInput
            label="Fan"
            value={subject}
            onChange={(event) => setSubject(event.currentTarget.value)}
          />

          <NumberInput
            label="Variantlar soni"
            min={1}
            max={999}
            value={variantCount}
            onChange={(value) => setVariantCount(value || 1)}
            required
          />

          <Checkbox
            label="Savollarni aralashtirish"
            checked={shuffleQuestions}
            onChange={(event) => setShuffleQuestions(event.currentTarget.checked)}
          />

          <Checkbox
            label="Javob variantlarini aralashtirish"
            checked={shuffleOptions}
            onChange={(event) => setShuffleOptions(event.currentTarget.checked)}
          />

          <Checkbox
            label="Javob varaqasini qo‘shish"
            checked={includeAnswerSheet}
            onChange={(event) => setIncludeAnswerSheet(event.currentTarget.checked)}
          />

          <Group justify="flex-end">
            <Button variant="light" radius="xl" onClick={onClose} disabled={submitting}>
              Bekor qilish
            </Button>

            <Button type="submit" radius="xl" loading={submitting}>
              Saqlash
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}
