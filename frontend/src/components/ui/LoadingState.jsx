import { Loader, Stack, Text } from "@mantine/core";

export default function LoadingState({ text = "Yuklanmoqda..." }) {
  return (
    <Stack align="center" py={70}>
      <Loader size="lg" />
      <Text c="dimmed">{text}</Text>
    </Stack>
  );
}
