import { apiUrl } from "./client";

export function getAnswerSheetDownloadUrl({
  variantNumber,
  idNumber,
  studentFullName,
  questionCount,
  format = "docx",
}) {
  const params = new URLSearchParams();

  if (variantNumber !== "" && variantNumber !== null && variantNumber !== undefined) {
    params.set("variant_number", String(variantNumber));
  }

  if (idNumber !== "" && idNumber !== null && idNumber !== undefined) {
    params.set("id_number", String(idNumber));
  }

  if (studentFullName) {
    params.set("student_full_name", String(studentFullName).trim());
  }

  params.set("question_count", String(questionCount || 30));
  params.set("format", format);

  return apiUrl(`/answer-sheet/create/?${params.toString()}`);
}
