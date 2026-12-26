import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Badge, Button, Card, Group, Modal, SimpleGrid, Stack, Text, TextInput, Title } from "@mantine/core";
import { IconDownload, IconFolder, IconTrash, IconUpload } from "@tabler/icons-react";

import { syncServerTests } from "../api/client";
import {
  createMonitoring,
  deleteMonitoring,
  getMonitorings,
  getNativeTests,
  restoreNativeTestFromCombinedWord,
} from "../api/wordNativeApi";

import { BubbleRow } from "../components/ui/Bubbles";
import CountUp from "../components/ui/CountUp";
import EmptyState from "../components/ui/EmptyState";
import ConfirmModal from "../components/ui/ConfirmModal";
import ErrorState from "../components/ui/ErrorState";
import LoadingState from "../components/ui/LoadingState";
import { useToast } from "../components/ui/ToastProvider";
import { SortableCard, useCardOrder } from "../components/ui/SortableCards";

export default function WordNativeHomePage() {
  const navigate = useNavigate();
  const { showToast } = useToast();

  const [tests, setTests] = useState([]);
  const [monitorings, setMonitorings] = useState([]);
  const { orderedItems: orderedMonitorings, dragProps } = useCardOrder(monitorings, "test-generator:monitoring-order");
  const [loading, setLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState("");

  const [monitorModalOpen, setMonitorModalOpen] = useState(false);
  const [monitorTitle, setMonitorTitle] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [monitoringToDelete, setMonitoringToDelete] = useState(null);
  const [deletingMonitoring, setDeletingMonitoring] = useState(false);
  const [importingBundle, setImportingBundle] = useState(false);
  const [serverConnected, setServerConnected] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const bundleInputRef = useRef(null);

  async function loadTests() {
    try {
      setLoading(true);
      setErrorMessage("");

      const [testData, monitoringData] = await Promise.all([
        getNativeTests(),
        getMonitorings(),
      ]);
      setTests(testData);
      setMonitorings(monitoringData);
    } catch (error) {
      setErrorMessage(
        error?.response?.data?.detail ||
          error?.message ||
          "Testlar ro‘yxatini yuklashda xatolik yuz berdi."
      );
    } finally {
      setLoading(false);
    }
  }

  // Localhostda sahifa ochilganda botda tuzilgan testlar o‘zi keladi, tugma bosilsa natija doim aytiladi.
  async function syncFromServer(asked) {
    setSyncing(true);
    try {
      const result = await syncServerTests();
      setServerConnected(result.connected);
      if (!result.connected) return;
      const parts = [
        result.added ? `${result.added} ta yangi test keldi` : "",
        result.updated ? `${result.updated} ta test yangilandi` : "",
        result.failed ? `${result.failed} ta test kelmadi, keyinroq qayta urining` : "",
      ].filter(Boolean);
      if (asked || parts.length) {
        showToast({
          type: result.failed ? "error" : "success",
          title: "Botdagi testlar",
          message: parts.length ? `${parts.join(". ")}.` : "Yangi test yo‘q, hammasi joyida.",
        });
      }
      if (result.added || result.updated) {
        const [testData, monitoringData] = await Promise.all([getNativeTests(), getMonitorings()]);
        setTests(testData);
        setMonitorings(monitoringData);
      }
    } catch (error) {
      if (error?.response?.status === 502) setServerConnected(true);
      if (asked) showToast({ type: "error", title: "Testlar olinmadi", message: error?.response?.data?.detail || error?.message });
    } finally {
      setSyncing(false);
    }
  }

  async function handleBundleImport(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    try {
      setImportingBundle(true);
      const imported = await restoreNativeTestFromCombinedWord(file);
      showToast({
        type: "success",
        title: "Test tiklandi",
        message: `${imported.title}: ${imported.variant_count} ta variant saqlandi.${imported.answers_ready ? " Javoblar ham joyida." : " Javob kalitlarini Javoblarni kiritish sahifasida to‘ldiring."}`,
        duration: 5000,
      });
      navigate(`/dashboard/${imported.id}`);
    } catch (error) {
      showToast({
        type: "error",
        title: "Test tiklanmadi",
        message: error?.response?.data?.detail || error?.message || "Tiklash faylini o‘qib bo‘lmadi.",
        duration: 7000,
      });
    } finally {
      setImportingBundle(false);
    }
  }

  async function handleCreateMonitoring(event) {
    event.preventDefault();
    if (!monitorTitle.trim()) return;
    try {
      setSubmitting(true);
      const created = await createMonitoring(monitorTitle.trim());
      showToast({
        type: "success",
        title: "Monitoring ochildi",
        message: `${created.title} monitoringiga test qo‘shishingiz mumkin.`,
        duration: 6000,
      });
      setMonitorModalOpen(false);
      setMonitorTitle("");
      await loadTests();
      navigate(`/dashboard/monitorings/${created.id}`);
    } catch (error) {
      showToast({
        type: "error",
        title: "Monitoring ochilmadi",
        message:
          error?.response?.data?.detail ||
          error?.message ||
          "Monitoring ochishda xatolik yuz berdi.",
        duration: 7000,
      });
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDeleteMonitoring() {
    if (!monitoringToDelete) return;
    try {
      setDeletingMonitoring(true);
      await deleteMonitoring(monitoringToDelete.id);
      showToast({
        type: "success",
        title: "Monitoring o‘chirildi",
        message: `“${monitoringToDelete.title}” va uning ichidagi testlar o‘chirildi.`,
        duration: 5000,
      });
      setMonitoringToDelete(null);
      await loadTests();
    } catch (error) {
      showToast({
        type: "error",
        title: "Monitoring o‘chirilmadi",
        message: error?.response?.data?.detail || error?.message || "O‘chirishda xatolik yuz berdi.",
        duration: 7000,
      });
    } finally {
      setDeletingMonitoring(false);
    }
  }

  useEffect(() => {
    let active = true;
    Promise.all([getNativeTests(), getMonitorings()])
      .then(([testData, monitoringData]) => {
        if (active) {
          setTests(testData);
          setMonitorings(monitoringData);
          setErrorMessage("");
        }
      })
      .catch((error) => {
        if (active) {
          setErrorMessage(error?.response?.data?.detail || error?.message || "Testlar ro‘yxatini yuklashda xatolik yuz berdi.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (["localhost", "127.0.0.1"].includes(window.location.hostname)) Promise.resolve().then(() => syncFromServer(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (loading) {
    return <LoadingState />;
  }

  return (
    <Stack gap="lg">
      <section className="hero">
        <div className="hero__text">
          <BubbleRow className="bubble-cycle" size={34} />
          <h1 className="hero__title">
            <span className="word-mask">
              <span className="word" style={{ "--w": 0 }}>Testlar</span>
            </span>{" "}
            <span className="word-mask">
              <span className="word" style={{ "--w": 1 }}>xonasi</span>
            </span>
          </h1>
          <p className="hero__lead">
            Word fayldan random variantlar yarating, javob varaqasini skanerlang
            va natijani avtomatik oling.
          </p>

          <Group gap="sm" mt="lg">
            <input ref={bundleInputRef} type="file" hidden onChange={handleBundleImport} />
            <Button
              className="soft-button"
              size="lg"
              radius="xl"
              color="dark"
              leftSection={<IconFolder size={22} />}
              onClick={() => setMonitorModalOpen(true)}
            >
              Monitoring ochish
            </Button>
            <Button variant="white" color="dark" size="lg" radius="xl" loading={importingBundle} leftSection={<IconUpload size={20} />} onClick={() => bundleInputRef.current?.click()}>
              Testni tiklash
            </Button>
            {serverConnected ? (
              <Button variant="white" color="dark" size="lg" radius="xl" loading={syncing} leftSection={<IconDownload size={20} />} onClick={() => syncFromServer(true)}>
                Botdagi testlarni olish
              </Button>
            ) : null}
          </Group>
        </div>

        <div className="hero__stats">
          <div className="hero__stat" style={{ "--s": 0 }}>
            <strong><CountUp value={tests.length} /></strong>
            <span>test</span>
          </div>
          <div className="hero__stat" style={{ "--s": 1 }}>
            <strong>
              <CountUp value={tests.reduce(
                (sum, item) => sum + (item.variant_count || item.variants_count || 0),
                0
              )} />
            </strong>
            <span>variant</span>
          </div>
        </div>
      </section>

      <ErrorState message={errorMessage} />

      {!errorMessage && monitorings.length === 0 ? (
        <EmptyState
          title="Hali monitoring yo‘q"
          description="Avval monitoringni oching. Keyin uning ichida turli sinf va fanlardan testlar yarating."
          buttonLabel="Monitoring ochish"
          onButtonClick={() => setMonitorModalOpen(true)}
        />
      ) : null}

      {!errorMessage && monitorings.length > 0 ? (
        <>
        <Text className="desktop-only" c="dimmed" size="sm">Kartalarni sichqoncha bilan bosib surib tartiblang.</Text>
        <SimpleGrid cols={{ base: 2, sm: 2, xl: 3 }} spacing={{ base: "xs", sm: "lg" }}>
          {orderedMonitorings.map((monitoring, index) => (
            <SortableCard key={monitoring.id} id={monitoring.id} dragProps={dragProps}>
            <Card
              className={`tile tone-${index % 5} clickable-card tile-in`}
              radius="xl"
              p="xl"
              onClick={() => navigate(`/dashboard/monitorings/${monitoring.id}`)}
              style={{ cursor: "pointer", "--i": index }}
            >
              <Stack gap="md">
                <Group justify="space-between">
                  <div className="tile__count"><strong>{monitoring.tests_count || 0}</strong><span>test</span></div>
                  <Group gap="xs" wrap="nowrap">
                    <Button
                      color="red"
                      variant="light"
                      radius="xl"
                      size="compact-md"
                      aria-label={`${monitoring.title} monitoringini o‘chirish`}
                      onClick={(event) => { event.stopPropagation(); setMonitoringToDelete(monitoring); }}
                    >
                      <IconTrash size={18} />
                    </Button>
                    <IconFolder className="desktop-only" size={28} />
                  </Group>
                </Group>
                <div>
                  <Title order={4} lineClamp={2}>{monitoring.title}</Title>
                  <Text className="desktop-only" c="dimmed" size="sm" mt={6}>Sinf va fanlar bo‘yicha testlar</Text>
                </div>
                <Group className="desktop-only" justify="space-between">
                  <Badge color="dark" variant="white">{monitoring.tests_count || 0} ta test</Badge>
                  <Button color="dark" radius="xl" onClick={(event) => { event.stopPropagation(); navigate(`/dashboard/monitorings/${monitoring.id}`); }}>
                    Ochish
                  </Button>
                </Group>
              </Stack>
            </Card>
            </SortableCard>
          ))}
        </SimpleGrid>
        </>
      ) : null}

      <Modal opened={monitorModalOpen} onClose={() => setMonitorModalOpen(false)} title="Yangi monitoring ochish" radius="xl" centered>
        <form onSubmit={handleCreateMonitoring}>
          <Stack>
            <TextInput label="Monitoring nomi" placeholder="Masalan: 4-monitoring" value={monitorTitle} onChange={(event) => setMonitorTitle(event.currentTarget.value)} required maxLength={120} />
            <Group justify="flex-end">
              <Button variant="light" radius="xl" onClick={() => setMonitorModalOpen(false)} disabled={submitting}>Bekor qilish</Button>
              <Button type="submit" radius="xl" loading={submitting}>Ochish</Button>
            </Group>
          </Stack>
        </form>
      </Modal>
      <ConfirmModal
        opened={Boolean(monitoringToDelete)}
        title="Monitoringni o‘chirish"
        message={monitoringToDelete
          ? `“${monitoringToDelete.title}” ichidagi ${monitoringToDelete.tests_count || 0} ta test, variantlar va tekshiruv natijalari ham butunlay o‘chadi. Davom etasizmi?`
          : ""}
        confirmLabel="Monitoring va testlarni o‘chirish"
        loading={deletingMonitoring}
        onClose={() => { if (!deletingMonitoring) setMonitoringToDelete(null); }}
        onConfirm={handleDeleteMonitoring}
      />
    </Stack>
  );
}
