import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Alert,
  Box,
  Button,
  Card,
  Checkbox,
  FileInput,
  Group,
  NumberInput,
  Stack,
  Text,
  TextInput,
  Title,
} from "@mantine/core";
import {
  IconAlertCircle,
  IconArrowLeft,
  IconDeviceFloppy,
  IconFileTypeDocx,
  IconTable,
} from "@tabler/icons-react";

import { createNativeTest } from "../api/wordNativeApi";
import { useToast } from "../components/ui/ToastProvider";
import WordFormatGuideModal from "../components/wordNative/WordFormatGuideModal";

export default function WordNativeCreatePage() {
  const navigate = useNavigate();
  const { showToast } = useToast();

  const [title, setTitle] = useState("");
  const [subject, setSubject] = useState("");
  const [variantCount, setVariantCount] = useState(4);
  const [shuffleQuestions, setShuffleQuestions] = useState(true);
  const [shuffleOptions, setShuffleOptions] = useState(true);
  const [includeAnswerSheet, setIncludeAnswerSheet] = useState(true);
  const [wordFile, setWordFile] = useState(null);

  const [guideOpened, setGuideOpened] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");

  useEffect(() => {
    setGuideOpened(true);
  }, []);

  async function handleSubmit(event) {
    event.preventDefault();

    if (!title.trim()) {
      setErrorMessage("Test nomini kiriting.");
      return;
    }

    if (!wordFile) {
      setErrorMessage("Word .docx fayl yuklang.");
      return;
    }

    const formData = new FormData();
    formData.append("title", title.trim());
    formData.append("subject", subject.trim());
    formData.append("variant_count", String(variantCount || 1));
    formData.append("shuffle_questions", shuffleQuestions ? "true" : "false");
    formData.append("shuffle_options", shuffleOptions ? "true" : "false");
    formData.append("include_answer_sheet", includeAnswerSheet ? "true" : "false");
    formData.append("word_file", wordFile);

    try {
      setSubmitting(true);
      setErrorMessage("");

      const created = await createNativeTest(formData);

      showToast({
        type: "success",
        title: "Test yaratildi",
        message: `${created.title} muvaffaqiyatli qo‘shildi.`,
        duration: 6000,
      });

      navigate(`/dashboard/${created.id}`);
    } catch (error) {
      setErrorMessage(
        error?.response?.data?.detail ||
          error?.message ||
          "Test yaratishda xatolik yuz berdi."
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <>
      <WordFormatGuideModal
        opened={guideOpened}
        onClose={() => setGuideOpened(false)}
      />

      <Stack gap="lg">
        <Group justify="space-between" align="flex-start">
          <Box>
            <Title order={2}>Yangi test yaratish</Title>
            <Text c="dimmed">
              Word jadvaldan testlarni o‘qib, avtomatik variantlar yaratadi
            </Text>
          </Box>

          <Group>
            <Button
              variant="light"
              radius="xl"
              leftSection={<IconTable size={18} />}
              onClick={() => setGuideOpened(true)}
            >
              Word formatini ko‘rish
            </Button>

            <Button
              variant="light"
              radius="xl"
              leftSection={<IconArrowLeft size={18} />}
              onClick={() => navigate("/dashboard")}
            >
              Orqaga
            </Button>
          </Group>
        </Group>

        <Card className="glass-card" radius="xl" p="xl">
          <form onSubmit={handleSubmit}>
            <Stack gap="md">
              {errorMessage ? (
                <Alert
                  color="red"
                  radius="lg"
                  icon={<IconAlertCircle size={18} />}
                >
                  {errorMessage}
                </Alert>
              ) : null}

              <TextInput
                label="Test nomi"
                placeholder="Masalan: Matematika 5-sinf"
                value={title}
                onChange={(event) => setTitle(event.currentTarget.value)}
                required
              />

              <TextInput
                label="Fan"
                placeholder="Masalan: matematika, ona tili, ingliz tili"
                value={subject}
                onChange={(event) => setSubject(event.currentTarget.value)}
              />

              <NumberInput
                label="Variantlar soni"
                description="Masalan: 4, 5, 10"
                min={1}
                max={999}
                value={variantCount}
                onChange={(value) => setVariantCount(value || 1)}
                required
              />

              <FileInput
                label="Word fayl"
                description="Faqat .docx formatdagi fayl yuklang"
                placeholder=".docx fayl tanlang"
                accept=".docx"
                value={wordFile}
                onChange={setWordFile}
                leftSection={<IconFileTypeDocx size={18} />}
                required
              />

              <Group>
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
              </Group>

              <Group justify="flex-end">
                <Button
                  type="submit"
                  loading={submitting}
                  radius="xl"
                  leftSection={<IconDeviceFloppy size={18} />}
                >
                  Variantlarni yaratish
                </Button>
              </Group>
            </Stack>
          </form>
        </Card>
      </Stack>
    </>
  );
}
