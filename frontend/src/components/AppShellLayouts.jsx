import {
  Box,
  Button,
  Container,
  Group,
  Paper,
  Stack,
  Text,
  ThemeIcon,
  Title,
} from "@mantine/core";
import { IconChecks, IconDashboard, IconFileTypeDocx } from "@tabler/icons-react";
import { useNavigate } from "react-router-dom";

export default function AppShellLayouts({ children }) {
  const navigate = useNavigate();

  return (
    <Box className="app-background">
      <Container size="xl" py="xl">
        <Stack gap="xl">
          <Paper className="hero-card fade-in-up" radius="xl" p="xl">
            <Group justify="space-between" align="center">
              <Group
                gap="md"
                className="brand-link"
                onClick={() => navigate("/dashboard")}
              >
                <ThemeIcon
                  size={58}
                  radius="xl"
                  variant="gradient"
                  gradient={{ from: "blue", to: "cyan" }}
                >
                  <IconChecks size={32} />
                </ThemeIcon>

                <Box>
                  <Title order={1}>Test Generator</Title>
                  <Text c="dimmed">
                    Word testlar, random variantlar va avtomatik tekshiruv
                  </Text>
                </Box>
              </Group>

              <Group>
                <Button
                  variant="light"
                  leftSection={<IconDashboard size={18} />}
                  onClick={() => navigate("/dashboard")}
                >
                  Dashboard
                </Button>

                <ThemeIcon size={44} radius="xl" variant="light">
                  <IconFileTypeDocx size={24} />
                </ThemeIcon>
              </Group>
            </Group>
          </Paper>

          {children}
        </Stack>
      </Container>
    </Box>
  );
}
