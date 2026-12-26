import { useEffect, useState } from "react";
import { Badge, Card, Group, SimpleGrid, Stack, Text, Title } from "@mantine/core";

import { getUsers } from "../api/client";
import ErrorState from "../components/ui/ErrorState";
import LoadingState from "../components/ui/LoadingState";
import PageHeader from "../components/ui/PageHeader";

const pad = (number) => String(number).padStart(2, "0");

function formatDate(value) {
  if (!value) return "hali kirmagan";
  const date = new Date(value);
  return `${pad(date.getDate())}.${pad(date.getMonth() + 1)}.${date.getFullYear()} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

const isOnline = (value) => Boolean(value) && Date.now() - new Date(value).getTime() < 10 * 60 * 1000;

export default function UsersPage() {
  const [users, setUsers] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    getUsers()
      .then(setUsers)
      .catch((requestError) => {
        setUsers([]);
        setError(requestError?.response?.status === 404
          ? "Bu sahifa faqat sayt egasiga ochiq."
          : "Ro‘yxatni yuklab bo‘lmadi. Sahifani yangilang.");
      });
  }, []);

  if (!users) return <LoadingState />;

  return (
    <Stack gap="lg">
      <PageHeader
        title="Foydalanuvchilar"
        description={error ? "" : `${users.length} ta hisob. Bu sahifani faqat siz ko‘rasiz.`}
      />
      <ErrorState message={error} />
      <SimpleGrid cols={{ base: 1, sm: 2, xl: 3 }} spacing="lg">
        {users.map((user) => (
          <Card key={user.id} withBorder radius="xl" p="lg">
            <Stack gap="sm">
              <Group justify="space-between" wrap="nowrap" align="flex-start">
                <div style={{ minWidth: 0 }}>
                  <Title order={4} lineClamp={2}>{user.name}</Title>
                  <Text c="dimmed" size="sm" truncate>{user.username}</Text>
                </div>
                {isOnline(user.last_seen) ? <Badge color="cyan" variant="light" style={{ flex: "none" }}>Hozir faol</Badge> : null}
              </Group>
              <Group gap="xs">
                <Badge color="dark" variant="light">{user.tests} ta test</Badge>
                {user.telegram ? <Badge variant="light">Telegram ulangan</Badge> : null}
                {user.you ? <Badge color="yellow" variant="light">Siz</Badge> : null}
              </Group>
              <Text size="sm">Ro‘yxatdan o‘tgan: {formatDate(user.joined)}</Text>
              <Text size="sm">Oxirgi faollik: {formatDate(user.last_seen)}</Text>
            </Stack>
          </Card>
        ))}
      </SimpleGrid>
    </Stack>
  );
}
