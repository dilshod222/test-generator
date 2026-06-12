import { createContext, useCallback, useContext, useMemo, useState } from "react";
import { ActionIcon, Group, Paper, Stack, Text } from "@mantine/core";
import {
  IconAlertCircle,
  IconCheck,
  IconInfoCircle,
  IconX,
} from "@tabler/icons-react";

const ToastContext = createContext(null);

function getToastIcon(type) {
  if (type === "success") {
    return <IconCheck size={20} />;
  }

  if (type === "error") {
    return <IconAlertCircle size={20} />;
  }

  return <IconInfoCircle size={20} />;
}

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);

  const removeToast = useCallback((toastId) => {
    setToasts((current) => current.filter((toast) => toast.id !== toastId));
  }, []);

  const showToast = useCallback(
    ({
      type = "info",
      title = "",
      message = "",
      duration = 6000,
    }) => {
      const toastId = `${Date.now()}-${Math.random()}`;

      setToasts((current) => [
        ...current,
        {
          id: toastId,
          type,
          title,
          message,
        },
      ]);

      window.setTimeout(() => {
        removeToast(toastId);
      }, duration);
    },
    [removeToast]
  );

  const value = useMemo(
    () => ({
      showToast,
      removeToast,
    }),
    [showToast, removeToast]
  );

  return (
    <ToastContext.Provider value={value}>
      {children}

      <Stack className="toast-container" gap="sm">
        {toasts.map((toast) => (
          <Paper
            key={toast.id}
            className={`toast-card toast-${toast.type}`}
            radius="lg"
            p="md"
            shadow="xl"
          >
            <Group align="flex-start" wrap="nowrap">
              <div className="toast-icon">{getToastIcon(toast.type)}</div>

              <Stack gap={2} style={{ flex: 1 }}>
                {toast.title ? (
                  <Text fw={700} size="sm">
                    {toast.title}
                  </Text>
                ) : null}

                {toast.message ? (
                  <Text size="sm" c="dimmed">
                    {toast.message}
                  </Text>
                ) : null}
              </Stack>

              <ActionIcon
                variant="subtle"
                color="gray"
                radius="xl"
                onClick={() => removeToast(toast.id)}
              >
                <IconX size={16} />
              </ActionIcon>
            </Group>
          </Paper>
        ))}
      </Stack>
    </ToastContext.Provider>
  );
}

export function useToast() {
  const context = useContext(ToastContext);

  if (!context) {
    throw new Error("useToast must be used inside ToastProvider");
  }

  return context;
}
