import { useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Alert, Button, Card, Group, Loader, Select, SimpleGrid, Stack, Text, Title } from "@mantine/core";
import { FULL_CREDIT, FULL_CREDIT_LABEL } from "../utils/answerKey";
import { api } from "../api/client";
import DashboardBreadcrumbs from "../components/ui/DashboardBreadcrumbs";

export default function WordNativeAnswersPage() {
  const { testId } = useParams();
  const navigate = useNavigate();
  const fileInputRef = useRef(null);
  const excelInputRef = useRef(null);
  const [data, setData] = useState(null);
  const [answers, setAnswers] = useState({});
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [saving, setSaving] = useState(false);
  const [uploadingSource, setUploadingSource] = useState(false);
  const [uploadingExcel, setUploadingExcel] = useState(false);
  const [dirty, setDirty] = useState(false);

  async function loadAnswers() {
    const { data: result } = await api.get(`/word-native/tests/${testId}/answer-key/`);
    setData(result);
    setAnswers(Object.fromEntries(result.questions.map(question => [question.id, question.answer || ""])));
  }

  useEffect(() => {
    let active = true;
    api.get(`/word-native/tests/${testId}/answer-key/`).then(({ data: result }) => {
      if (!active) return;
      setData(result);
      setAnswers(Object.fromEntries(result.questions.map(question => [question.id, question.answer || ""])));
    }).catch(e => { if (active) setError(e?.response?.data?.detail || "Javoblar sahifasi yuklanmadi."); });
    return () => { active = false; };
  }, [testId]);

  useEffect(() => {
    const warn = event => { if (dirty) { event.preventDefault(); event.returnValue = ""; } };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  async function uploadSourceWord(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    const form = new FormData();
    form.append("word_file", file);
    setUploadingSource(true); setError(""); setMessage("");
    try {
      await api.post(`/word-native/tests/${testId}/answer-key/source-word/`, form, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      await loadAnswers();
      setDirty(false);
      setMessage("Asl Word fayli test bilan moslandi. Endi javoblarni bir marta kiriting.");
    } catch (e) {
      setError(e?.response?.data?.detail || "Asl Word faylini test bilan moslab bo‘lmadi.");
    } finally {
      setUploadingSource(false);
    }
  }

  async function uploadAnswerExcel(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    const form = new FormData();
    form.append("excel_file", file);
    if (data?.revision) form.append("revision", data.revision);
    setUploadingExcel(true); setError(""); setMessage("");
    try {
      const { data: result } = await api.post(`/word-native/tests/${testId}/answer-key/excel/`, form, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      setData(result);
      setAnswers(Object.fromEntries(result.questions.map(question => [question.id, question.answer || ""])));
      setDirty(false);
      setMessage(`Excel faylidagi javoblar yuklandi. ${result.saved_count} ta javob kiritilgan.`);
    } catch (e) {
      setError(e?.response?.data?.detail || "Excel faylidan javoblarni o‘qib bo‘lmadi.");
    } finally {
      setUploadingExcel(false);
    }
  }

  async function save() {
    setSaving(true); setError(""); setMessage("");
    try {
      const { data: result } = await api.put(`/word-native/tests/${testId}/answer-key/`, { answers, revision: data.revision });
      setData(result);
      setAnswers(Object.fromEntries(result.questions.map(question => [question.id, question.answer || ""])));
      setDirty(false);
      setMessage(result.ready
        ? "Javoblar saqlandi. Variantlarni tekshirish mumkin."
        : "Javoblar saqlandi. Qolganlarini keyin to‘ldirishingiz mumkin.");
    } catch (e) {
      setError(e?.response?.data?.detail || "Saqlashda xatolik. Kiritilgan javoblar sahifada saqlanib turibdi.");
    } finally { setSaving(false); }
  }

  function back() {
    if (!dirty || window.confirm("Saqlanmagan javoblar bor. Saqlamasdan chiqasizmi?")) navigate(`/dashboard/${testId}`);
  }

  const count = Object.values(answers).filter(Boolean).length;
  const needsSourceWord = Boolean(data?.restored_variants);

  return <Stack gap="lg">
    <DashboardBreadcrumbs testId={testId} current="Javoblarni kiritish" />
    <Group justify="space-between">
      <Button variant="light" onClick={back}>Testga qaytish</Button>
      {!needsSourceWord && <Button loading={saving} disabled={!data || !dirty} onClick={save}>Javoblarni saqlash</Button>}
    </Group>
    <Title order={2}>Javoblarni kiritish</Title>
    {error && <Alert color="red"><Text style={{ whiteSpace: "pre-line" }}>{error}</Text></Alert>}
    {message && <Alert color="green">{message}</Alert>}
    {!data && !error && <Loader />}
    {data && needsSourceWord && <Stack>
      <Alert color="blue">Tiklangan variantlarni asl savollar bilan moslash uchun test yaratilgan paytdagi, random qilinmagan original Word faylni yuklang. Fayl moslangach, javoblarni shu fayldagi savollar bo‘yicha bir marta kiritasiz.</Alert>
      <input
        ref={fileInputRef}
        type="file"
        accept=".docx,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        hidden
        onChange={uploadSourceWord}
      />
      <Button loading={uploadingSource} disabled={uploadingSource} onClick={() => fileInputRef.current?.click()}>
        Original Word faylni yuklash
      </Button>
    </Stack>}
    {data && !needsSourceWord && <>
      <Text fw={600}>{data.title} — {count} / {data.questions.length} ta javob kiritilgan{dirty ? " (saqlanmagan)" : ""}</Text>
      <Group>
        <input ref={excelInputRef} type="file" accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" hidden onChange={uploadAnswerExcel} />
        <Button variant="light" loading={uploadingExcel} disabled={uploadingExcel || saving} onClick={() => excelInputRef.current?.click()}>
          Excel faylidan javoblarni yuklash
        </Button>
        <Text size="sm" c="dimmed">Ustunlar: “Savol raqami” va “Javoblar”. Fayldagi javoblar joriy javoblar o‘rniga saqlanadi.</Text>
      </Group>
      <Alert color="blue">Original Word faylidagi savollar tartibiga qarab to‘g‘ri javoblarni kiriting. Dastur javob kalitlarini barcha variantlarga moslaydi.
        {" "}“To‘g‘ri javob yo‘q” tanlansa, shu savol uchun hammaga 1 ball beriladi — bo‘sh yoki bir nechta belgi qo‘yilgan bo‘lsa ham.
        Javoblarni qisman saqlab, keyin davom ettirishingiz mumkin.</Alert>
      <SimpleGrid cols={{ base: 1, sm: 2, lg: 3 }}>
        {data.questions.map(question => <Card key={question.id} withBorder radius="md" p="md">
          <Stack gap="sm">
            {question.file && <Text size="xs" c="dimmed">{question.file}</Text>}
            <Text fw={700}>Original {question.number}-savol</Text>
            <Text size="sm" lineClamp={3}>{question.text || "Formula yoki rasmli savol — original Word faylidan tekshiring."}</Text>
            <Select label="To‘g‘ri javob" aria-label={`${question.number}-savol javobi`}
              data={[{ value: "", label: "Hali kiritilmagan" }, ...["A", "B", "C", "D"].map(value => ({ value, label: value })), { value: FULL_CREDIT, label: FULL_CREDIT_LABEL }]}
              value={answers[question.id] || ""} disabled={saving} allowDeselect={false}
              onChange={value => { setAnswers(current => ({ ...current, [question.id]: value || "" })); setDirty(true); setMessage(""); }} />
          </Stack>
        </Card>)}
      </SimpleGrid>
      <Group justify="flex-end"><Button loading={saving} disabled={!dirty} onClick={save}>Javoblarni saqlash</Button></Group>
    </>}
  </Stack>;
}
