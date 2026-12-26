import { formatAnswerKey } from "../utils/answerKey";
import DashboardBreadcrumbs from "../components/ui/DashboardBreadcrumbs";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  Alert,
  Badge,
  Box,
  Button,
  Card,
  Center,
  Container,
  Divider,
  Group,
  Image,
  Loader,
  Paper,
  Progress,
  Radio,
  RingProgress,
  ScrollArea,
  SimpleGrid,
  Stack,
  Text,
  Title,
  UnstyledButton,
} from "@mantine/core";

import {
  getOnlineQuestion,
  getOnlineVariant,
  getOnlineVariants,
  submitOnlineVariant,
} from "../api/wordNativeOnlineApi";

const OPTION_LABELS = ["A", "B", "C", "D"];

function getStorageKey(testId, variantId) {
  return `word-native-online:${testId}:${variantId}`;
}

function normalizeAnswers(value) {
  if (!value || typeof value !== "object") {
    return {};
  }

  const normalized = {};

  Object.entries(value).forEach(([key, answer]) => {
    if (answer) {
      normalized[String(key)] = String(answer).toUpperCase();
    }
  });

  return normalized;
}

function getErrorMessage(error, fallback) {
  return (
    error?.response?.data?.detail ||
    error?.response?.data?.message ||
    error?.message ||
    fallback
  );
}

function ContentBlock({ content, compact = false }) {
  const text = content?.text || "";
  const images = Array.isArray(content?.images) ? content.images : [];

  const maxImageHeight = compact ? 54 : 240;

  return (
    <Stack gap={compact ? 2 : 8}>
      {images.length ? (
        <Stack gap={compact ? 2 : 8}>
          {images.map((image, index) => {
            const src = image?.data_url || image?.url || image?.src;

            if (!src) {
              return null;
            }

            return (
              <Box
                key={index}
                style={{
                  width: "100%",
                  overflow: "hidden",
                  background: "white",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                }}
              >
                <Image
                  src={src}
                  alt={`content-${index + 1}`}
                  fit="contain"
                  radius="sm"
                  mah={maxImageHeight}
                  styles={{
                    root: {
                      width: "100%",
                    },
                    image: {
                      width: "100%",
                      maxHeight: maxImageHeight,
                      objectFit: "contain",
                    },
                  }}
                />
              </Box>
            );
          })}
        </Stack>
      ) : null}

      {!images.length && text ? (
        <Text
          size={compact ? "sm" : "md"}
          lh={compact ? 1.2 : 1.5}
          fw={compact ? 600 : 700}
          style={{
            whiteSpace: "pre-wrap",
          }}
        >
          {text}
        </Text>
      ) : null}

      {!images.length && !text ? (
        <Text size="sm" c="dimmed">
          Ma’lumot topilmadi.
        </Text>
      ) : null}
    </Stack>
  );
}

function VariantSelectView({ data, loading, error, onOpenVariant }) {
  if (loading) {
    return (
      <Center h={360}>
        <Stack align="center" gap="md">
          <Loader size="lg" />
          <Text c="dimmed">Variantlar yuklanmoqda...</Text>
        </Stack>
      </Center>
    );
  }

  if (error) {
    return (
      <Alert color="red" radius="md" title="Online test ochilmadi">
        {error}
      </Alert>
    );
  }

  const variants = data?.variants || [];

  return (
    <Stack gap="xl">
      <Paper
        radius="xl"
        p="xl"
        withBorder
        style={{
          background: "#ffffff",
        }}
      >
        <Group justify="space-between" align="flex-start" gap="lg">
          <Box>
            <Badge variant="light" size="lg" mb="sm">
              Online test
            </Badge>

            <Title order={2}>{data?.test?.title || "Test"}</Title>

            <Text c="dimmed" mt={6}>
              Variantni tanlang. Shu variantdagi barcha savollar oldindan
              tayyorlanadi, keyin test ichida kutish bo‘lmaydi.
            </Text>
          </Box>

          <Group gap="xs">
            <Badge size="lg" variant="outline">
              {data?.test?.variant_count || variants.length} variant
            </Badge>

            <Badge size="lg" variant="outline">
              {data?.test?.question_count || 0} savol
            </Badge>
          </Group>
        </Group>
      </Paper>

      <SimpleGrid cols={{ base: 1, sm: 2, lg: 3 }} spacing="lg">
        {variants.map((variant) => (
          <Card key={variant.id} withBorder radius="xl" p="lg" shadow="sm">
            <Stack gap="md">
              <Group justify="space-between" align="center">
                <Box
                  style={{
                    width: 48,
                    height: 48,
                    borderRadius: 24,
                    background: "var(--graphite)",
                    color: "white",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    fontWeight: 900,
                    fontSize: 18,
                  }}
                >
                  {variant.variant_number}
                </Box>

                <Badge color={variant.online_ready ? "green" : "yellow"} variant="light">
                  {variant.online_ready ? "Tayyor" : "Tekshirish kerak"}
                </Badge>
              </Group>

              <Box>
                <Title order={4}>Variant {variant.variant_number}</Title>

                <Text size="sm" c="dimmed" mt={4}>
                  {variant.ready_questions}/{variant.question_count} savol online formatda tayyor
                </Text>
              </Box>

              <Progress
                value={
                  variant.question_count
                    ? (variant.ready_questions / variant.question_count) * 100
                    : 0
                }
                radius="xl"
                size="md"
              />

              <Button
                fullWidth
                radius="md"
                disabled={!variant.online_ready}
                onClick={() => onOpenVariant(variant.id)}
              >
                Testni ishlash
              </Button>
            </Stack>
          </Card>
        ))}
      </SimpleGrid>

      {!variants.length ? (
        <Alert color="yellow" radius="md">
          Bu test uchun variantlar topilmadi.
        </Alert>
      ) : null}
    </Stack>
  );
}

function PreparingVariantView({ progress, total }) {
  const percent = total ? Math.round((progress / total) * 100) : 0;

  return (
    <Container size="md" py="xl">
      <Paper withBorder radius="xl" p="xl">
        <Stack align="center" gap="lg">
          <Loader size="lg" />

          <Box ta="center">
            <Title order={3}>Variant tayyorlanmoqda</Title>

            <Text c="dimmed" mt={6}>
              Shu variantdagi savollar rasm formatida tayyorlanmoqda. Bu jarayon
              bir marta bo‘ladi, keyin testni kutmasdan ishlaysiz.
            </Text>
          </Box>

          <Box w="100%">
            <Group justify="space-between" mb={6}>
              <Text size="sm" fw={700}>
                Tayyorlanish
              </Text>

              <Text size="sm" c="dimmed">
                {progress}/{total}
              </Text>
            </Group>

            <Progress value={percent} radius="xl" size="lg" />
          </Box>
        </Stack>
      </Paper>
    </Container>
  );
}

function QuestionNavigator({ questions, answers, currentIndex, onSelect }) {
  return (
    <Paper
      withBorder
      radius="xl"
      p="md"
      pos="sticky"
      top={16}
      style={{
        width: 280,
        minWidth: 280,
        maxWidth: 280,
      }}
    >
      <Stack gap="md">
        <Box>
          <Text fw={800} size="lg">
            Savollar navigatori
          </Text>

          <Text size="sm" c="dimmed">
            Istalgan savolga bevosita o‘tish mumkin.
          </Text>
        </Box>

        <SimpleGrid cols={5} spacing={8}>
          {questions.map((question, index) => {
            const key = String(question.number);
            const answered = Boolean(answers[key]);

            let background = "var(--paper-2)";
            let color = "var(--graphite)";
            let border = "1px solid var(--line)";

            if (answered) {
              background = "var(--ink)";
              color = "white";
              border = "1px solid var(--ink)";
            }

            if (index === currentIndex) {
              background = "var(--graphite)";
              color = "white";
              border = "2px solid var(--graphite)";
            }

            return (
              <UnstyledButton
                key={question.number}
                onClick={() => onSelect(index)}
                style={{
                  width: 38,
                  height: 38,
                  borderRadius: 19,
                  background,
                  color,
                  border,
                  fontWeight: 900,
                  fontSize: 14,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  cursor: "pointer",
                  lineHeight: 1,
                }}
              >
                {question.number}
              </UnstyledButton>
            );
          })}
        </SimpleGrid>

        <Divider />

        <Group gap="xs">
          <Badge color="blue" variant="light">
            Javob berilgan
          </Badge>

          <Badge color="gray" variant="light">
            Bo‘sh
          </Badge>
        </Group>
      </Stack>
    </Paper>
  );
}

function OptionCard({ option, selected, onSelect }) {
  const borderColor = selected
    ? "var(--mantine-color-blue-5)"
    : "var(--mantine-color-gray-3)";

  const background = selected
    ? "var(--mantine-color-blue-0)"
    : "white";

  return (
    <Paper
      withBorder
      radius="lg"
      p={8}
      onClick={() => onSelect(option.label)}
      style={{
        cursor: "pointer",
        borderColor,
        background,
        transition: "160ms ease",
        height: 78,
        overflow: "hidden",
        width: "100%",
      }}
    >
      <Group
        align="center"
        wrap="nowrap"
        gap="sm"
        style={{
          height: "100%",
          minWidth: 0,
        }}
      >
        <Radio checked={selected} readOnly />

        <Badge radius="sm" variant="filled" size="md">
          {option.label}
        </Badge>

        <Box
          style={{
            flex: 1,
            height: "100%",
            minWidth: 0,
            overflow: "hidden",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
          }}
        >
          <ContentBlock content={option.content} compact />
        </Box>
      </Group>
    </Paper>
  );
}

function ResultPanel({ result, onRestart }) {
  const summary = result?.summary || {};
  const percent = summary.score_percent || 0;
  const details = Array.isArray(result?.details) ? result.details : [];

  return (
    <Stack gap="xl">
      <Paper withBorder radius="xl" p="xl">
        <Group justify="space-between" align="center" gap="xl">
          <Box>
            <Badge size="lg" variant="light" mb="sm">
              Natija
            </Badge>

            <Title order={2}>{result?.variant?.title || "Online test"}</Title>

            <Text c="dimmed" mt={6}>
              Test yakunlandi. Qayta ishlash uchun “Qayta boshlash” tugmasini
              bosing.
            </Text>
          </Box>

          <RingProgress
            size={140}
            thickness={14}
            roundCaps
            sections={[
              {
                value: percent,
                color: percent >= 70 ? "green" : percent >= 50 ? "yellow" : "red",
              },
            ]}
            label={
              <Text ta="center" fw={900} size="xl">
                {percent}%
              </Text>
            }
          />
        </Group>

        <SimpleGrid cols={{ base: 2, sm: 4 }} spacing="md" mt="xl">
          <Paper withBorder radius="lg" p="md">
            <Text size="sm" c="dimmed">
              Jami
            </Text>
            <Text fw={900} size="xl">
              {summary.total_questions}
            </Text>
          </Paper>

          <Paper withBorder radius="lg" p="md">
            <Text size="sm" c="dimmed">
              To‘g‘ri
            </Text>
            <Text fw={900} size="xl" c="green">
              {summary.correct_count}
            </Text>
          </Paper>

          <Paper withBorder radius="lg" p="md">
            <Text size="sm" c="dimmed">
              Noto‘g‘ri
            </Text>
            <Text fw={900} size="xl" c="red">
              {summary.wrong_count}
            </Text>
          </Paper>

          <Paper withBorder radius="lg" p="md">
            <Text size="sm" c="dimmed">
              Belgilanmagan
            </Text>
            <Text fw={900} size="xl" c="yellow.8">
              {summary.blank_count}
            </Text>
          </Paper>
        </SimpleGrid>

        <Group mt="xl">
          <Button radius="md" onClick={onRestart}>
            Qayta boshlash
          </Button>

          <Button
            radius="md"
            variant="light"
            component={Link}
            to={`/dashboard/${result?.test?.id}`}
          >
            Test sahifasiga qaytish
          </Button>
        </Group>
      </Paper>

      <Paper withBorder radius="xl" p="lg">
        <Group justify="space-between" mb="md">
          <Title order={4}>Savollar bo‘yicha qisqa natija</Title>

          <Badge variant="light">
            {summary.correct_count}/{summary.total_questions}
          </Badge>
        </Group>

        <ScrollArea h={340} offsetScrollbars>
          <Stack gap={6}>
            {details.map((item) => {
              const statusColor =
                item.status === "correct"
                  ? "green"
                  : item.status === "wrong"
                    ? "red"
                    : "yellow";

              const statusText =
                item.status === "correct"
                  ? "To‘g‘ri"
                  : item.status === "wrong"
                    ? "Noto‘g‘ri"
                    : "Bo‘sh";

              return (
                <Group
                  key={item.number}
                  justify="space-between"
                  p="sm"
                  style={{
                    border: "1px solid var(--mantine-color-gray-2)",
                    borderRadius: 12,
                  }}
                >
                  <Group gap="xs">
                    <Badge color={statusColor}>{item.number}</Badge>

                    <Text size="sm">
                      Siz: <b>{item.selected_answer || "-"}</b> / To‘g‘ri:{" "}
                      <b>{formatAnswerKey(item.correct_answer)}</b>
                    </Text>
                  </Group>

                  <Badge variant="light" color={statusColor}>
                    {statusText}
                  </Badge>
                </Group>
              );
            })}
          </Stack>
        </ScrollArea>
      </Paper>
    </Stack>
  );
}

export default function WordNativeOnlinePage() {
  const params = useParams();
  const navigate = useNavigate();
  const questionTopRef = useRef(null);

  const testId = params.testId || params.id;
  const variantId = params.variantId;

  const [variantsData, setVariantsData] = useState(null);
  const [variantData, setVariantData] = useState(null);
  const [questionDetails, setQuestionDetails] = useState({});
  const [answers, setAnswers] = useState({});
  const [currentIndex, setCurrentIndex] = useState(0);
  const [result, setResult] = useState(null);

  const [loading, setLoading] = useState(true);
  const [preparing, setPreparing] = useState(false);
  const [prepareProgress, setPrepareProgress] = useState(0);
  const [prepareTotal, setPrepareTotal] = useState(0);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const questions = variantData?.questions || [];
  const currentShell = questions[currentIndex];
  const currentQuestionNumber = currentShell?.number;

  const currentQuestion = currentQuestionNumber
    ? questionDetails[String(currentQuestionNumber)]
    : null;

  const answeredCount = useMemo(() => {
    return questions.filter((question) => answers[String(question.number)]).length;
  }, [answers, questions]);

  const progressValue = questions.length
    ? (answeredCount / questions.length) * 100
    : 0;

  function scrollToQuestionTop() {
    window.requestAnimationFrame(() => {
      questionTopRef.current?.scrollIntoView({
        behavior: "smooth",
        block: "start",
      });
    });
  }

  function goToQuestion(index) {
    setCurrentIndex(index);
    scrollToQuestionTop();
  }

  async function preloadVariantQuestions(nextVariantData) {
    const shellQuestions = nextVariantData?.questions || [];

    if (!shellQuestions.length) {
      return;
    }

    setPreparing(true);
    setPrepareProgress(0);
    setPrepareTotal(shellQuestions.length);

    const loadedQuestions = {};

    for (let index = 0; index < shellQuestions.length; index += 1) {
      const questionNumber = shellQuestions[index].number;

      try {
        const data = await getOnlineQuestion(testId, variantId, questionNumber);

        loadedQuestions[String(questionNumber)] = data.question;

        setQuestionDetails((previous) => ({
          ...previous,
          [String(questionNumber)]: data.question,
        }));
      } catch (err) {
        setError(
          getErrorMessage(err, `${questionNumber}-savolni yuklashda xatolik.`)
        );
      } finally {
        setPrepareProgress(index + 1);
      }
    }

    setQuestionDetails((previous) => ({
      ...previous,
      ...loadedQuestions,
    }));

    setPreparing(false);
  }

  useEffect(() => {
    let active = true;

    async function load() {
      setLoading(true);
      setPreparing(false);
      setError("");
      setResult(null);
      setQuestionDetails({});
      setPrepareProgress(0);
      setPrepareTotal(0);

      try {
        if (variantId) {
          const data = await getOnlineVariant(testId, variantId);

          if (!active) {
            return;
          }

          setVariantData(data);
          setVariantsData(null);
          setCurrentIndex(0);

          const savedRaw = localStorage.getItem(getStorageKey(testId, variantId));
          const saved = savedRaw ? JSON.parse(savedRaw) : {};

          setAnswers(normalizeAnswers(saved));
          setLoading(false);

          await preloadVariantQuestions(data);
        } else {
          const data = await getOnlineVariants(testId);

          if (!active) {
            return;
          }

          setVariantsData(data);
          setVariantData(null);
          setAnswers({});
          setQuestionDetails({});
          setLoading(false);
        }
      } catch (err) {
        if (!active) {
          return;
        }

        setError(getErrorMessage(err, "Online testni yuklashda xatolik yuz berdi."));
        setLoading(false);
        setPreparing(false);
      }
    }

    load();

    return () => {
      active = false;
    };
  }, [testId, variantId]);

  useEffect(() => {
    if (!variantId || result) {
      return;
    }

    localStorage.setItem(
      getStorageKey(testId, variantId),
      JSON.stringify(answers)
    );
  }, [answers, result, testId, variantId]);

  function openVariant(nextVariantId) {
    navigate(`/dashboard/${testId}/online/${nextVariantId}`);
  }

  function setAnswer(questionNumber, answer) {
    setAnswers((previous) => ({
      ...previous,
      [String(questionNumber)]: answer,
    }));
  }

  async function submit() {
    if (!variantId) {
      return;
    }

    setSubmitting(true);
    setError("");

    try {
      const data = await submitOnlineVariant(testId, variantId, answers);

      setResult(data);
      localStorage.removeItem(getStorageKey(testId, variantId));

      window.scrollTo({
        top: 0,
        behavior: "smooth",
      });
    } catch (err) {
      setError(getErrorMessage(err, "Natijani hisoblashda xatolik yuz berdi."));
    } finally {
      setSubmitting(false);
    }
  }

  function restart() {
    setAnswers({});
    setResult(null);
    setCurrentIndex(0);
    localStorage.removeItem(getStorageKey(testId, variantId));

    window.scrollTo({
      top: 0,
      behavior: "smooth",
    });
  }

  if (!variantId) {
    return (
      <Container size="xl" py="xl">
        <VariantSelectView
          data={variantsData}
          loading={loading}
          error={error}
          onOpenVariant={openVariant}
        />
      </Container>
    );
  }

  if (loading) {
    return (
      <Center h={420}>
        <Stack align="center" gap="md">
          <Loader size="lg" />
          <Text c="dimmed">Online test yuklanmoqda...</Text>
        </Stack>
      </Center>
    );
  }

  if (preparing) {
    return (
      <PreparingVariantView
        progress={prepareProgress}
        total={prepareTotal}
      />
    );
  }

  if (error && !variantData) {
    return (
      <Container size="md" py="xl">
        <Alert color="red" radius="md" title="Xatolik">
          {error}
        </Alert>
      </Container>
    );
  }

  if (!variantData?.variant?.online_ready) {
    return (
      <Container size="lg" py="xl">
        <Alert color="yellow" radius="md" title="Online format tayyor emas">
          {variantData?.message ||
            "Bu variantni online yechish uchun javob kaliti yoki variant ma’lumotlari to‘liq emas."}
        </Alert>

        <Button
          mt="md"
          component={Link}
          to={`/dashboard/${testId}/online`}
          variant="light"
        >
          Variantlarga qaytish
        </Button>
      </Container>
    );
  }

  if (result) {
    return (
      <Container size="xl" py="xl">
        <DashboardBreadcrumbs testId={testId} current="Online test natijasi" />
        <ResultPanel result={result} onRestart={restart} />
      </Container>
    );
  }

  return (
    <Container size="xl" py="xl">
      <Stack gap="xl">
        <DashboardBreadcrumbs testId={testId} current="Online test" />
        <Paper
          radius="xl"
          p="xl"
          withBorder
          style={{
            background: "#ffffff",
          }}
        >
          <Group justify="space-between" align="flex-start" gap="lg">
            <Box>
              <Group gap="xs" mb="sm">
                <Badge variant="light">Online test</Badge>
                <Badge variant="outline">
                  Variant {variantData.variant.variant_number}
                </Badge>
              </Group>

              <Title order={2}>{variantData.test?.title || "Test"}</Title>

              <Text c="dimmed" mt={6}>
                Variant savollari oldindan tayyorlandi. Endi test ichida kutish
                bo‘lmaydi.
              </Text>
            </Box>

            <Group gap="xs">
              <Button
                component={Link}
                to={`/dashboard/${testId}/online`}
                variant="light"
                radius="md"
              >
                Variantlar
              </Button>

              <Button
                component={Link}
                to={`/dashboard/${testId}`}
                variant="subtle"
                radius="md"
              >
                Test sahifasi
              </Button>
            </Group>
          </Group>

          <Box mt="lg">
            <Group justify="space-between" mb={6}>
              <Text size="sm" fw={700}>
                Progress
              </Text>

              <Text size="sm" c="dimmed">
                {answeredCount}/{questions.length} javob berildi
              </Text>
            </Group>

            <Progress value={progressValue} radius="xl" size="lg" />
          </Box>
        </Paper>

        {error ? (
          <Alert color="red" radius="md" title="Xatolik">
            {error}
          </Alert>
        ) : null}

        <Box
          style={{
            display: "grid",
            gridTemplateColumns: "280px minmax(0, 1fr)",
            gap: 24,
            alignItems: "flex-start",
            width: "100%",
          }}
        >
          <Box
            style={{
              width: 280,
              minWidth: 280,
              maxWidth: 280,
            }}
          >
            <QuestionNavigator
              questions={questions}
              answers={answers}
              currentIndex={currentIndex}
              onSelect={goToQuestion}
            />
          </Box>

          <Box
            style={{
              minWidth: 0,
              width: "100%",
            }}
          >
            <div ref={questionTopRef} />

            <Stack gap="md">
              <Card
                withBorder
                radius="xl"
                p="lg"
                shadow="sm"
                style={{
                  width: "100%",
                  minWidth: 0,
                }}
              >
                <Group justify="space-between" mb="md">
                  <Badge size="lg" radius="md">
                    {currentQuestionNumber}-savol
                  </Badge>

                  {answers[String(currentQuestionNumber)] ? (
                    <Badge color="blue" variant="light">
                      Javob: {answers[String(currentQuestionNumber)]}
                    </Badge>
                  ) : (
                    <Badge color="gray" variant="light">
                      Belgilanmagan
                    </Badge>
                  )}
                </Group>

                {currentQuestion ? (
                  <ContentBlock content={currentQuestion.content} />
                ) : (
                  <Alert color="yellow" radius="md">
                    Savol ma’lumoti topilmadi.
                  </Alert>
                )}
              </Card>

              {currentQuestion ? (
                <Radio.Group value={answers[String(currentQuestionNumber)] || ""}>
                  <SimpleGrid
                    cols={2}
                    spacing="sm"
                    style={{
                      width: "100%",
                    }}
                  >
                    {OPTION_LABELS.map((label) => {
                      const option = currentQuestion.options.find(
                        (item) => item.label === label
                      );

                      if (!option) {
                        return null;
                      }

                      return (
                        <OptionCard
                          key={label}
                          option={option}
                          selected={answers[String(currentQuestionNumber)] === label}
                          onSelect={(nextAnswer) =>
                            setAnswer(currentQuestionNumber, nextAnswer)
                          }
                        />
                      );
                    })}
                  </SimpleGrid>
                </Radio.Group>
              ) : null}

              <Paper withBorder radius="xl" p="sm">
                <Group justify="space-between">
                  <Button
                    variant="light"
                    radius="md"
                    disabled={currentIndex === 0}
                    onClick={() =>
                      goToQuestion(Math.max(currentIndex - 1, 0))
                    }
                  >
                    Oldingi
                  </Button>

                  <Group>
                    <Button
                      color="green"
                      radius="md"
                      loading={submitting}
                      onClick={submit}
                    >
                      Testni yakunlash
                    </Button>

                    <Button
                      radius="md"
                      disabled={currentIndex >= questions.length - 1}
                      onClick={() =>
                        goToQuestion(
                          Math.min(currentIndex + 1, questions.length - 1)
                        )
                      }
                    >
                      Keyingi
                    </Button>
                  </Group>
                </Group>
              </Paper>
            </Stack>
          </Box>
        </Box>
      </Stack>
    </Container>
  );
}
