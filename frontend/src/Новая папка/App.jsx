import { Navigate, Route, Routes } from "react-router-dom";

import AppShellLayouts from "./components/AppShellLayouts";
import WordNativeHomePage from "./pages/WordNativeHomePage";
import WordNativeCreatePage from "./pages/WordNativeCreatePage";
import WordNativeDetailPage from "./pages/WordNativeDetailPage";
import WordNativeCheckPage from "./pages/WordNativeCheckPage";
import WordNativeOnlinePage from "./pages/WordNativeOnlinePage";

export default function App() {
  return (
    <AppShellLayouts>
      <Routes>
        <Route path="/" element={<Navigate to="/dashboard" replace />} />

        <Route path="/dashboard" element={<WordNativeHomePage />} />
        <Route path="/dashboard/new" element={<WordNativeCreatePage />} />
        <Route path="/dashboard/:testId" element={<WordNativeDetailPage />} />
        <Route path="/dashboard/:testId/check" element={<WordNativeCheckPage />} />
        <Route path="/dashboard/:testId/online" element={<WordNativeOnlinePage />} />
        <Route path="/dashboard/:testId/online/:variantId" element={<WordNativeOnlinePage />} />

        <Route path="/word-native" element={<Navigate to="/dashboard" replace />} />
        <Route path="/word-native/new" element={<Navigate to="/dashboard/new" replace />} />
        <Route path="/word-native/:testId" element={<WordNativeDetailPage />} />
        <Route path="/word-native/:testId/check" element={<WordNativeCheckPage />} />
        <Route path="/word-native/:testId/online" element={<WordNativeOnlinePage />} />
        <Route path="/word-native/:testId/online/:variantId" element={<WordNativeOnlinePage />} />
      </Routes>
    </AppShellLayouts>
  );
}