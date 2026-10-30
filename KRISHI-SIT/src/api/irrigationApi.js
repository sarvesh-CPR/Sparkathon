const API = import.meta.env.VITE_SOIL_API_URL || "http://localhost:5001";

export async function fetchIrrigationSchedule(payload) {
    let response;
    try {
        response = await fetch(`${API}/irrigation/schedule`, {
            method: "POST", headers: { "Content-Type": "application/json" }, signal: AbortSignal.timeout(15000),
            body: JSON.stringify(payload),
        });
    } catch (error) {
        throw new Error(error.name === "TimeoutError" ? "Irrigation planning request timed out. Try again." : "Could not reach the irrigation planning service. Check that it is running.");
    }
    const body = await response.json().catch(() => ({}));
    if (!response.ok) {
        const error = new Error(body.message || "The irrigation schedule could not be generated.");
        error.fields = body.fields || {};
        throw error;
    }
    return body;
}

export async function fetchRainForecast(latitude, longitude) {
    if (!Number.isFinite(latitude) || latitude < -90 || latitude > 90 || !Number.isFinite(longitude) || longitude < -180 || longitude > 180) {
        throw new Error("Enter valid latitude and longitude.");
    }
    const url = new URL("https://api.open-meteo.com/v1/forecast");
    url.search = new URLSearchParams({ latitude, longitude, forecast_days: "7", daily: "precipitation_sum", timezone: "auto" });
    const response = await fetch(url, { signal: AbortSignal.timeout(10000) });
    if (!response.ok) throw new Error("Weather provider request failed.");
    const body = await response.json();
    if (!Array.isArray(body.daily?.time) || !Array.isArray(body.daily?.precipitation_sum) || body.daily.time.length !== body.daily.precipitation_sum.length) throw new Error("Weather provider returned incomplete data.");
    return {
        source: "Open-Meteo",
        fetched_at: new Date().toISOString(),
        daily: body.daily.time.map((date, index) => ({ date, precipitation_mm: body.daily.precipitation_sum[index] })),
    };
}
