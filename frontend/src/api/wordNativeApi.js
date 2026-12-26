import { api } from "./client";

export async function getNativeTests() {
  const response = await api.get("/word-native/tests/");
  return response.data;
}

export async function getMonitorings() {
  const response = await api.get("/word-native/monitorings/");
  return response.data;
}

export async function createMonitoring(title) {
  const response = await api.post("/word-native/monitorings/", { title });
  return response.data;
}

export async function getMonitoring(monitoringId) {
  const response = await api.get(`/word-native/monitorings/${monitoringId}/`);
  return response.data;
}

export async function updateMonitoring(monitoringId, title) {
  const response = await api.patch(`/word-native/monitorings/${monitoringId}/`, { title });
  return response.data;
}

export async function deleteMonitoring(monitoringId) {
  const response = await api.delete(`/word-native/monitorings/${monitoringId}/`);
  return response.data;
}

export async function getNativeTest(testId) {
  const response = await api.get(`/word-native/tests/${testId}/`);
  return response.data;
}

export async function createNativeTest(formData) {
  const response = await api.post("/word-native/import/", formData, {
    headers: {
      "Content-Type": "multipart/form-data",
    },
  });

  return response.data;
}

export async function createNativeTestFromTestBank(formData) {
  const response = await api.post("/word-native/import/test-bank/", formData, {
    headers: {
      "Content-Type": "multipart/form-data",
    },
  });

  return response.data;
}

export async function createNativeTestFromQuestionBases(formData) {
  const response = await api.post("/word-native/import/question-bases/", formData, {
    headers: {
      "Content-Type": "multipart/form-data",
    },
  });

  return response.data;
}

export async function createNativeTestFromStudents(formData) {
  const response = await api.post("/word-native/import/students/", formData, {
    headers: {
      "Content-Type": "multipart/form-data",
    },
  });

  return response.data;
}

export async function updateNativeTest(testId, payload) {
  const response = await api.patch(`/word-native/tests/${testId}/`, payload);
  return response.data;
}

async function deleteNativeTest(testId) {
  const response = await api.delete(`/word-native/tests/${testId}/`);
  return response.data;
}

export async function checkNativeTest(testId, formData, onUploadPercent) {
  const response = await api.post(`/word-native/tests/${testId}/check/`, formData, {
    headers: {
      "Content-Type": "multipart/form-data",
    },
    // Ko'p varaq bo'lsa server ishlashi uzoqroq davom etishi mumkin.
    timeout: 600000,
    onUploadProgress: (event) => {
      if (onUploadPercent && event.total) {
        onUploadPercent(Math.round((event.loaded / event.total) * 100));
      }
    },
  });

  return response.data;
}

export async function getScanSession(sessionId) {
  const response = await api.get(`/word-native/check-sessions/${sessionId}/`);
  return response.data;
}

export async function restoreNativeTestFromCombinedWord(file) {
  const formData = new FormData();
  formData.append("word_file", file);
  const response = await api.post("/word-native/restore-combined-word/", formData, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return response.data;
}

export async function correctNativeScanAnswer(resultId, questionNumber, answer) {
  const response = await api.patch(
    `/word-native/scan-results/${resultId}/answers/${questionNumber}/`,
    { answer },
  );
  return response.data;
}

export { deleteNativeTest };


export async function updateScanStudentName(resultId, fullName) {
  const response = await api.patch(`/word-native/scan-results/${resultId}/name/`, {
    student_full_name: fullName,
  });
  return response.data;
}
