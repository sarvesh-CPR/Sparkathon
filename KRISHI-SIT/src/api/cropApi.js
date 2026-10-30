const API = import.meta.env?.VITE_CROP_AI_API_URL || "http://localhost:5000";

export async function fetchCropRecommendations(payload) {
    let response;
    try {
        response = await fetch(`${API}/predict`, {
            method: "POST", headers: { "Content-Type": "application/json" }, signal: AbortSignal.timeout(15000),
            body: JSON.stringify({
                N: Number(payload.n), P: Number(payload.p), K: Number(payload.k),
                temperature: Number(payload.temp), humidity: Number(payload.humidity),
                ph: Number(payload.ph), rainfall: Number(payload.rainfall),
                soilType: payload.soilType || "", landSizeAcres: payload.landSizeAcres || "",
                phSource: payload.phSource || "not_recorded",
            }),
        });
    } catch (error) {
        throw new Error(error.name === "TimeoutError" ? "Crop recommendation request timed out. Try again." : "Could not reach the crop recommendation service. Check that it is running.");
    }
    const body = await response.json().catch(() => ({}));
    if (!response.ok) {
        const error = new Error(body.message || "Crop recommendations are unavailable.");
        error.fields = body.fields || {};
        throw error;
    }
    return body;
}

async function readJson(response, fallbackMessage) {
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(body.message || fallbackMessage);
    return body;
}

export async function fetchContextualCandidates(payload = {}) {
    let response;
    try {
        response = await fetch(`${API}/crops/contextual-candidates`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            signal: AbortSignal.timeout(20000),
            body: JSON.stringify({
                filters: {
                    category: payload.category || "all",
                    q: payload.search || "",
                    completeness: payload.completeness || "",
                    requirement: payload.requirement || "",
                    gaez_country: payload.gaezCountry || "",
                    page: payload.page || 1,
                    page_size: payload.pageSize || 20,
                },
                farm_context: {
                    country: payload.country || "", state: payload.state || "", district: payload.district || "",
                    soil_visual_class: payload.soilType || "", soil_texture: payload.soilTexture || "",
                    drainage: payload.drainage || "", water_availability: payload.waterAvailability || "unknown",
                },
                measurements: { soil_ph: payload.soilPh === "" || payload.soilPh === undefined ? null : Number(payload.soilPh) },
                measurement_sources: { soil_ph: payload.phSource || "not_recorded" },
            }),
        });
    } catch (error) {
        throw new Error(error.name === "TimeoutError" ? "Farm-context screening timed out. Retry." : "Could not reach the crop catalog service. Check that it is running.");
    }
    const body = await readJson(response, "Farm-context crop records are unavailable.");
    if (body.schema_version !== "1.0" || !Array.isArray(body.items) || !body.candidate_pool) {
        throw new Error("The crop service returned an unexpected candidate response.");
    }
    return body;
}

export async function fetchCropCatalog(filters = {}) {
    const url = new URL(`${API}/crops/catalog`);
    Object.entries(filters).forEach(([key, value]) => {
        if (value !== undefined && value !== null && String(value).trim()) url.searchParams.set(key, String(value));
    });
    let response;
    try {
        response = await fetch(url, { signal: AbortSignal.timeout(15000) });
    } catch (error) {
        throw new Error(error.name === "TimeoutError" ? "Crop catalog request timed out. Retry." : "Could not reach the crop catalog service. Check that it is running.");
    }
    const body = await readJson(response, "Crop catalog data are unavailable.");
    if (body.schema_version !== "1.0" || !Array.isArray(body.items) || !body.pagination) {
        throw new Error("The crop catalog service returned an unexpected response format.");
    }
    return body;
}

export async function screenCropCatalogItem(recordKey, formValues = {}) {
    let response;
    try {
        response = await fetch(`${API}/crops/catalog/screen`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            signal: AbortSignal.timeout(15000),
            body: JSON.stringify({
                record_key: recordKey,
                measurements: {
                    soil_ph: formValues.ph === "" || formValues.ph === undefined ? null : Number(formValues.ph),
                    temperature: formValues.temp === "" || formValues.temp === undefined ? null : Number(formValues.temp),
                    rainfall_annual: formValues.rainfall === "" || formValues.rainfall === undefined ? null : Number(formValues.rainfall),
                },
                measurement_sources: { soil_ph: formValues.phSource || "not_recorded" },
            }),
        });
    } catch (error) {
        throw new Error(error.name === "TimeoutError" ? "Crop screening request timed out. Retry." : "Could not reach the crop screening service.");
    }
    return readJson(response, "Environmental screening is unavailable.");
}

