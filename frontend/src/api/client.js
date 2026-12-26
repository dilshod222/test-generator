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

// Kirish muddati tugagan bo'lsa — kirish sahifasiga.
api.interceptors.response.use(undefined, (error) => {
  if (error?.response?.status === 401) window.location.assign("/accounts/login/");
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
