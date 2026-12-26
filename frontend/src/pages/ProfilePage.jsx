import { useEffect, useState } from "react";
import { Button, Card, PasswordInput, Stack, TextInput } from "@mantine/core";

import { getAccount, updateProfile } from "../api/client";
import ErrorState from "../components/ui/ErrorState";
import LoadingState from "../components/ui/LoadingState";
import PageHeader from "../components/ui/PageHeader";
import { useToast } from "../components/ui/ToastProvider";

const EMPTY = { name: "", username: "", current_password: "", new_password: "" };

export default function ProfilePage() {
  const { showToast } = useToast();
  const [form, setForm] = useState(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    getAccount()
      .then(({ name, username }) => setForm({ ...EMPTY, name: name || "", username: username || "" }))
      .catch(() => { setForm(EMPTY); setError("Ma’lumotlarni yuklab bo‘lmadi. Sahifani yangilang."); });
  }, []);

  if (!form) return <LoadingState />;

  const field = (key) => ({
    value: form[key],
    onChange: (event) => {
      const { value } = event.currentTarget;
      setForm((current) => ({ ...current, [key]: value }));
    },
  });

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    try {
      setSaving(true);
      const saved = await updateProfile(form);
      setForm({ ...EMPTY, ...saved });
      showToast({ type: "success", title: "Saqlandi", message: `Loginingiz: ${saved.username}`, duration: 5000 });
      window.dispatchEvent(new Event("account-changed"));
    } catch (requestError) {
      setError(requestError?.response?.data?.detail || "Saqlab bo‘lmadi. Internetni tekshirib, qayta urining.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <Stack gap="lg">
      <PageHeader title="Hisobim" description="Ism, login va parolni shu yerda o‘zgartirasiz." />
      <Card withBorder radius="xl" p="xl" maw={520}>
        <form onSubmit={handleSubmit}>
          <Stack>
            <TextInput label="Ism va familiya" autoComplete="name" maxLength={150} required {...field("name")} />
            <TextInput label="Login" description="Lotin harflari, raqam, nuqta yoki _" autoComplete="username" autoCapitalize="none" maxLength={30} required {...field("username")} />
            <PasswordInput label="Yangi parol" description="Kamida 8 belgi. O‘zgartirmasangiz, bo‘sh qoldiring." autoComplete="new-password" {...field("new_password")} />
            <PasswordInput label="Hozirgi parol" description="O‘zgarishni tasdiqlash uchun kerak." autoComplete="current-password" required {...field("current_password")} />
            <ErrorState message={error} />
            <Button type="submit" radius="xl" loading={saving}>Saqlash</Button>
          </Stack>
        </form>
      </Card>
    </Stack>
  );
}
