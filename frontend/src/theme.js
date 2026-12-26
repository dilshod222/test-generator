import { createTheme } from "@mantine/core";

// Asosiy rang: "siyoh binafsha" (OMR varaqdagi qalam/ruchka belgisi kabi)
const ink = [
  "#FFF3EA",
  "#FFE0CB",
  "#FFC49B",
  "#FFA66B",
  "#FF8A3F",
  "#F47321",
  "#E85A12",
  "#C74A0D",
  "#A23B0A",
  "#7A2C07",
];

// Matn va chiziqlar uchun sovuq grafit kulrang
const gray = [
  "#F5F6FA",
  "#ECEEF5",
  "#DEE1EC",
  "#C6CBDA",
  "#A2A8BC",
  "#7E859B",
  "#5F667C",
  "#4A5066",
  "#343950",
  "#232739",
];

// Marker (highlighter) sariq
const yellow = [
  "#FFF9E1",
  "#FFF0B8",
  "#FFE58A",
  "#FFDB61",
  "#FFD04A",
  "#FFC93C",
  "#EBB321",
  "#C28F10",
  "#946B08",
  "#664905",
];

const cyan = [
  "#E5FBF6",
  "#C3F3E8",
  "#90E8D6",
  "#5BDBC3",
  "#33CFB3",
  "#18BCA0",
  "#0E9F88",
  "#0B816F",
  "#096557",
  "#064A40",
];

export const theme = createTheme({
  primaryColor: "ink",
  primaryShade: 6,
  colors: { ink, blue: ink, indigo: ink, gray, yellow, cyan },
  black: "#0E1B3D",

  fontFamily:
    '"Manrope", system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
  headings: {
    fontFamily:
      '"Bricolage Grotesque", "Manrope", system-ui, -apple-system, "Segoe UI", sans-serif',
    fontWeight: "700",
    sizes: {
      h1: { fontSize: "2.4rem", lineHeight: "1.05" },
      h2: { fontSize: "1.9rem", lineHeight: "1.1" },
      h3: { fontSize: "1.4rem", lineHeight: "1.2" },
      h4: { fontSize: "1.15rem", lineHeight: "1.25" },
      h5: { fontSize: "1rem", lineHeight: "1.3" },
      h6: { fontSize: "0.9rem", lineHeight: "1.3" },
    },
  },

  // Sahifalardagi radius="xl" endi to'liq doira emas, yumshoq burchak bo'ladi
  radius: { xs: "6px", sm: "10px", md: "14px", lg: "20px", xl: "28px" },
  defaultRadius: "md",
});
