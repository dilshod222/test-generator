import { useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Alert, Box, Button, Group, Menu, Stack, Text, Title } from "@mantine/core";
import {
  IconAlertCircle,
  IconArrowLeft,
  IconChartBar,
  IconFileTypeDocx,
  IconFileTypePdf,
} from "@tabler/icons-react";

import { apiUrl } from "../api/client";
import { checkNativeTest, correctNativeScanAnswer, getScanSession } from "../api/wordNativeApi";
import { compressImageFiles } from "../utils/imageCompress";
import CheckUploadPanel from "../components/wordNative/CheckUploadPanel";
import ErrorState from "../components/ui/ErrorState";
import ScanResultsTable from "../components/wordNative/ScanResultsTable";
import ScanSessionSummary from "../components/wordNative/ScanSessionSummary";
import { useToast } from "../components/ui/ToastProvider";
import DashboardBreadcrumbs from "../components/ui/DashboardBreadcrumbs";

export default function WordNativeCheckPage() {
  const navigate = useNavigate();
  const { testId } = useParams();
  const { showToast } = useToast();

  const [scanFiles, setScanFiles] = useState([]);
  const [progress, setProgress] = useState(null);
  const [fillThreshold, setFillThreshold] = useState(0.28);
  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");
  const [scanSession, setScanSession] = useState(null);

  async function handleSubmit(event) {
    event.preventDefault();

    if (!scanFiles.length) {
      setErrorMessage("Tekshirish uchun varaqni suratga oling yoki fayl tanlang.");
      return;
    }

    try {
      setSubmitting(true);
      setErrorMessage("");

      // 1) Telefonda rasmlarni kichraytiramiz — yuklash bir necha baravar tezlashadi.
      setProgress({ stage: "compress", done: 0, total: scanFiles.length });
      const prepared = await compressImageFiles(scanFiles, (done, total) =>
        setProgress({ stage: "compress", done, total }),
      );

      const formData = new FormData();
      prepared.forEach((file) => formData.append("scan_file", file, file.name));
      formData.append("fill_threshold", String(fillThreshold || 0.28));

      // 2) Yuborish va 3) serverda tekshirish.
      setProgress({ stage: "upload", percent: 0 });
      const data = await checkNativeTest(testId, formData, (percent) =>
        setProgress(percent >= 100 ? { stage: "check" } : { stage: "upload", percent }),
      );
      setScanSession(data);
      setScanFiles([]);

      showToast({
        type: "success",
        title: "Tekshiruv yakunlandi",
        message: "Javob varaqalari muvaffaqiyatli tekshirildi.",
        duration: 6000,
      });
    } catch (error) {
      const message =
        error?.response?.data?.detail ||
        error?.message ||
        "Javob varaqasini tekshirishda xatolik yuz berdi.";

      setErrorMessage(message);

      showToast({
        type: "error",
        title: "Tekshiruv xatosi",
        message,
        duration: 7000,
      });
    } finally {
      setSubmitting(false);
      setProgress(null);
    }
  }

  const results = scanSession?.results || [];
  const resultsRef = useRef(null);

  // Telefonda natija pastda qolib ketmasin — tekshiruvdan keyin unga o'tamiz.
  useEffect(() => {
    if (scanSession?.id && resultsRef.current) {
      resultsRef.current.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, [scanSession?.id]);

  function handleNameSaved(updated) {
    setScanSession((session) => ({
      ...session,
      results: session.results.map((result) => result.id === updated.id ? { ...updated, student_name_preview: result.student_name_preview } : result),
    }));
  }

  async function handleCorrectAnswer(result, questionNumber, answer) {
    try {
      await correctNativeScanAnswer(result.id, questionNumber, answer);
      const refreshed = await getScanSession(scanSession.id);
      setScanSession((previous) => ({
        ...refreshed,
        results: refreshed.results.map((row) => ({
          ...row,
          student_name_preview: previous?.results.find((item) => item.id === row.id)?.student_name_preview,
        })),
      }));
      showToast({
        type: "success",
        title: "Javob yangilandi",
        message: `${questionNumber}-savol va o‘quvchi natijasi qayta hisoblandi.`,
        duration: 3500,
      });
    } catch (error) {
      const message = error?.response?.data?.detail || error?.message || "Javobni saqlashda xatolik yuz berdi.";
      showToast({ type: "error", title: "Javob saqlanmadi", message, duration: 6000 });
    }
  }

  return (
    <Stack gap="lg">
      <DashboardBreadcrumbs testId={testId} current="Variant tekshirish" />
      <Group justify="space-between" align="flex-start" gap="sm">
        <Box>
          <Button
            variant="subtle"
            leftSection={<IconArrowLeft size={18} />}
            onClick={() => navigate(`/dashboard/${testId}`)}
            mb="sm"
          >
            Testga qaytish
          </Button>

          <Title order={2}>Variant tekshirish</Title>

          <Text c="dimmed">
            Javob varaqalarini yuklang, tizim natijani fayllar kesimida chiqaradi.
          </Text>
        </Box>

        {scanSession?.id ? (
          <Group gap="sm">
            <Menu position="bottom-end" withinPortal>
              <Menu.Target>
                <Button variant="light" radius="xl" leftSection={<IconFileTypeDocx size={18} />}>
                  Natijani yuklash
                </Button>
              </Menu.Target>
              <Menu.Dropdown>
                <Menu.Item
                  component="a"
                  href={apiUrl(`/word-native/check-sessions/${scanSession.id}/docx/`)}
                  target="_blank"
                  leftSection={<IconFileTypeDocx size={16} />}
                >
                  Word (.docx)
                </Menu.Item>
                <Menu.Item
                  component="a"
                  href={apiUrl(`/word-native/check-sessions/${scanSession.id}/pdf/`)}
                  target="_blank"
                  leftSection={<IconFileTypePdf size={16} />}
                >
                  PDF (.pdf)
                </Menu.Item>
              </Menu.Dropdown>
            </Menu>

            <Menu position="bottom-end" withinPortal>
              <Menu.Target>
                <Button variant="light" color="orange" radius="xl" leftSection={<IconChartBar size={18} />}>
                  Eng kam ishlangan savollar
                </Button>
              </Menu.Target>
              <Menu.Dropdown>
                <Menu.Item
                  component="a"
                  href={apiUrl(`/word-native/check-sessions/${scanSession.id}/least-worked/docx/`)}
                  target="_blank"
                  leftSection={<IconFileTypeDocx size={16} />}
                >
                  Word (.docx)
                </Menu.Item>
                <Menu.Item
                  component="a"
                  href={apiUrl(`/word-native/check-sessions/${scanSession.id}/least-worked/pdf/`)}
                  target="_blank"
                  leftSection={<IconFileTypePdf size={16} />}
                >
                  PDF (.pdf)
                </Menu.Item>
              </Menu.Dropdown>
            </Menu>
          </Group>
        ) : null}
      </Group>

      <CheckUploadPanel
        scanFiles={scanFiles}
        fillThreshold={fillThreshold}
        submitting={submitting}
        progress={progress}
        onFilesChange={setScanFiles}
        onThresholdChange={setFillThreshold}
        onSubmit={handleSubmit}
      />

      <ErrorState message={errorMessage} />

      {scanSession ? (
        <Stack gap="lg" ref={resultsRef} style={{ scrollMarginTop: 16 }}>
          <ScanSessionSummary results={results} />

          {results.length === 0 ? (
            <Alert color="yellow" radius="lg" icon={<IconAlertCircle size={18} />}>
              Tekshiruv natijasi bo‘sh qaytdi.
            </Alert>
          ) : (
            <ScanResultsTable results={results} onCorrectAnswerChange={handleCorrectAnswer} onNameSaved={handleNameSaved} />
          )}
        </Stack>
      ) : null}
    </Stack>
  );
}
