import axios from "axios";

function getApiBaseUrl() {
  if (import.meta.env.DEV) return "/api"; // vite.config.js dagi proxy orqali

  const envUrl = import.meta.env.VITE_API_BASE_URL;

  if (envUrl) {
    return envUrl;
  }

  if (typeof window !== "undefined" && window.location.protocol.startsWith("http")) {
    const { hostname, port, protocol, origin } = window.location;
    const isThisComputer = hostname === "localhost" || hostname === "127.0.0.1";

    // Kompyuterning o'zida — eski xatti-harakat (desktop ilova ham shunday ishlaydi).
    if (!isThisComputer) {
      // Telefon Wi-Fi orqali kompyuterga kirganda (http://192.168.x.x:5173):
      // API o'sha kompyuterning 8000-portida. 127.0.0.1 telefonning o'zini bildirardi.
      if (port === "5173") {
        return `${protocol}//${hostname}:8000/api`;
      }

      // Serverda frontend va API bitta domenda: https://sayt.uz/api
      return `${origin}/api`;
    }
  }

  return "http://127.0.0.1:8000/api";
}

export const API_BASE_URL = getApiBaseUrl();

export const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 120000,
  xsrfCookieName: "csrftoken",
  xsrfHeaderName: "X-CSRFToken",
});

function plainMessage(error) {
  const status = error?.response?.status;
  if (error?.code === "ECONNABORTED") return "Javob juda kechikdi. Internetni tekshirib, qayta urinib ko‘ring.";
  // 502–504 va 52x/530: server yoki havola uzilgan (havola yangilangan bo‘lishi mumkin).
  if (!error?.response || (status >= 502 && status !== 507)) {
    return window.Telegram?.WebApp?.initData
      ? "Sayt bilan aloqa uzildi. Ilovani yopib, botdagi “Test Generator” tugmasidan qayta oching."
      : "Sayt bilan aloqa uzildi. Internetni tekshiring yoki havolani botdan qayta oching.";
  }
  if (status >= 500) return "Saytda xatolik yuz berdi. Birozdan keyin qayta urinib ko‘ring.";
  return "So‘rov bajarilmadi. Sahifani yangilab, qayta urinib ko‘ring.";
}

// Kirish muddati tugagan bo'lsa — kirish sahifasiga. Texnik xato matni o'rniga tushunarli xabar.
api.interceptors.response.use(undefined, async (error) => {
  // Server bir necha soniyaga uzilib qolsa, sahifa o‘zi qayta so‘raydi (faqat o‘qish so‘rovlari).
  const { config } = error;
  const lost = !error?.response || (error.response.status >= 502 && error.response.status !== 507);
  if (config?.method === "get" && lost && !axios.isCancel(error) && error.code !== "ECONNABORTED"
    && !error.response?.data?.detail && (config.retries || 0) < 3) {
    config.retries = (config.retries || 0) + 1;
    await new Promise((resolve) => setTimeout(resolve, 1500 * config.retries));
    return api(config);
  }
  if (error?.response?.status === 401) window.location.assign("/accounts/login/");
  if (!axios.isCancel(error)) error.message = plainMessage(error);
  return Promise.reject(error);
});

const accounts = { baseURL: API_BASE_URL.replace(/\/api\/?$/, "/accounts") };

export const getAccount = () => api.get("/me/", accounts).then(({ data }) => data);

export const logout = () => api.post("/logout/", null, accounts);

export function apiUrl(path) {
  if (!path) {
    return API_BASE_URL;
  }

  if (path.startsWith("http://") || path.startsWith("https://")) {
    return path;
  }

  const normalizedPath = path.startsWith("/") ? path : `/${path}`;

  return `${API_BASE_URL}${normalizedPath}`;
}

export const updateProfile = (form) =>
  api.post("/profile/", new URLSearchParams(form), accounts).then(({ data }) => data);

export const deleteUser = (user) =>
  api.post(`/users/${user.id}/delete/`, new URLSearchParams({ tests: user.tests }), accounts);

export const getUsers = () => api.get("/users/", accounts).then(({ data }) => data.users);

// Localhostda: internetdagi serverning foydalanuvchilari.
export const deleteServerUser = (user) =>
  api.post(`/server-users/${user.id}/delete/`, new URLSearchParams({ tests: user.tests }), accounts);

// Localhostda: botda tuzilgan testlarni olib keladi. Ko‘p bo‘lsa, bo‘lib-bo‘lib.
export async function syncServerTests() {
  const total = { connected: true, added: 0, updated: 0, failed: 0 };
  for (let step = 0; step < 100; step += 1) {
    const { data } = await api.post("/server-sync/", null, { ...accounts, timeout: 0 });
    if (!data.connected) return data;
    ["added", "updated", "failed"].forEach((key) => { total[key] += data[key]; });
    if (!data.remaining || !(data.added + data.updated)) break;
  }
  return total;
}

export const getServerUsers = () => api.get("/server-users/", accounts).then(({ data }) => data);
