import { useCallback, useEffect, useState } from "react";
import { ActionIcon, Badge, Card, Group, SimpleGrid, Stack, Text, Title } from "@mantine/core";
import { IconTrash } from "@tabler/icons-react";

import { deleteServerUser, deleteUser, getServerUsers, getUsers } from "../api/client";
import ConfirmModal from "../components/ui/ConfirmModal";
import ErrorState from "../components/ui/ErrorState";
import LoadingState from "../components/ui/LoadingState";
import PageHeader from "../components/ui/PageHeader";
import { useToast } from "../components/ui/ToastProvider";

const pad = (number) => String(number).padStart(2, "0");

function formatDate(value, empty) {
  if (!value) return empty;
  const date = new Date(value);
  return `${pad(date.getDate())}.${pad(date.getMonth() + 1)}.${date.getFullYear()} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

const isOnline = (value) => Boolean(value) && Date.now() - new Date(value).getTime() < 10 * 60 * 1000;
const sum = (users, field) => users.reduce((total, user) => total + user[field], 0);

function deleteWarning(user) {
  if (!user) return "";
  const work = user.tests
    ? `Uning ${user.tests} ta testi, ${user.variants} ta varianti va ${user.scans} ta tekshirilgan varag‘i ham butunlay o‘chadi. `
    : "Bu hisobda test yo‘q. ";
  return `“${user.name}” (${user.username}) hisobi${user.onServer ? " internetdagi serverdan" : ""} o‘chiriladi. ${work}Buni qaytarib bo‘lmaydi.`;
}

function UserCard({ user, onDelete }) {
  return (
    <Card withBorder radius="xl" p={{ base: "md", sm: "lg" }}>
      <Stack gap="sm">
        <Group justify="space-between" wrap="nowrap" align="flex-start">
          <div style={{ minWidth: 0 }}>
            <Title order={4} lineClamp={2}>{user.name}</Title>
            <Text c="dimmed" size="sm" truncate>{user.username}</Text>
          </div>
          {user.you ? <Badge color="yellow" variant="light" style={{ flex: "none" }}>Siz</Badge> : (
            <ActionIcon size="lg" radius="xl" color="red" variant="light" aria-label={`${user.username} hisobini o‘chirish`} onClick={onDelete}>
              <IconTrash size={18} />
            </ActionIcon>
          )}
        </Group>
        <div className="admin-counts">
          <div><strong>{user.tests}</strong><span>test</span></div>
          <div><strong>{user.variants}</strong><span>variant</span></div>
          <div><strong>{user.scans}</strong><span>varaq</span></div>
        </div>
        <Text size="sm">Ro‘yxatdan o‘tgan: {formatDate(user.joined, "noma’lum")}</Text>
        <Text size="sm">Oxirgi test: {formatDate(user.last_test, "hali yo‘q")}</Text>
        <Text size="sm">Oxirgi faollik: {formatDate(user.last_seen, "hali kirmagan")}</Text>
        {isOnline(user.last_seen) || user.telegram ? (
          <Group gap="xs">
            {isOnline(user.last_seen) ? <Badge color="cyan" variant="light">Hozir faol</Badge> : null}
            {user.telegram ? <Badge variant="light">Telegram ulangan</Badge> : null}
          </Group>
        ) : null}
      </Stack>
    </Card>
  );
}

function UserList({ users, onDelete }) {
  return (
    <SimpleGrid cols={{ base: 1, sm: 2, xl: 3 }} spacing={{ base: "sm", sm: "lg" }}>
      {users.map((user) => <UserCard key={user.id} user={user} onDelete={() => onDelete(user)} />)}
    </SimpleGrid>
  );
}

export default function UsersPage() {
  const { showToast } = useToast();
  const [users, setUsers] = useState(null);
  const [server, setServer] = useState(null);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState(null);
  const [deleting, setDeleting] = useState(false);

  const load = useCallback(() => getUsers()
    .then((rows) => { setUsers(rows); setError(""); })
    .catch((requestError) => {
      setUsers([]);
      setError(requestError?.response?.status === 404
        ? "Bu sahifa faqat sayt egasiga ochiq."
        : "Ro‘yxatni yuklab bo‘lmadi. Sahifani yangilang.");
    }), []);

  // Alohida yuklanadi: server javob bermasa ham shu kompyuterdagi ro‘yxat ochilaveradi.
  const loadServer = useCallback(() => getServerUsers()
    .then(setServer)
    .catch((requestError) => {
      const { status, data } = requestError?.response || {};
      if (status === 502) setServer({ connected: true, users: [], error: data?.detail });
    }), []);

  useEffect(() => { load(); loadServer(); }, [load, loadServer]);

  async function handleDelete() {
    setDeleting(true);
    try {
      await (selected.onServer ? deleteServerUser : deleteUser)(selected);
      showToast({ type: "success", title: "Hisob o‘chirildi", message: selected.name });
    } catch (requestError) {
      showToast({ type: "error", title: "Hisob o‘chirilmadi", message: requestError?.response?.data?.detail || "Qayta urinib ko‘ring." });
    }
    await (selected.onServer ? loadServer : load)();
    setDeleting(false);
    setSelected(null);
  }

  if (!users) return <LoadingState />;

  const totals = [
    ["foydalanuvchi", users.length],
    ["test", sum(users, "tests")],
    ["variant", sum(users, "variants")],
    ["tekshirilgan varaq", sum(users, "scans")],
  ];

  return (
    <Stack gap="lg">
      <PageHeader title="Admin panel" description={error ? "" : "Bu sahifani faqat siz ko‘rasiz."} />
      <ErrorState message={error} />
      {server?.connected ? (
        <Stack gap="sm">
          <Title order={3}>Internetdagi serverda</Title>
          {server.error ? <Text c="red">{server.error}</Text> : (
            <Text c="dimmed" size="sm">{server.users.length} ta foydalanuvchi. Bot va sayt orqali kirganlar shu yerda.</Text>
          )}
          <UserList users={server.users} onDelete={(user) => setSelected({ ...user, onServer: true })} />
        </Stack>
      ) : null}
      {server?.connected ? <Title order={3}>Shu kompyuterda</Title> : null}
      {error ? null : (
        <div className="admin-totals">
          {totals.map(([label, value]) => (
            <div key={label}><strong>{value}</strong><span>{label}</span></div>
          ))}
        </div>
      )}
      <UserList users={users} onDelete={setSelected} />
      <ConfirmModal
        opened={Boolean(selected)}
        title="Hisobni o‘chirish"
        message={deleteWarning(selected)}
        confirmLabel="Hisobni o‘chirish"
        loading={deleting}
        onClose={() => { if (!deleting) setSelected(null); }}
        onConfirm={handleDelete}
      />
    </Stack>
  );
}
