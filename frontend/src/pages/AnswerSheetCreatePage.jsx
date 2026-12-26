import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Alert,
  Badge,
  Box,
  Button,
  Card,
  Divider,
  Group,
  NumberInput,
  Menu,
  Paper,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
  ThemeIcon,
  Title,
} from "@mantine/core";
import {
  IconArrowLeft,
  IconChecks,
  IconDownload,
  IconFileTypeDocx,
  IconInfoCircle,
  IconFileCheck,
  IconFileTypePdf,
} from "@tabler/icons-react";

import { getAnswerSheetDownloadUrl } from "../api/answerSheetApi";

function FeatureCard({ icon, title, text }) {
  return (
    <Card radius="xl" padding="md" withBorder style={{ height: "100%" }}>
      <Group align="flex-start" gap="sm" wrap="nowrap">
        <ThemeIcon size={38} radius="xl" variant="light" color="red">
          {icon}
        </ThemeIcon>

        <Box>
          <Text fw={900}>{title}</Text>
          <Text size="sm" c="dimmed" mt={4}>
            {text}
          </Text>
        </Box>
      </Group>
    </Card>
  );
}

export default function AnswerSheetCreatePage() {
  const navigate = useNavigate();

  const [variantNumber, setVariantNumber] = useState("");
  const [idNumber, setIdNumber] = useState("");
  const [studentFullName, setStudentFullName] = useState("");
  const [questionCount, setQuestionCount] = useState(90);

  const isQuestionCountValid =
    Number(questionCount) >= 1 && Number(questionCount) <= 90;

  const isVariantNumberValid =
    variantNumber === "" ||
    (Number(variantNumber) >= 1 && Number(variantNumber) <= 999);

  const isIdNumberValid =
    idNumber === "" || (Number(idNumber) >= 0 && Number(idNumber) <= 9999);

  const canDownload =
    isQuestionCountValid && isVariantNumberValid && isIdNumberValid;

  const downloadUrl = useMemo(() => {
    return getAnswerSheetDownloadUrl({
      variantNumber,
      idNumber,
      studentFullName,
      questionCount,
    });
  }, [variantNumber, idNumber, studentFullName, questionCount]);
  const pdfDownloadUrl = useMemo(() => {
    return getAnswerSheetDownloadUrl({
      variantNumber,
      idNumber,
      studentFullName,
      questionCount,
      format: "pdf",
    });
  }, [variantNumber, idNumber, studentFullName, questionCount]);

  const formattedVariant =
    variantNumber === "" ? "bo‘sh" : String(Number(variantNumber)).padStart(3, "0");

  const formattedId =
    idNumber === "" ? "bo‘sh" : String(Number(idNumber)).padStart(4, "0");

  return (
    <Stack gap="xl">
      <Paper
        className="glass-card fade-in-up"
        radius="xl"
        p="xl"
        style={{
          background:
            "#ffffff",
          borderLeft: "6px solid var(--ink)",
        }}
      >
        <Group justify="space-between" align="flex-start">
          <Group gap="md" align="center">
            <ThemeIcon size={56} radius="xl" color="red" variant="light">
              <IconFileTypeDocx size={30} />
            </ThemeIcon>

            <Box>
              <Group gap="xs" mb={4}>
                <Title order={2}>Yangi javoblar varaqasi</Title>
                <Badge color="red" variant="light" radius="xl">
                  A5-ready
                </Badge>
              </Group>

              <Text c="dimmed">
                90 savol, 4 xonali ID, 3 xonali variant va skanerga mos OMR layout.
              </Text>
            </Box>
          </Group>

          <Button
            variant="light"
            radius="xl"
            color="gray"
            leftSection={<IconArrowLeft size={18} />}
            onClick={() => navigate("/dashboard")}
          >
            Orqaga
          </Button>
        </Group>
      </Paper>

      <SimpleGrid cols={{ base: 1, md: 2 }} spacing="xl">
        <Paper className="glass-card fade-in-up" radius="xl" p="xl">
          <Stack gap="lg">
            <Box>
              <Title order={3}>Parametrlar</Title>
              <Text size="sm" c="dimmed" mt={4}>
                Bo‘sh qoldirilgan ID yoki variant bloklari varaqda bo‘yalmaydi.
              </Text>
            </Box>

            <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="md">
              <NumberInput
                label="Variant raqami"
                description="3 xonali OMR: 1 → 001"
                placeholder="Masalan: 1"
                min={1}
                max={999}
                allowDecimal={false}
                allowNegative={false}
                value={variantNumber}
                onChange={(value) => setVariantNumber(value ?? "")}
              />

              <NumberInput
                label="ID raqami"
                description="4 xonali OMR: 1773"
                placeholder="Masalan: 1773"
                min={0}
                max={9999}
                allowDecimal={false}
                allowNegative={false}
                value={idNumber}
                onChange={(value) => setIdNumber(value ?? "")}
              />
            </SimpleGrid>

            <TextInput
              label="Familiya va ism"
              description="Ixtiyoriy. Varaqda Familya va Ism satrlariga ajratib yoziladi."
              placeholder="Masalan: Karimov Ali"
              value={studentFullName}
              onChange={(event) => setStudentFullName(event.currentTarget.value)}
            />

            <NumberInput
              label="Savollar soni"
              description="1 dan 90 gacha. 90 bo‘lsa: 1–30, 31–60, 61–90 ko‘rinishida chiqadi."
              min={1}
              max={90}
              allowDecimal={false}
              allowNegative={false}
              required
              value={questionCount}
              onChange={(value) => setQuestionCount(value ?? 90)}
            />

            {!canDownload ? (
              <Alert color="red" radius="lg">
                Variant 1–999, ID 0–9999, savollar soni 1–90 oralig‘ida bo‘lishi kerak.
              </Alert>
            ) : null}

            <Divider />

            <Group justify="space-between" align="center">
              <Stack gap={2}>
                <Text size="sm" c="dimmed">
                  Varaqdagi ko‘rinish
                </Text>
                <Group gap="xs">
                  <Badge color="red" variant="light">Variant {formattedVariant}</Badge>
                  <Badge color="cyan" variant="light">ID {formattedId}</Badge>
                  <Badge color="blue" variant="light">{questionCount || 90} savol</Badge>
                </Group>
              </Stack>

              <Menu position="bottom-end" shadow="md" withinPortal>
                <Menu.Target>
                  <Button
                    radius="xl"
                    color="red"
                    disabled={!canDownload}
                    leftSection={<IconDownload size={18} />}
                  >
                    Yuklab olish
                  </Button>
                </Menu.Target>
                <Menu.Dropdown>
                  <Menu.Item
                    component="a"
                    href={canDownload ? downloadUrl : undefined}
                    target="_blank"
                    rel="noreferrer"
                    leftSection={<IconFileTypeDocx size={17} />}
                  >
                    Word yuklab olish
                  </Menu.Item>
                  <Menu.Item
                    component="a"
                    href={canDownload ? pdfDownloadUrl : undefined}
                    target="_blank"
                    rel="noreferrer"
                    leftSection={<IconFileTypePdf size={17} />}
                  >
                    PDF yuklab olish
                  </Menu.Item>
                </Menu.Dropdown>
              </Menu>
            </Group>
          </Stack>
        </Paper>

        <Stack gap="md">
          <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="md">
            <FeatureCard
              icon={<IconChecks size={20} />}
              title="90 savol sig‘adi"
              text="Savollar 30 tadan 3 ta ustunga bo‘linadi. A/B/C/D aylanalar ixcham, lekin o‘qilishi barqaror."
            />

            <FeatureCard
              icon={<IconFileCheck size={20} />}
              title="A5 skaner oqimi"
              text="Backend bitta A4, yonma-yon 2 ta A5 va chapga qo‘yilgan bitta A5 holatini ajratib tekshiradi."
            />
          </SimpleGrid>

          <Paper className="glass-card fade-in-up" radius="xl" p="xl">
            <Stack gap="md">
              <Group gap="sm">
                <ThemeIcon size={38} radius="xl" color="red" variant="light">
                  <IconInfoCircle size={21} />
                </ThemeIcon>

                <Title order={3}>Layout talablari</Title>
              </Group>

              <Stack gap="xs">
                <Text c="dimmed">
                  ID bloki 4 xonali: <b>0000–9999</b>. Variant bloki 3 xonali:
                  <b> 001–999</b>.
                </Text>

                <Text c="dimmed">
                  Familya, Ism, Sinf va Guruh maydonlari katakcha emas, oddiy chiziq satr sifatida chiqadi.
                </Text>

                <Text c="dimmed">
                  Tekshiruvda variant birinchi navbatda variant blokidan, keyin zarur bo‘lsa ID orqali aniqlanadi.
                </Text>
              </Stack>
            </Stack>
          </Paper>
        </Stack>
      </SimpleGrid>
    </Stack>
  );
}
