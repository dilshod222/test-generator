import { useEffect, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Alert, Button, CloseButton, Group, SimpleGrid, Stack, Text, TextInput, Title } from "@mantine/core";
import { IconAlertCircle, IconArrowLeft, IconPlus, IconSearch } from "@tabler/icons-react";

import { deleteNativeTest, getMonitoring, updateNativeTest } from "../api/wordNativeApi";
import ConfirmModal from "../components/ui/ConfirmModal";
import EmptyState from "../components/ui/EmptyState";
import ErrorState from "../components/ui/ErrorState";
import LoadingState from "../components/ui/LoadingState";
import { useToast } from "../components/ui/ToastProvider";
import { apiUrl } from "../api/client";
import NativeTestCard from "../components/wordNative/NativeTestCard";
import NativeTestEditModal from "../components/wordNative/NativeTestEditModal";
import { SortableCard, useCardOrder } from "../components/ui/SortableCards";
import DashboardBreadcrumbs, { getClassNumber } from "../components/ui/DashboardBreadcrumbs";

function searchWords(value) {
  return String(value || "").toLocaleLowerCase("uz")
    .normalize("NFKC")
    .replace(/(\d+)|(\p{L}+)/gu, (part) => ` ${part} `)
    .replace(/[^\p{L}\p{N}]+/gu, " ")
    .trim().split(/\s+/).filter(Boolean);
}

function matchesTestSearch(test, query) {
  const terms = searchWords(query);
  if (!terms.length) return true;
  const words = searchWords(`${test.title || ""} ${test.subject || ""}`);
  return terms.every((term, index) => {
    const next = terms[index + 1];
    if (/^\d+$/.test(term) && (next === "sinf" || next === "guruh")) {
      return words.some((word, i) => word === term && words[i + 1] === next);
    }
    return words.some((word) => /^\d+$/.test(term) ? word === term : word.startsWith(term));
  });
}

export default function WordNativeMonitoringPage() {
  const { monitoringId } = useParams();
  const [searchParams] = useSearchParams();
  const classNumber = searchParams.get("sinf") || "";
  const navigate = useNavigate();
  const { showToast } = useToast();
  const [data, setData] = useState(null);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState("");
  const [selectedTest, setSelectedTest] = useState(null);
  const [editOpened, setEditOpened] = useState(false);
  const [deleteOpened, setDeleteOpened] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const tests = data?.tests || [];
  const { orderedItems: orderedTests, dragProps } = useCardOrder(tests, `test-generator:tests-order:${monitoringId}`);
  const scopedTests = classNumber ? orderedTests.filter((test) => getClassNumber(test.title) === classNumber) : orderedTests;
  const visibleTests = scopedTests.filter((test) => matchesTestSearch(test, search));

  async function loadMonitoring() {
    try {
      setLoading(true);
      setErrorMessage("");
      setData(await getMonitoring(monitoringId));
    } catch (error) {
      setErrorMessage(error?.response?.data?.detail || error?.message || "Monitoringni yuklashda xatolik yuz berdi.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let active = true;
    getMonitoring(monitoringId)
      .then((result) => {
        if (active) {
          setData(result);
          setErrorMessage("");
        }
      })
      .catch((error) => {
        if (active) {
          setErrorMessage(error?.response?.data?.detail || error?.message || "Monitoringni yuklashda xatolik yuz berdi.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [monitoringId]);

  async function handleUpdate(payload) {
    if (!selectedTest) return;
    try {
      setSubmitting(true);
      await updateNativeTest(selectedTest.id, payload);
      setEditOpened(false);
      setSelectedTest(null);
      showToast({ type: "success", title: "Test yangilandi", message: "Test sozlamalari saqlandi." });
      await loadMonitoring();
    } catch (error) {
      showToast({ type: "error", title: "Xatolik", message: error?.response?.data?.detail || error?.message || "Testni yangilab bo‘lmadi." });
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDelete() {
    if (!selectedTest) return;
    try {
      setSubmitting(true);
      await deleteNativeTest(selectedTest.id);
      setDeleteOpened(false);
      setSelectedTest(null);
      showToast({ type: "success", title: "Test o‘chirildi", message: "Test monitoringdan olib tashlandi." });
      await loadMonitoring();
    } catch (error) {
      showToast({ type: "error", title: "Xatolik", message: error?.response?.data?.detail || error?.message || "Testni o‘chirib bo‘lmadi." });
    } finally {
      setSubmitting(false);
    }
  }

  if (loading) return <LoadingState />;
  if (errorMessage) return <ErrorState message={errorMessage} />;

  const monitoring = data?.monitoring;
  const isUnassigned = monitoring?.is_unassigned || String(monitoringId) === "unassigned";

  return (
    <Stack gap="lg">
      <DashboardBreadcrumbs monitoring={monitoring} classNumber={classNumber} />
      <Group justify="space-between" align="flex-start">
        <div>
          <Button variant="subtle" leftSection={<IconArrowLeft size={18} />} onClick={() => navigate("/dashboard")} mb="sm">
            Monitoringlar
          </Button>
          <Title order={2}>{monitoring?.title || "Monitoring"}</Title>
          <Text c="dimmed">Ichida turli sinf va fanlardan testlar saqlanadi.</Text>
        </div>
        {!isUnassigned ? (
          <Button radius="xl" leftSection={<IconPlus size={18} />} onClick={() => navigate(`/dashboard/new?monitoringId=${monitoringId}`)}>
            Test qo‘shish
          </Button>
        ) : null}
      </Group>

      {isUnassigned ? (
        <Alert color="yellow" radius="lg" icon={<IconAlertCircle size={18} />}>
          Bu testlar avval monitoringga biriktirilmagan. Yangi testni monitoring ichidan yarating.
        </Alert>
      ) : null}

      <div className="stat-strip">
        <div className="stat-strip__cell">
          <div className="stat-strip__label">Testlar</div>
          <div className="stat-strip__value">{tests.length}</div>
        </div>
        <div className="stat-strip__cell">
          <div className="stat-strip__label">Jami variantlar</div>
          <div className="stat-strip__value">{tests.reduce((sum, test) => sum + (test.variant_count || test.variants_count || 0), 0)}</div>
        </div>
      </div>

      <TextInput
        label="Testlarni qidirish"
        placeholder="Masalan, 9-sinf yoki 3-guruh"
        leftSection={<IconSearch size={18} />}
        rightSection={search ? <CloseButton aria-label="Qidiruvni tozalash" onClick={() => setSearch("")} /> : null}
        value={search}
        onChange={(event) => setSearch(event.currentTarget.value)}
        maw={480}
      />
      {search.trim() && <Text size="sm" c="dimmed">Topildi: {visibleTests.length} ta test</Text>}

      {visibleTests.length === 0 && search.trim() ? (
        <EmptyState title="Mos test topilmadi" description="Sinf, guruh yoki fan nomini tekshiring."
          buttonLabel="Qidiruvni tozalash" onButtonClick={() => setSearch("")} />
      ) : visibleTests.length === 0 ? (
        <EmptyState
          title={classNumber ? "Bu sinfda test topilmadi" : "Bu monitoringda hali test yo‘q"}
          description={classNumber ? "Barcha sinflarni ko‘rish uchun monitoring nomini bosing." : "Word fayl yuklab, shu monitoring ichida birinchi testni yarating."}
          buttonLabel={isUnassigned ? undefined : "Test yaratish"}
          onButtonClick={isUnassigned ? undefined : () => navigate(`/dashboard/new?monitoringId=${monitoringId}`)}
        />
      ) : (
        <>
        <Text className="desktop-only" c="dimmed" size="sm">Kartalarni sichqoncha bilan bosib surib tartiblang.</Text>
        <SimpleGrid cols={{ base: 1, sm: 2, xl: 3 }} spacing={{ base: "xs", sm: "lg" }}>
          {visibleTests.map((test, index) => (
            <SortableCard key={test.id} id={test.id} dragProps={dragProps}>
            <NativeTestCard
              test={test}
              tone={index}
              onOpen={() => navigate(`/dashboard/${test.id}`)}
              onDownloadQuestionsOnly={() => window.open(apiUrl(`/word-native/tests/${test.id}/questions.pdf/?titulsiz=1`), "_blank", "noopener,noreferrer")}
              onDownloadQuestions={() => window.open(apiUrl(`/word-native/tests/${test.id}/questions.pdf/`), "_blank", "noopener,noreferrer")}
              onDownloadAnswerSheets={() => window.open(apiUrl(`/word-native/tests/${test.id}/answer-sheets.pdf/`), "_blank", "noopener,noreferrer")}
              onDownloadZip={() => window.open(apiUrl(`/word-native/tests/${test.id}/zip/`), "_blank", "noopener,noreferrer")}
              onDownloadBackup={() => window.open(apiUrl(`/word-native/tests/${test.id}/backup/`), "_blank", "noopener,noreferrer")}
              onEdit={() => { setSelectedTest(test); setEditOpened(true); }}
              onDelete={() => { setSelectedTest(test); setDeleteOpened(true); }}
            />
            </SortableCard>
          ))}
        </SimpleGrid>
        </>
      )}

      <NativeTestEditModal opened={editOpened} test={selectedTest} submitting={submitting} onClose={() => setEditOpened(false)} onSubmit={handleUpdate} />
      <ConfirmModal
        opened={deleteOpened}
        title="Testni o‘chirish"
        message={selectedTest ? `“${selectedTest.title}” testini o‘chirmoqchimisiz?` : ""}
        confirmLabel="O‘chirish"
        color="red"
        loading={submitting}
        onClose={() => setDeleteOpened(false)}
        onConfirm={handleDelete}
      />
    </Stack>
  );
}
