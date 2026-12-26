export const FULL_CREDIT = "ALL";
export const FULL_CREDIT_LABEL = "To‘g‘ri javob yo‘q";

export function formatAnswerKey(value) {
  return value === FULL_CREDIT ? `${FULL_CREDIT_LABEL} (1 ball)` : (value || "-");
}

export function isAnswerKeyReady(value) {
  return value === FULL_CREDIT || /^[ABCD]$/.test(value || "");
}
