const SOIL_API_URL = (import.meta.env.VITE_SOIL_API_URL || "http://localhost:5001").replace(/\/$/, "");
// TensorFlow model loading and its first graph execution can be much slower than
// subsequent predictions on a Windows CPU. Keep this finite and configurable.
const configuredTimeout = Number(import.meta.env.VITE_SOIL_REQUEST_TIMEOUT_MS);
const REQUEST_TIMEOUT_MS = Number.isFinite(configuredTimeout) && configuredTimeout > 0
    ? configuredTimeout
    : 120_000;

export async function classifySoilImage(file) {
    const body = new FormData();
    body.append("file", file);

    const controller = new AbortController();
    let timedOut = false;
    const timeout = window.setTimeout(() => {
        timedOut = true;
        controller.abort();
    }, REQUEST_TIMEOUT_MS);

    try {
        const response = await fetch(`${SOIL_API_URL}/predict`, {
            method: "POST",
            body,
            signal: controller.signal,
        });
        const payload = await response.json().catch(() => ({}));

        if (!response.ok) {
            const error = new Error(payload.message || "Soil classification is unavailable. Please try again later.");
            error.status = response.status;
            throw error;
        }

        if (payload.status !== "classified" || !payload.prediction?.soil_class) {
            throw new Error("The soil service returned an unexpected response. Please try again.");
        }
        if (!Number.isFinite(payload.prediction.model_score)) {
            throw new Error("The soil service returned an invalid model score. Please try again.");
        }

        return {
            soilClass: payload.prediction.soil_class,
            modelScore: payload.prediction.model_score,
            scoreInterpretation: payload.prediction.score_interpretation,
            limitations: payload.limitations || [],
        };
    } catch (error) {
        if (error.name === "AbortError" && timedOut) {
            throw new Error("Soil classification timed out. Check the service and try again.");
        }
        if (error.name === "AbortError") {
            throw new Error("Soil classification request was cancelled. You can retry the image.");
        }
        if (error instanceof TypeError) {
            throw new Error("Could not reach the soil classification service. Check that it is running and try again.");
        }
        throw error;
    } finally {
        window.clearTimeout(timeout);
    }
}
