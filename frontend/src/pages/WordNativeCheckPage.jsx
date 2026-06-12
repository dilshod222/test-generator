import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Alert, Box, Button, Group, Stack, Text, Title } from "@mantine/core";
import {
  IconAlertCircle,
  IconArrowLeft,
  IconFileTypeDocx,
} from "@tabler/icons-react";

import { apiUrl } from "../api/client";
import { checkNativeTest } from "../api/wordNativeApi";
import CheckUploadPanel from "../components/wordNative/CheckUploadPanel";
import ErrorState from "../components/ui/ErrorState";
import ScanResultsTable from "../components/wordNative/ScanResultsTable";
import ScanSessionSummary from "../components/wordNative/ScanSessionSummary";
import { useToast } from "../components/ui/ToastProvider";

export default function WordNativeCheckPage() {
  const navigate = useNavigate();
  const { testId } = useParams();
  const { showToast } = useToast();

  const [scanFile, setScanFile] = useState(null);
  const [fillThreshold, setFillThreshold] = useState(0.28);
  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");
  const [scanSession, setScanSession] = useState(null);

  async function handleSubmit(event) {
    event.preventDefault();

    if (!scanFile) {
      setErrorMessage("Tekshirish uchun scan fayl yuklang.");
      return;
    }

    const formData = new FormData();
    formData.append("scan_file", scanFile);
    formData.append("fill_threshold", String(fillThreshold || 0.28));

    try {
      setSubmitting(true);
      setErrorMessage("");

      const data = await checkNativeTest(testId, formData);
      setScanSession(data);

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
    }
  }

  const results = scanSession?.results || [];

  return (
    <Stack gap="lg">
      <Group justify="space-between" align="flex-start">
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
          <Button
            variant="light"
            radius="xl"
            leftSection={<IconFileTypeDocx size={18} />}
            component="a"
            href={apiUrl(`/word-native/check-sessions/${scanSession.id}/docx/`)}
            target="_blank"
          >
            Natijani DOCX yuklash
          </Button>
        ) : null}
      </Group>

      <CheckUploadPanel
        scanFile={scanFile}
        fillThreshold={fillThreshold}
        submitting={submitting}
        onFileChange={setScanFile}
        onThresholdChange={setFillThreshold}
        onSubmit={handleSubmit}
      />

      <ErrorState message={errorMessage} />

      {scanSession ? (
        <Stack gap="lg">
          <ScanSessionSummary results={results} />

          {results.length === 0 ? (
            <Alert color="yellow" radius="lg" icon={<IconAlertCircle size={18} />}>
              Tekshiruv natijasi bo‘sh qaytdi.
            </Alert>
          ) : (
            <ScanResultsTable results={results} />
          )}
        </Stack>
      ) : null}
    </Stack>
  );
}