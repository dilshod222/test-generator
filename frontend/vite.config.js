import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    // Telefon bir xil Wi-Fi'dan http://<kompyuter-IP>:5173 orqali kira oladi
    host: true,
    port: 5173,
  },
});
