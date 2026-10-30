import assert from "node:assert/strict";
import test from "node:test";
import { validateColdStorageResponse } from "./coldStorageResponse.js";

test("accepts and preserves a valid cold-storage list", () => {
  const records = [{ id: "one", name: "Facility", city: "Pune", state: "Maharashtra" }];
  const result = validateColdStorageResponse(records);
  assert.equal(result.valid, true);
  assert.deepEqual(result.records, records);
});

test("accepts an empty list as a successful empty result", () => {
  assert.deepEqual(validateColdStorageResponse([]), { valid: true, records: [] });
});

test("rejects null, wrapped and malformed responses without throwing", () => {
  for (const value of [null, { data: [] }, [null], [{ name: "Missing location" }]]) {
    assert.deepEqual(validateColdStorageResponse(value), { valid: false, records: [] });
  }
});
