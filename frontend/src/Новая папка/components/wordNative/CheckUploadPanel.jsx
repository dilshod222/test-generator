import {
  Button,
  Card,
  FileInput,
  Group,
  NumberInput,
  Stack,
  Text,
  Title,
} from "@mantine/core";
import { IconScan, IconUpload } from "@tabler/icons-react";

export default function CheckUploadPanel({
  scanFile,
  fillThreshold,
  submitting,
  onFileChange,
  onThresholdChange,
  onSubmit,
}) {
  return (
    <Card className="glass-card fade-in-up" radius="xl" p="xl">
      <form onSubmit={onSubmit}>
        <Stack gap="md">
          <div>
            <Title order={3}>Javob varaqasini yuklash</Title>

            <Text c="dimmed" size="sm" mt={4}>
              PNG, JPG, JPEG yoki ZIP fayl yuklang. Tizim natijani avtomatik chiqaradi.
            </Text>
          </div>

          <FileInput
            label="Scan fayl"
            description="Bitta rasm yoki bir nechta rasm joylangan ZIP fayl yuklash mumkin"
            placeholder="Fayl tanlang"
            accept=".png,.jpg,.jpeg,.zip"
            value={scanFile}
            onChange={onFileChange}
            leftSection={<IconUpload size={18} />}
            required
          />

          <NumberInput
            label="Bo‘yalganlik chegarasi"
            description="Standart qiymat: 0.28. Zarurat bo‘lmasa o‘zgartirmang."
            min={0.1}
            max={0.9}
            step={0.01}
            value={fillThreshold}
            onChange={(value) => onThresholdChange(value || 0.28)}
          />

          <Group justify="flex-end">
            <Button
              type="submit"
              radius="xl"
              loading={submitting}
              leftSection={<IconScan size={18} />}
            >
              Tekshirishni boshlash
            </Button>
          </Group>
        </Stack>
      </form>
    </Card>
  );
}