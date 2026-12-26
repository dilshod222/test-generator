import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  Alert,
  Box,
  Button,
  Card,
  Group,
  Loader,
  SimpleGrid,
  Stack,
  Text,
  Title,
} from "@mantine/core";
import {
  IconAlertCircle,
  IconArrowLeft,
  IconDownload,
  IconScan,
} from "@tabler/icons-react";

import { apiUrl } from "../api/client";
import { getNativeTest } from "../api/wordNativeApi";
import NativeVariantCard from "../components/wordNative/NativeVariantCard";

export default function WordNativeDetailPage() {
  const navigate = useNavigate();
  const { testId } = useParams();

  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState("");

  async function loadTest() {
    try {
      setLoading(true);
      setErrorMessage("");

      const response = await getNativeTest(testId);
      setData(response);
    } catch (error) {
      setErrorMessage(
        error?.response?.data?.detail ||
          error?.message ||
          "Test ma'lumotlarini yuklashda xatolik yuz berdi."
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadTest();
  }, [testId]);

  if (loading) {
    return (
      <Stack align="center" py={60}>
        <Loader />
        <Text c="dimmed">Yuklanmoqda...</Text>
      </Stack>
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
  const variants = data?.variants || [];

  return (
    <Stack gap="lg">
      <Group justify="space-between" align="flex-start">
        <Box>
          <Button
            variant="subtle"
            leftSection={<IconArrowLeft size={18} />}
            onClick={() => navigate("/dashboard")}
            mb="sm"
          >
            Dashboard
          </Button>

          <Title order={2}>{test?.title}</Title>
          <Text c="dimmed">{test?.subject || "Fan kiritilmagan"}</Text>
        </Box>

        <Group>
          <Button
            variant="light"
            radius="xl"
            leftSection={<IconDownload size={18} />}
            component="a"
            href={apiUrl(`/word-native/tests/${testId}/zip/`)}
            target="_blank"
          >
            ZIP yuklab olish
          </Button>

          <Button
            radius="xl"
            leftSection={<IconScan size={18} />}
            onClick={() => navigate(`/dashboard/${testId}/check`)}
          >
            Variant tekshirish
          </Button>
        </Group>
      </Group>

      <SimpleGrid cols={{ base: 1, sm: 3 }}>
        <Card className="glass-card" radius="xl" p="lg">
          <Text c="dimmed" size="sm">Savollar</Text>
          <Title order={3}>{test?.question_count || 0}</Title>
        </Card>

        <Card className="glass-card" radius="xl" p="lg">
          <Text c="dimmed" size="sm">Variantlar</Text>
          <Title order={3}>{variants.length}</Title>
        </Card>

        <Card className="glass-card" radius="xl" p="lg">
          <Text c="dimmed" size="sm">Javob varaqasi</Text>
          <Title order={3}>{test?.include_answer_sheet ? "Bor" : "Yo‘q"}</Title>
        </Card>
      </SimpleGrid>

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
