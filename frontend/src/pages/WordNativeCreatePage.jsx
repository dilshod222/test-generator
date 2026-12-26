import { useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import {
  Alert,
  Badge,
  Box,
  Button,
  Card,
  Checkbox,
  Divider,
  FileInput,
  Group,
  NumberInput,
  Paper,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
  ThemeIcon,
  Title,
} from "@mantine/core";
import {
  IconAlertCircle,
  IconArrowLeft,
  IconCirclePlus,
  IconDatabase,
  IconDeviceFloppy,
  IconFileTypeDocx,
  IconInfoCircle,
  IconTable,
  IconTrash,
} from "@tabler/icons-react";

import {
  createNativeTestFromQuestionBases,
  createNativeTestFromStudents,
  createNativeTestFromTestBank,
} from "../api/wordNativeApi";
import { useToast } from "../components/ui/ToastProvider";
import DashboardBreadcrumbs from "../components/ui/DashboardBreadcrumbs";
import WordFormatGuideModal from "../components/wordNative/WordFormatGuideModal";

// Ba’zi telefonlar faqat kengaytma yozilsa, PDFni tanlashga ruxsat bermaydi.
const TEST_FILES = ".doc,.docx,.pdf,application/pdf,application/msword,application/vnd.openxmlformats-officedocument.wordprocessingml.document";

const MODE_TEST_BANK = "test_bank";
const MODE_QUESTION_BASES = "question_bases";
const MODE_STUDENTS = "students";

const modeDescriptions = {
  [MODE_TEST_BANK]: {
    title: "Test bazasi bo‘yicha generation qilish",
    badge: "Bitta Word/PDF baza",
    color: "blue",
    icon: IconDatabase,
    shortDescription: "Yuklagan Word yoki matnli PDF faylingizdagi savollarni random qiladi.",
    note: "PDF Worddan yoki boshqa dasturdan saqlangan bo‘lsin. Qog‘ozdan rasmga olingan yoki skanerlangan PDF o‘qilmaydi.",
  },
  [MODE_QUESTION_BASES]: {
    title: "Savollar bazasi bo‘yicha generation qilish",
    badge: "Bir nechta Word/PDF baza",
    color: "violet",
    icon: IconTable,
    shortDescription:
      "Har bir savol bazasini Word yoki PDF faylda alohida yuklashingiz mumkin.",
    note:
      "PDF Worddan yoki boshqa dasturdan saqlangan bo‘lsin. Skanerlangan PDF o‘qilmaydi.",
  },
  [MODE_STUDENTS]: {
    title: "O‘quvchilar bazasi bo‘yicha generation qilish",
    badge: "ID va F.I.Sh",
    color: "teal",
    icon: IconDatabase,
    shortDescription:
      "O‘quvchilar bazasi yuklanadi. Nechta o‘quvchi bo‘lsa, shuncha variant yaratiladi.",
    note:
      "Excel yoki Word jadvalda 1-ustun T/R, 2-ustun ID, 3-ustun Familiya Ism bo‘lishi kerak. ID, ism-familiya, variant va javob varaqasi avtomatik to‘ldiriladi.",
  },
};

function getModeInfo(mode) {
  return modeDescriptions[mode] || modeDescriptions[MODE_TEST_BANK];
}

function ModeCard({ mode, onSelect }) {
  const info = getModeInfo(mode);
  const Icon = info.icon;

  return (
    <Card className="glass-card" radius="xl" p="xl" withBorder>
      <Stack gap="md" h="100%">
        <Group justify="space-between" align="flex-start">
          <ThemeIcon
            size={52}
            radius="xl"
            variant="gradient"
            gradient={{ from: info.color, to: "cyan" }}
          >
            <Icon size={28} />
          </ThemeIcon>

          <Badge size="lg" variant="light" color={info.color}>
            {info.badge}
          </Badge>
        </Group>

        <Box>
          <Title order={3}>{info.title}</Title>
          <Text c="dimmed" mt={6}>
            {info.shortDescription}
          </Text>
        </Box>

        <Alert
          icon={<IconInfoCircle size={18} />}
          color={info.color}
          radius="lg"
          variant="light"
        >
          <Text size="sm">{info.note}</Text>
        </Alert>

        <Button
          mt="auto"
          radius="xl"
          color={info.color}
          onClick={() => onSelect(mode)}
        >
          Davom etish
        </Button>
      </Stack>
    </Card>
  );
}

function BaseFileInputRow({ index, value, canRemove, onChange, onRemove }) {
  return (
    <Paper radius="lg" p="md" withBorder>
      <Group align="flex-end" wrap="nowrap">
        <FileInput
          style={{ flex: 1 }}
          label={`${index + 1}-savol bazasi fayli`}
          description="Har bir .doc, .docx yoki matnli .pdf fayl alohida baza sifatida ishlatiladi"
          placeholder=".doc, .docx yoki .pdf fayl tanlang"
          accept={TEST_FILES}
          value={value}
          onChange={onChange}
          leftSection={<IconFileTypeDocx size={18} />}
          required
        />

        <Button
          variant="light"
          color="red"
          radius="xl"
          leftSection={<IconTrash size={16} />}
          disabled={!canRemove}
          onClick={onRemove}
        >
          O‘chirish
        </Button>
      </Group>
    </Paper>
  );
}

export default function WordNativeCreatePage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const monitoringId = searchParams.get("monitoringId");
  const { showToast } = useToast();

  const [selectedMode, setSelectedMode] = useState(null);
  const [pendingMode, setPendingMode] = useState(null);
  const [guideOpened, setGuideOpened] = useState(false);

  const [title, setTitle] = useState("");
  const [subject, setSubject] = useState("");
  const [variantCount, setVariantCount] = useState(4);
  const [shuffleQuestions, setShuffleQuestions] = useState(true);
  const [shuffleOptions, setShuffleOptions] = useState(true);
  const [includeAnswerSheet, setIncludeAnswerSheet] = useState(true);

  const [useCustomQuestionCount, setUseCustomQuestionCount] = useState(false);
  const [selectedQuestionCount, setSelectedQuestionCount] = useState(30);

  const [wordFile, setWordFile] = useState(null);
  const [studentsFile, setStudentsFile] = useState(null);
  const [baseFiles, setBaseFiles] = useState([null]);

  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");

  const selectedModeInfo = useMemo(() => {
    return selectedMode ? getModeInfo(selectedMode) : null;
  }, [selectedMode]);

  function handleModeSelect(mode) {
    setPendingMode(mode);
    setGuideOpened(true);
  }

  function handleGuideClose() {
    setGuideOpened(false);

    if (pendingMode) {
      setSelectedMode(pendingMode);
      setPendingMode(null);
      setErrorMessage("");
    }
  }

  function openGuideOnly() {
    setPendingMode(null);
    setGuideOpened(true);
  }

  function resetMode() {
    setSelectedMode(null);
    setPendingMode(null);
    setErrorMessage("");
  }

  function updateBaseFile(index, file) {
    setBaseFiles((current) => {
      const next = [...current];
      next[index] = file;
      return next;
    });
  }

  function addBaseFileInput() {
    setBaseFiles((current) => [...current, null]);
  }

  function removeBaseFileInput(index) {
    setBaseFiles((current) =>
      current.filter((_, itemIndex) => itemIndex !== index)
    );
  }

  function appendCommonFields(formData) {
    formData.append("title", title.trim());
    formData.append("subject", subject.trim());
    if (monitoringId) formData.append("monitoring_id", monitoringId);

    if (selectedMode !== MODE_STUDENTS) {
      formData.append("variant_count", String(variantCount || 1));
    }

    formData.append("shuffle_questions", shuffleQuestions ? "true" : "false");
    formData.append("shuffle_options", shuffleOptions ? "true" : "false");
    formData.append("include_answer_sheet", includeAnswerSheet ? "true" : "false");
    formData.append(
      "use_custom_question_count",
      useCustomQuestionCount ? "true" : "false"
    );

    if (useCustomQuestionCount) {
      formData.append(
        "selected_question_count",
        String(selectedQuestionCount || 1)
      );
    }
  }

  function validateCommonFields() {
    if (!title.trim()) {
      return "Test nomini kiriting.";
    }

    if (selectedMode !== MODE_STUDENTS && (!variantCount || Number(variantCount) < 1)) {
      return "Variantlar sonini to‘g‘ri kiriting.";
    }

    if (
      useCustomQuestionCount &&
      (!selectedQuestionCount || Number(selectedQuestionCount) < 1)
    ) {
      return "Savollar sonini to‘g‘ri kiriting.";
    }

    return "";
  }

  async function handleSubmit(event) {
    event.preventDefault();

    const commonError = validateCommonFields();

    if (commonError) {
      setErrorMessage(commonError);
      return;
    }

    const formData = new FormData();
    appendCommonFields(formData);

    try {
      setSubmitting(true);
      setErrorMessage("");

      let created;

      if (selectedMode === MODE_TEST_BANK) {
        if (!wordFile) {
          setErrorMessage("Word .doc, .docx yoki matnli .pdf fayl yuklang.");
          return;
        }

        formData.append("word_file", wordFile);
        created = await createNativeTestFromTestBank(formData);
      } else if (selectedMode === MODE_STUDENTS) {
        if (!wordFile) {
          setErrorMessage("Test bazasi Word yoki matnli .pdf faylini yuklang.");
          return;
        }

        if (!studentsFile) {
          setErrorMessage("O‘quvchilar bazasi faylini yuklang.");
          return;
        }

        formData.append("word_file", wordFile);
        formData.append("students_file", studentsFile);
        created = await createNativeTestFromStudents(formData);
      } else if (selectedMode === MODE_QUESTION_BASES) {
        const files = baseFiles.filter(Boolean);

        if (files.length === 0) {
          setErrorMessage("Kamida bitta Word yoki PDF baza yuklang.");
          return;
        }

        if (
          useCustomQuestionCount &&
          files.length < Number(selectedQuestionCount || 0)
        ) {
          setErrorMessage(
            `${selectedQuestionCount} ta savol olish uchun kamida ${selectedQuestionCount} ta Word baza yuklash kerak.`
          );
          return;
        }

        files.forEach((file) => {
          formData.append("base_files", file);
        });

        created = await createNativeTestFromQuestionBases(formData);
      } else {
        setErrorMessage("Avval generation rejimini tanlang.");
        return;
      }

      showToast({
        type: "success",
        title: "Test yaratildi",
        message: `${created.title} muvaffaqiyatli qo‘shildi.`,
        duration: 6000,
      });

      navigate(monitoringId ? `/dashboard/monitorings/${monitoringId}` : `/dashboard/${created.id}`);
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
        onClose={handleGuideClose}
      />

      <Stack gap="lg">
        <DashboardBreadcrumbs monitoringId={monitoringId} current="Yangi test yaratish" />
        <Group justify="space-between" align="flex-start">
          <Box>
            <Title order={2}>Yangi test yaratish</Title>
            <Text c="dimmed">
              Word bazalar asosida avtomatik variantlar va javoblar varaqasini yarating
            </Text>
          </Box>

          <Group>
            <Button
              variant="light"
              radius="xl"
              leftSection={<IconTable size={18} />}
              onClick={openGuideOnly}
            >
              Word formatini ko‘rish
            </Button>

            {selectedMode ? (
              <Button variant="light" radius="xl" onClick={resetMode}>
                Rejimni almashtirish
              </Button>
            ) : null}

            <Button
              variant="light"
              radius="xl"
              leftSection={<IconArrowLeft size={18} />}
              onClick={() => navigate(monitoringId ? `/dashboard/monitorings/${monitoringId}` : "/dashboard")}
            >
              Orqaga
            </Button>
          </Group>
        </Group>

        {!selectedMode ? (
          <SimpleGrid cols={{ base: 1, md: 3 }} spacing="lg">
            <ModeCard mode={MODE_TEST_BANK} onSelect={handleModeSelect} />
            <ModeCard mode={MODE_QUESTION_BASES} onSelect={handleModeSelect} />
            <ModeCard mode={MODE_STUDENTS} onSelect={handleModeSelect} />
          </SimpleGrid>
        ) : null}

        {selectedMode ? (
          <Card className="glass-card" radius="xl" p="xl">
            <form onSubmit={handleSubmit}>
              <Stack gap="md">
                <Group justify="space-between" align="flex-start">
                  <Box>
                    <Group gap="sm">
                      <Title order={3}>{selectedModeInfo.title}</Title>
                      <Badge color={selectedModeInfo.color} variant="light">
                        {selectedModeInfo.badge}
                      </Badge>
                    </Group>

                    <Text c="dimmed" mt={4}>
                      {selectedModeInfo.shortDescription}
                    </Text>
                  </Box>
                </Group>

                {errorMessage ? (
                  <Alert
                    color="red"
                    radius="lg"
                    icon={<IconAlertCircle size={18} />}
                  >
                    {errorMessage}
                  </Alert>
                ) : null}

                <Divider />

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

                {selectedMode !== MODE_STUDENTS ? (
                  <NumberInput
                    label="Variantlar soni"
                    description="Masalan: 4, 5, 10"
                    min={1}
                    max={999}
                    value={variantCount}
                    onChange={(value) => setVariantCount(value || 1)}
                    required
                  />
                ) : (
                  <Alert
                    color="teal"
                    radius="lg"
                    icon={<IconInfoCircle size={18} />}
                    variant="light"
                  >
                    Variantlar soni o‘quvchilar bazasidan avtomatik olinadi.
                    Nechta o‘quvchi bo‘lsa, shuncha variant yaratiladi.
                  </Alert>
                )}

                {selectedMode === MODE_TEST_BANK || selectedMode === MODE_STUDENTS ? (
                  <FileInput
                    label={
                      selectedMode === MODE_STUDENTS
                        ? "Test bazasi: Word yoki PDF fayl"
                        : "Word yoki PDF fayl"
                    }
                    description="Word yoki matni tanlanadigan PDF fayl. Savol matni va A), B), C), D) javoblari bo‘lishi kerak. Faylda javoblar kaliti bo‘lmasa, to‘g‘ri javoblarni keyin kiritasiz."
                    placeholder=".doc, .docx yoki .pdf fayl tanlang"
                    accept={TEST_FILES}
                    value={wordFile}
                    onChange={setWordFile}
                    leftSection={<IconFileTypeDocx size={18} />}
                    required
                  />
                ) : null}

                {selectedMode === MODE_STUDENTS ? (
                  <FileInput
                    label="O‘quvchilar bazasi"
                    description="Excel yoki Word jadval: 1-ustun T/R, 2-ustun ID, 3-ustun Familiya Ism."
                    placeholder=".xlsx yoki .docx fayl tanlang"
                    accept=".xlsx,.docx"
                    value={studentsFile}
                    onChange={setStudentsFile}
                    leftSection={<IconTable size={18} />}
                    required
                  />
                ) : null}

                {selectedMode === MODE_QUESTION_BASES ? (
                  <Stack gap="sm">
                    <Group justify="space-between" align="center">
                      <Box>
                        <Text fw={700}>Word bazalar</Text>
                        <Text size="sm" c="dimmed">
                          Har bir savol uchun alohida Word fayl yuklang.
                        </Text>
                      </Box>

                      <Button
                        variant="light"
                        radius="xl"
                        leftSection={<IconCirclePlus size={18} />}
                        onClick={addBaseFileInput}
                      >
                        Savol bazasi qo‘shish
                      </Button>
                    </Group>

                    {baseFiles.map((file, index) => (
                      <BaseFileInputRow
                        key={`base-file-${index}`}
                        index={index}
                        value={file}
                        canRemove={baseFiles.length > 1}
                        onChange={(nextFile) => updateBaseFile(index, nextFile)}
                        onRemove={() => removeBaseFileInput(index)}
                      />
                    ))}
                  </Stack>
                ) : null}

                <Paper radius="lg" p="md" withBorder>
                  <Stack gap="sm">
                    <Checkbox
                      label="Savollar sonini qo‘lda kiritish"
                      description="Kerak bo‘lsa, har bir variantdagi savollar sonini kiriting."
                      checked={useCustomQuestionCount}
                      onChange={(event) =>
                        setUseCustomQuestionCount(event.currentTarget.checked)
                      }
                    />

                    {useCustomQuestionCount ? (
                      <NumberInput
                        label="Yakuniy variantdagi savollar soni"
                        description="Har bir variantda nechta savol bo‘lishini kiriting"
                        min={1}
                        max={999}
                        value={selectedQuestionCount}
                        onChange={(value) => setSelectedQuestionCount(value || 1)}
                        required
                      />
                    ) : null}
                  </Stack>
                </Paper>

                <Group>
                  <Checkbox
                    label="Savollarni aralashtirish"
                    checked={shuffleQuestions}
                    onChange={(event) =>
                      setShuffleQuestions(event.currentTarget.checked)
                    }
                  />

                  <Checkbox
                    label="Javob variantlarini aralashtirish"
                    checked={shuffleOptions}
                    onChange={(event) =>
                      setShuffleOptions(event.currentTarget.checked)
                    }
                  />

                  <Checkbox
                    label="Javob varaqasini qo‘shish"
                    checked={includeAnswerSheet}
                    onChange={(event) =>
                      setIncludeAnswerSheet(event.currentTarget.checked)
                    }
                  />
                </Group>

                <Group justify="flex-end">
                  <Button
                    type="submit"
                    loading={submitting}
                    radius="xl"
                    leftSection={<IconDeviceFloppy size={18} />}
                  >
                    {selectedMode === MODE_STUDENTS
                      ? "O‘quvchilar bo‘yicha variant yaratish"
                      : "Variantlarni yaratish"}
                  </Button>
                </Group>
              </Stack>
            </form>
          </Card>
        ) : null}
      </Stack>
    </>
  );
}
