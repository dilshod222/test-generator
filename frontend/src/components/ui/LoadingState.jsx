import { Stack, Text } from "@mantine/core";

import { BubbleRow } from "./Bubbles";

export default function LoadingState({ text = "Yuklanmoqda..." }) {
  return (
    <Stack align="center" py={70} gap="md" role="status" aria-live="polite">
      <BubbleRow className="bubble-loader" size={34} />
      <Text c="dimmed">{text}</Text>
    </Stack>
  );
}
