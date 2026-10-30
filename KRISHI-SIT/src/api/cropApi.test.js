import assert from "node:assert/strict";
import test from "node:test";
import { fetchContextualCandidates, fetchCropRecommendations } from "./cropApi.js";

function response(body, status = 200) {
    return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

test("contextual candidate request carries category and farm context without model defaults", async () => {
    const previousFetch = globalThis.fetch;
    let request;
    globalThis.fetch = async (url, options) => {
        request = { url: String(url), options };
        return response({ schema_version: "1.0", items: [], candidate_pool: {} });
    };
    try {
        await fetchContextualCandidates({ category: "vegetables", search: "tomato", page: 2, pageSize: 20, state: "Haryana", soilType: "Black Soil", waterAvailability: "rain_fed", soilPh: 6.4, phSource: "soil_lab" });
        assert.match(request.url, /\/crops\/contextual-candidates$/);
        assert.equal(request.options.method, "POST");
        const payload = JSON.parse(request.options.body);
        assert.equal(payload.filters.category, "vegetables");
        assert.equal(payload.filters.q, "tomato");
        assert.equal(payload.filters.page, 2);
        assert.equal(payload.filters.page_size, 20);
        assert.equal(payload.farm_context.state, "Haryana");
        assert.equal(payload.farm_context.soil_visual_class, "Black Soil");
        assert.equal(payload.farm_context.water_availability, "rain_fed");
        assert.equal(payload.measurements.soil_ph, 6.4);
        assert.equal(payload.measurements.N, undefined);
        assert.equal(payload.farm_context.planting_date, undefined);
    } finally {
        globalThis.fetch = previousFetch;
    }
});

test("experimental request serializes only the seven model features and does not provide local fallback", async () => {
    const previousFetch = globalThis.fetch;
    let request;
    globalThis.fetch = async (url, options) => {
        request = { url: String(url), options };
        return response({ success: true, recommendations: [] });
    };
    try {
        await fetchCropRecommendations({ n: 11, p: 22, k: 33, temp: 24, humidity: 64, ph: 6.2, rainfall: 120, soilType: "Peat Soil", landSizeAcres: 2 });
        const payload = JSON.parse(request.options.body);
        assert.deepEqual([payload.N, payload.P, payload.K, payload.temperature, payload.humidity, payload.ph, payload.rainfall], [11, 22, 33, 24, 64, 6.2, 120]);
        assert.equal(payload.soilType, "Peat Soil");

        globalThis.fetch = async () => response({ message: "Unavailable" }, 503);
        await assert.rejects(fetchCropRecommendations({ n: 11, p: 22, k: 33, temp: 24, humidity: 64, ph: 6.2, rainfall: 120 }), /Unavailable/);
    } finally {
        globalThis.fetch = previousFetch;
    }
});
