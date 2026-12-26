import { api } from "./client";

export async function getNativeTests() {
  const response = await api.get("/word-native/tests/");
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

export async function updateNativeTest(testId, payload) {
  const response = await api.patch(`/word-native/tests/${testId}/`, payload);
  return response.data;
}

export async function deleteNativeTest(testId) {
  const response = await api.delete(`/word-native/tests/${testId}/`);
  return response.data;
}

export async function checkNativeTest(testId, formData) {
  const response = await api.post(`/word-native/tests/${testId}/check/`, formData, {
    headers: {
      "Content-Type": "multipart/form-data",
    },
  });

  return response.data;
}

export async function getScanSession(sessionId) {
  const response = await api.get(`/word-native/check-sessions/${sessionId}/`);
  return response.data;
}
