import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    // Telefon bir xil Wi-Fi'dan http://<kompyuter-IP>:5173 orqali kira oladi
    host: true,
    port: 5173,
    // Sahifa va API bitta manzilda: admin panel lokalda ham ishlaydi.
    proxy: { "^/(api|accounts|media|telegram|static)/": "http://127.0.0.1:8000" },
  },
});
