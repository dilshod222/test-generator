import { Navigate, Route, Routes } from "react-router-dom";

import AppShellLayouts from "./components/AppShellLayouts";
import WordNativeHomePage from "./pages/WordNativeHomePage";
import WordNativeCreatePage from "./pages/WordNativeCreatePage";
import WordNativeDetailPage from "./pages/WordNativeDetailPage";
import WordNativeMonitoringPage from "./pages/WordNativeMonitoringPage";
import WordNativeAnswersPage from "./pages/WordNativeAnswersPage";
import WordNativeCheckPage from "./pages/WordNativeCheckPage";
import WordNativeOnlinePage from "./pages/WordNativeOnlinePage";
import AnswerSheetCreatePage from "./pages/AnswerSheetCreatePage";
import ProfilePage from "./pages/ProfilePage";
import UsersPage from "./pages/UsersPage";

export default function App() {
  return (
    <AppShellLayouts>
      <Routes>
        <Route path="/" element={<Navigate to="/dashboard" replace />} />

        <Route path="/dashboard" element={<WordNativeHomePage />} />
        <Route path="/dashboard/monitorings/:monitoringId" element={<WordNativeMonitoringPage />} />
        <Route path="/dashboard/new" element={<WordNativeCreatePage />} />
        <Route path="/dashboard/:testId" element={<WordNativeDetailPage />} />
        <Route path="/dashboard/:testId/answers" element={<WordNativeAnswersPage />} />
        <Route path="/word-native/:testId/answers" element={<WordNativeAnswersPage />} />
        <Route path="/dashboard/:testId/check" element={<WordNativeCheckPage />} />
        <Route path="/dashboard/:testId/online" element={<WordNativeOnlinePage />} />
        <Route path="/dashboard/:testId/online/:variantId" element={<WordNativeOnlinePage />} />

        <Route path="/title-page/create" element={<AnswerSheetCreatePage />} />
        <Route path="/answer-sheet/create" element={<AnswerSheetCreatePage />} />

        <Route path="/profile" element={<ProfilePage />} />
        <Route path="/users" element={<UsersPage />} />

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
