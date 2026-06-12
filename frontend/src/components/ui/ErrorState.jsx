import { Alert } from "@mantine/core";
import { IconAlertCircle } from "@tabler/icons-react";

export default function ErrorState({ message }) {
  if (!message) {
    return null;
  }

  return (
    <Alert color="red" radius="lg" icon={<IconAlertCircle size={18} />}>
      {message}
    </Alert>
  );
}
