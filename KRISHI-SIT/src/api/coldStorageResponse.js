export function validateColdStorageResponse(data) {
  if (!Array.isArray(data)) return { valid: false, records: [] };
  const valid = data.every((item) => item && typeof item === "object" &&
    typeof item.name === "string" && typeof item.city === "string" && typeof item.state === "string");
  return { valid, records: valid ? data : [] };
}
