import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button, SimpleGrid, Stack } from "@mantine/core";
import { IconCirclePlus } from "@tabler/icons-react";

import {
  deleteNativeTest,
  getNativeTests,
  updateNativeTest,
} from "../api/wordNativeApi";

import ConfirmModal from "../components/ui/ConfirmModal";
import EmptyState from "../components/ui/EmptyState";
import ErrorState from "../components/ui/ErrorState";
import LoadingState from "../components/ui/LoadingState";
import PageHeader from "../components/ui/PageHeader";
import { useToast } from "../components/ui/ToastProvider";
import NativeTestCard from "../components/wordNative/NativeTestCard";
import NativeTestEditModal from "../components/wordNative/NativeTestEditModal";

export default function WordNativeHomePage() {
  const navigate = useNavigate();
  const { showToast } = useToast();

  const [tests, setTests] = useState([]);
  const [loading, setLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState("");

  const [selectedTest, setSelectedTest] = useState(null);
  const [editModalOpen, setEditModalOpen] = useState(false);
  const [deleteModalOpen, setDeleteModalOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  async function loadTests() {
    try {
      setLoading(true);
      setErrorMessage("");

      const data = await getNativeTests();
      setTests(data);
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

  function openEditModal(test) {
    setSelectedTest(test);
    setEditModalOpen(true);
  }

  function openDeleteModal(test) {
    setSelectedTest(test);
    setDeleteModalOpen(true);
  }

  async function handleUpdate(payload) {
    if (!selectedTest) {
      return;
    }

    try {
      setSubmitting(true);

      await updateNativeTest(selectedTest.id, payload);

      showToast({
        type: "success",
        title: "Test yangilandi",
        message: "Test sozlamalari muvaffaqiyatli saqlandi.",
        duration: 6000,
      });

      setEditModalOpen(false);
      setSelectedTest(null);
      await loadTests();
    } catch (error) {
      showToast({
        type: "error",
        title: "Xatolik",
        message:
          error?.response?.data?.detail ||
          error?.message ||
          "Testni yangilashda xatolik yuz berdi.",
        duration: 7000,
      });
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDelete() {
    if (!selectedTest) {
      return;
    }

    try {
      setSubmitting(true);

      await deleteNativeTest(selectedTest.id);

      showToast({
        type: "success",
        title: "Test o‘chirildi",
        message: `${selectedTest.title} ro‘yxatdan olib tashlandi.`,
        duration: 6000,
      });

      setDeleteModalOpen(false);
      setSelectedTest(null);
      await loadTests();
    } catch (error) {
      showToast({
        type: "error",
        title: "Xatolik",
        message:
          error?.response?.data?.detail ||
          error?.message ||
          "Testni o‘chirishda xatolik yuz berdi.",
        duration: 7000,
      });
    } finally {
      setSubmitting(false);
    }
  }

  useEffect(() => {
    loadTests();
  }, []);

  if (loading) {
    return <LoadingState />;
  }

  return (
    <Stack gap="lg">
      <PageHeader
        title="Dashboard"
        description="Word testlar, avtomatik variantlar va javob varaqalarini boshqarish"
        rightSection={
          <Button
            className="soft-button"
            size="md"
            radius="xl"
            leftSection={<IconCirclePlus size={20} />}
            onClick={() => navigate("/dashboard/new")}
          >
            Yangi test yaratish
          </Button>
        }
      />

      <ErrorState message={errorMessage} />

      {!errorMessage && tests.length === 0 ? (
        <EmptyState
          title="Hali test yo‘q"
          description="Word fayl yuklab, avtomatik variantlar va javoblar varaqasini yarating."
          buttonLabel="Birinchi testni yaratish"
          onButtonClick={() => navigate("/dashboard/new")}
        />
      ) : null}

      {!errorMessage && tests.length > 0 ? (
        <SimpleGrid cols={{ base: 1, sm: 2, lg: 3 }}>
          {tests.map((test) => (
            <NativeTestCard
              key={test.id}
              test={test}
              onOpen={() => navigate(`/dashboard/${test.id}`)}
              onEdit={() => openEditModal(test)}
              onDelete={() => openDeleteModal(test)}
            />
          ))}
        </SimpleGrid>
      ) : null}

      <NativeTestEditModal
        opened={editModalOpen}
        test={selectedTest}
        submitting={submitting}
        onClose={() => setEditModalOpen(false)}
        onSubmit={handleUpdate}
      />

      <ConfirmModal
        opened={deleteModalOpen}
        title="Testni o‘chirish"
        message={
          selectedTest
            ? `"${selectedTest.title}" testini o‘chirmoqchimisiz? Bu amalni qaytarib bo‘lmaydi.`
            : ""
        }
        confirmLabel="O‘chirish"
        color="red"
        loading={submitting}
        onClose={() => setDeleteModalOpen(false)}
        onConfirm={handleDelete}
      />
    </Stack>
  );
}
