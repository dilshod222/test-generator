import { ActionIcon, Tooltip } from "@mantine/core";

export default function ActionButton({
  label,
  icon,
  color = "blue",
  variant = "light",
  size = "lg",
  disabled = false,
  onClick,
}) {
  return (
    <Tooltip label={label} withArrow position="top" disabled={disabled}>
      <ActionIcon
        size={size}
        radius="xl"
        color={color}
        variant={variant}
        disabled={disabled}
        onClick={onClick}
      >
        {icon}
      </ActionIcon>
    </Tooltip>
  );
}
