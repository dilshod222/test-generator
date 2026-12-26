import { useEffect, useMemo, useRef, useState } from "react";
import {
  ActionIcon,
  Badge,
  Box,
  Button,
  Card,
  Collapse,
  Group,
  NumberInput,
  Progress,
  SimpleGrid,
  Stack,
  Text,
  ThemeIcon,
  Title,
  UnstyledButton,
} from "@mantine/core";
import {
  IconAdjustmentsHorizontal,
  IconBulb,
  IconCamera,
  IconFileZip,
  IconPhoto,
  IconScan,
  IconTrash,
  IconX,
} from "@tabler/icons-react";

let nextId = 1;

function makeItem(file) {
  const isZip = /\.(zip|rar)$/i.test(file.name);
  return {
    id: nextId++,
    file,
    isZip,
    previewUrl: isZip ? null : URL.createObjectURL(file),
  };
}

function formatSize(bytes) {
  if (bytes >= 1024 * 1024) {
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  }
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

const TIPS = [
  "Varaqni stol ustiga tekis qo‘ying, 4 burchagi kadrga to‘liq sig‘sin.",
  "Yorug‘ joyda suratga oling, telefon soyasi varaqqa tushmasin.",
  "Qiyshiq yoki teskari bo‘lsa ham bo‘ladi — tizim o‘zi to‘g‘rilaydi.",
];

export default function CheckUploadPanel({
  scanFiles,
  fillThreshold,
  submitting,
  progress,
  onFilesChange,
  onThresholdChange,
  onSubmit,
}) {
  const cameraInputRef = useRef(null);
  const galleryInputRef = useRef(null);
  const [items, setItems] = useState(() => (scanFiles || []).map(makeItem));
  const [showSettings, setShowSettings] = useState(false);

  // Tekshiruvdan keyin sahifa ro'yxatni tozalasa, ichki ro'yxatni ham tozalaymiz.
  useEffect(() => {
    if ((scanFiles || []).length === 0 && items.length > 0) {
      items.forEach((item) => item.previewUrl && URL.revokeObjectURL(item.previewUrl));
      setItems([]);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scanFiles]);

  function update(nextItems) {
    setItems(nextItems);
    onFilesChange(nextItems.map((item) => item.file));
  }

  function handlePicked(event) {
    const picked = Array.from(event.target.files || []);
    event.target.value = "";
    if (!picked.length) {
      return;
    }
    update([...items, ...picked.map(makeItem)]);
  }

  function removeItem(id) {
    const target = items.find((item) => item.id === id);
    if (target?.previewUrl) {
      URL.revokeObjectURL(target.previewUrl);
    }
    update(items.filter((item) => item.id !== id));
  }

  function clearAll() {
    items.forEach((item) => item.previewUrl && URL.revokeObjectURL(item.previewUrl));
    update([]);
  }

  const totalSize = useMemo(() => items.reduce((sum, item) => sum + item.file.size, 0), [items]);
  const imageCount = items.filter((item) => !item.isZip).length;
  const zipCount = items.length - imageCount;

  let progressLabel = "";
  let progressValue = 0;
  if (submitting && progress) {
    if (progress.stage === "compress") {
      progressLabel = `Rasmlar tayyorlanmoqda: ${progress.done}/${progress.total}`;
      progressValue = progress.total ? (progress.done / progress.total) * 100 : 0;
    } else if (progress.stage === "upload") {
      progressLabel = `Yuborilmoqda: ${progress.percent}%`;
      progressValue = progress.percent;
    } else {
      progressLabel = "Tekshirilmoqda…";
      progressValue = 100;
    }
  }

  return (
    <Card className="glass-card fade-in-up check-upload" radius="xl" p={{ base: "md", sm: "xl" }}>
      <form onSubmit={onSubmit}>
        <Stack gap="md">
          <div>
            <Title order={3}>Javob varaqalarini yuklash</Title>
            <Text c="dimmed" size="sm" mt={4}>
              Telefon kamerasi bilan suratga oling yoki scan/ZIP/RAR fayl tanlang. Bir nechta varaqni
              birdaniga tekshirish mumkin.
            </Text>
          </div>

          <SimpleGrid cols={2} spacing="sm">
            <UnstyledButton
              className="check-upload__source check-upload__source--camera"
              onClick={() => cameraInputRef.current?.click()}
              disabled={submitting}
            >
              <IconCamera size={34} stroke={1.6} />
              <span className="check-upload__source-title">Suratga olish</span>
              <span className="check-upload__source-hint">Telefon kamerasi</span>
            </UnstyledButton>

            <UnstyledButton
              className="check-upload__source"
              onClick={() => galleryInputRef.current?.click()}
              disabled={submitting}
            >
              <IconPhoto size={34} stroke={1.6} />
              <span className="check-upload__source-title">Galereya / fayl</span>
              <span className="check-upload__source-hint">Rasm, ZIP yoki RAR</span>
            </UnstyledButton>
          </SimpleGrid>

          {/* capture="environment" — telefonda to'g'ridan-to'g'ri orqa kamerani ochadi */}
          <input
            ref={cameraInputRef}
            type="file"
            accept="image/*"
            capture="environment"
            onChange={handlePicked}
            hidden
          />
          <input
            ref={galleryInputRef}
            type="file"
            accept="image/*,.png,.jpg,.jpeg,.webp,.zip,.rar"
            multiple
            onChange={handlePicked}
            hidden
          />

          {items.length === 0 ? (
            <Box className="check-upload__tips">
              <Group gap={8} mb={6}>
                <ThemeIcon size={26} radius="xl" variant="light" color="yellow">
                  <IconBulb size={16} />
                </ThemeIcon>
                <Text fw={600} size="sm">
                  Yaxshi surat uchun
                </Text>
              </Group>
              <Stack gap={4}>
                {TIPS.map((tip) => (
                  <Text key={tip} size="sm" c="dimmed">
                    • {tip}
                  </Text>
                ))}
              </Stack>
            </Box>
          ) : (
            <Stack gap="xs">
              <Group justify="space-between" wrap="nowrap">
                <Group gap={6}>
                  <Badge size="lg" radius="xl" variant="light">
                    {imageCount} ta rasm
                  </Badge>
                  {zipCount > 0 ? (
                    <Badge size="lg" radius="xl" variant="light" color="grape">
                      {zipCount} ta arxiv
                    </Badge>
                  ) : null}
                  <Text size="xs" c="dimmed">
                    {formatSize(totalSize)}
                  </Text>
                </Group>
                <Button
                  variant="subtle"
                  color="red"
                  size="xs"
                  leftSection={<IconTrash size={14} />}
                  onClick={clearAll}
                  disabled={submitting}
                >
                  Tozalash
                </Button>
              </Group>

              <SimpleGrid cols={{ base: 3, xs: 4, sm: 6 }} spacing="xs">
                {items.map((item, index) => (
                  <Box key={item.id} className="check-upload__thumb">
                    {item.isZip ? (
                      <Stack align="center" justify="center" gap={2} h="100%">
                        <IconFileZip size={30} />
                        <Text size="10px" lineClamp={2} ta="center" px={4}>
                          {item.file.name}
                        </Text>
                      </Stack>
                    ) : (
                      <img src={item.previewUrl} alt={item.file.name} loading="lazy" />
                    )}
                    <span className="check-upload__thumb-index">{index + 1}</span>
                    <ActionIcon
                      className="check-upload__thumb-remove"
                      size="sm"
                      radius="xl"
                      color="dark"
                      variant="filled"
                      onClick={() => removeItem(item.id)}
                      disabled={submitting}
                      aria-label="Olib tashlash"
                    >
                      <IconX size={12} />
                    </ActionIcon>
                  </Box>
                ))}

                <UnstyledButton
                  className="check-upload__thumb check-upload__thumb--add"
                  onClick={() => cameraInputRef.current?.click()}
                  disabled={submitting}
                  aria-label="Yana suratga olish"
                >
                  <IconCamera size={24} />
                  <Text size="xs" fw={600}>
                    Keyingi varaq
                  </Text>
                </UnstyledButton>
              </SimpleGrid>
            </Stack>
          )}

          <Box>
            <Button
              variant="subtle"
              size="compact-sm"
              color="gray"
              leftSection={<IconAdjustmentsHorizontal size={16} />}
              onClick={() => setShowSettings((value) => !value)}
            >
              Qo‘shimcha sozlamalar
            </Button>
            <Collapse in={showSettings}>
              <NumberInput
                mt="xs"
                label="Bo‘yalganlik chegarasi"
                description="Standart qiymat: 0.28. Zarurat bo‘lmasa o‘zgartirmang."
                min={0.1}
                max={0.9}
                step={0.01}
                value={fillThreshold}
                onChange={(value) => onThresholdChange(value || 0.28)}
              />
            </Collapse>
          </Box>

          {submitting && progress ? (
            <Stack gap={4}>
              <Text size="sm" fw={500}>
                {progressLabel}
              </Text>
              <Progress value={progressValue} animated={progress.stage === "check"} radius="xl" size="lg" />
            </Stack>
          ) : null}

          <Button
            type="submit"
            radius="xl"
            size="md"
            loading={submitting}
            disabled={items.length === 0}
            leftSection={<IconScan size={20} />}
            className="check-upload__submit"
            fullWidth
          >
            {items.length > 1 ? `${items.length} ta varaqni tekshirish` : "Tekshirishni boshlash"}
          </Button>
        </Stack>
      </form>
    </Card>
  );
}
