import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  Alert,
  Badge,
  Box,
  Button,
  Checkbox,
  Group,
  Menu,
  Modal,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
  Title,
} from "@mantine/core";
import {
  IconAlertCircle,
  IconArrowLeft,
  IconArchive,
  IconCheck,
  IconCopy,
  IconDownload,
  IconFileText,
  IconFileTypePdf,
  IconPrinter,
  IconRestore,
  IconScan,
} from "@tabler/icons-react";

import { apiUrl } from "../api/client";
import { getNativeTest } from "../api/wordNativeApi";
import LoadingState from "../components/ui/LoadingState";
import NativeVariantCard from "../components/wordNative/NativeVariantCard";
import DashboardBreadcrumbs from "../components/ui/DashboardBreadcrumbs";

export default function WordNativeDetailPage() {
  const navigate = useNavigate();
  const { testId } = useParams();

  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState("");
  const [printMenuOpen, setPrintMenuOpen] = useState(false);
  const [selectedVariantIds, setSelectedVariantIds] = useState([]);
  const [copyStatus, setCopyStatus] = useState("");
  const [rangeInput, setRangeInput] = useState(null);

  useEffect(() => {
    let active = true;
    getNativeTest(testId)
      .then((response) => {
        if (active) {
          setData(response);
          setSelectedVariantIds((response?.variants || []).map((variant) => variant.id));
          setErrorMessage("");
        }
      })
      .catch((error) => {
        if (active) {
          setErrorMessage(
            error?.response?.data?.detail ||
              error?.message ||
              "Test ma'lumotlarini yuklashda xatolik yuz berdi."
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [testId]);

  if (loading) {
    return (
      <LoadingState />
    );
  }

  if (errorMessage) {
    return (
      <Alert color="red" radius="lg" icon={<IconAlertCircle size={18} />}>
        {errorMessage}
      </Alert>
    );
  }

  const test = data?.test;
  const variants = [...(data?.variants || [])].sort(
    (left, right) => Number(left.variant_number) - Number(right.variant_number)
  );
  const printableVariants = variants.map((variant, index) => ({
    ...variant,
    pageStart: index * 4 + 1,
    pageEnd: index * 4 + 4,
  }));
  const pageRange = printableVariants
    .filter((variant) => selectedVariantIds.includes(variant.id))
    .map((variant) => `${variant.pageStart}-${variant.pageEnd}`)
    .join(",");

  async function copyPageRange() {
    if (!pageRange) return;
    try {
      await navigator.clipboard.writeText(pageRange);
      setCopyStatus("Sahifa oralig‘i nusxa olindi.");
    } catch {
      rangeInput?.select();
      setCopyStatus("Matn belgilandi. Nusxa olish uchun Ctrl+C ni bosing.");
    }
  }

  return (
    <Stack gap="lg">
      <DashboardBreadcrumbs test={test} />
      <Group justify="space-between" align="flex-start">
        <Box>
          <Button
            variant="subtle"
            leftSection={<IconArrowLeft size={18} />}
            onClick={() => navigate(test?.monitoring ? `/dashboard/monitorings/${test.monitoring}` : "/dashboard")}
            mb="sm"
          >
            {test?.monitoring ? "Monitoringga qaytish" : "Dashboard"}
          </Button>

          <Title order={2}>{test?.title}</Title>
          <Text c="dimmed">{test?.subject || "Fan kiritilmagan"}</Text>
          {test?.monitoring_title ? <Badge mt="xs" color="blue" variant="light">{test.monitoring_title}</Badge> : null}
        </Box>

        <Group className="page-actions">
          <Button radius="xl" onClick={() => navigate(`/dashboard/${testId}/answers`)}>Javoblarni kiritish</Button>
          <Button
            variant="light"
            radius="xl"
            leftSection={<IconPrinter size={18} />}
            onClick={() => {
              setCopyStatus("");
              setPrintMenuOpen(true);
            }}
          >
            Chop etish sahifalari
          </Button>
          <Menu position="bottom-end" shadow="md" withinPortal>
            <Menu.Target>
              <Button variant="subtle" radius="xl" leftSection={<IconDownload size={18} />}>
                Yuklab olish
              </Button>
            </Menu.Target>
            <Menu.Dropdown>
              <Menu.Item
                component="a"
                href={apiUrl(`/word-native/tests/${testId}/questions.pdf/`)}
                target="_blank"
                rel="noreferrer"
                leftSection={<IconFileTypePdf size={17} />}
              >
                Barcha savollarni titul bilan PDF yuklash
              </Menu.Item>
              <Menu.Item component="a" href={apiUrl(`/word-native/tests/${testId}/questions.pdf/?titulsiz=1`)} target="_blank" rel="noreferrer" leftSection={<IconFileTypePdf size={17} />}>
                Barcha savollarni titulsiz PDF yuklash
              </Menu.Item>
              <Menu.Item
                component="a"
                href={apiUrl(`/word-native/tests/${testId}/answer-sheets.pdf/`)}
                target="_blank"
                rel="noreferrer"
                leftSection={<IconFileText size={17} />}
              >
                Titul varaqlarini PDF yuklab olish
              </Menu.Item>
              <Menu.Divider />
              <Menu.Item
                component="a"
                href={apiUrl(`/word-native/tests/${testId}/zip/`)}
                target="_blank"
                rel="noreferrer"
                leftSection={<IconArchive size={17} />}
              >
                ZIP qilib yuklab olish
              </Menu.Item>
              <Menu.Item component="a" href={apiUrl(`/word-native/tests/${testId}/backup/`)} target="_blank" rel="noreferrer" leftSection={<IconRestore size={17} />}>
                Tiklash faylini yuklab olish
              </Menu.Item>
            </Menu.Dropdown>
          </Menu>

          <Button
            radius="xl"
            leftSection={<IconScan size={18} />}
            disabled={!test?.answers_ready}
            onClick={() => navigate(`/dashboard/${testId}/check`)}
          >
            Variant tekshirish
          </Button>
        </Group>
      </Group>

      <Modal
        opened={printMenuOpen}
        onClose={() => setPrintMenuOpen(false)}
        title="Chop etish uchun sahifalar"
        centered
        size="lg"
        radius="lg"
      >
        <Stack gap="md">
          <Alert color="blue" radius="lg">
            Har bir variant umumiy savollar PDFida 4 sahifaga joylanadi. Printer oynasida 2 sahifa/varaq va ikki tomonlama chop etishni tanlang: 1–2 old tomonda, 3–4 orqa tomonda.
          </Alert>
          <Group justify="space-between">
            <Text fw={600}>Chop etiladigan variantlar</Text>
            <Group gap="xs">
              <Button size="xs" variant="subtle" onClick={() => setSelectedVariantIds(printableVariants.map((variant) => variant.id))}>
                Barchasini tanlash
              </Button>
              <Button size="xs" variant="subtle" onClick={() => setSelectedVariantIds([])}>
                Tozalash
              </Button>
            </Group>
          </Group>
          <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="xs">
            {printableVariants.map((variant) => (
              <Checkbox
                key={variant.id}
                checked={selectedVariantIds.includes(variant.id)}
                onChange={(event) => {
                  const checked = event.currentTarget.checked;
                  setSelectedVariantIds((current) => checked
                    ? [...current, variant.id]
                    : current.filter((id) => id !== variant.id));
                  setCopyStatus("");
                }}
                label={`Variant ${variant.variant_number} · ${variant.pageStart}–${variant.pageEnd}-sahifalar`}
              />
            ))}
          </SimpleGrid>
          <TextInput
            label="Printer oynasidagi “Sahifalar” maydoni uchun"
            value={pageRange}
            readOnly
            ref={setRangeInput}
            onFocus={(event) => event.currentTarget.select()}
            placeholder="Variantlarni tanlang"
          />
          <Group justify="space-between" align="center">
            <Text size="sm" c={copyStatus.startsWith("Sahifa") ? "green" : "dimmed"}>
              {copyStatus || "Oraliqni nusxalab, PDF chop etish oynasidagi “Sahifalar” maydoniga qo‘ying."}
            </Text>
            <Button
              radius="xl"
              leftSection={copyStatus.startsWith("Sahifa") ? <IconCheck size={17} /> : <IconCopy size={17} />}
              onClick={copyPageRange}
              disabled={!pageRange}
            >
              {copyStatus.startsWith("Sahifa") ? "Nusxa olindi" : "Nusxa olish"}
            </Button>
          </Group>
          <Button
            component="a"
            href={apiUrl(`/word-native/tests/${testId}/questions.pdf/`)}
            target="_blank"
            rel="noreferrer"
            variant="light"
            leftSection={<IconDownload size={17} />}
          >
            Barcha savollar PDFni yuklab olish
          </Button>
        </Stack>
      </Modal>

      {!test?.answers_ready && <Alert color="yellow">{test?.requires_answer_source
        ? "Variantlar tayyor. Javob kiritish uchun original, random qilinmagan Word faylni yuklang."
        : "Variantlar tayyor. Javob kalitlarini “Javoblarni kiritish” sahifasida kiriting."}</Alert>}
      <div className="stat-strip">
        <div className="stat-strip__cell">
          <div className="stat-strip__label">Savollar</div>
          <div className="stat-strip__value">{test?.question_count || 0}</div>
        </div>

        <div className="stat-strip__cell">
          <div className="stat-strip__label">Variantlar</div>
          <div className="stat-strip__value">{variants.length}</div>
        </div>

        <div className="stat-strip__cell">
          <div className="stat-strip__label">Javob varaqasi</div>
          <div className="stat-strip__value">
            {test?.include_answer_sheet ? "Bor" : "Yo‘q"}
          </div>
        </div>
      </div>

      <Box>
        <Title order={3} mb="md">Variantlar va javob kalitlari</Title>

        <SimpleGrid cols={{ base: 1, lg: 2 }}>
          {variants.map((variant) => (
            <NativeVariantCard key={variant.id} variant={variant} />
          ))}
        </SimpleGrid>
      </Box>
    </Stack>
  );
}
