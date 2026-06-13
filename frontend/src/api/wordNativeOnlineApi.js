import { api } from "./client";

export async function getOnlineVariants(testId) {
  const response = await api.get(`/word-native/tests/${testId}/online/`);
  return response.data;
}

export async function getOnlineVariant(testId, variantId) {
  const response = await api.get(
    `/word-native/tests/${testId}/online/${variantId}/`
  );

  return response.data;
}

export async function getOnlineQuestion(testId, variantId, questionNumber) {
  const response = await api.get(
    `/word-native/tests/${testId}/online/${variantId}/questions/${questionNumber}/`
  );

  return response.data;
}

export async function submitOnlineVariant(testId, variantId, answers) {
  const response = await api.post(
    `/word-native/tests/${testId}/online/${variantId}/submit/`,
    { answers }
  );

  return response.data;
}