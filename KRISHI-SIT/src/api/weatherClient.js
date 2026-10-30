const GEOCODING_URL = "https://api.openweathermap.org/geo/1.0/direct";
const CURRENT_URL = "https://api.openweathermap.org/data/2.5/weather";
const FORECAST_URL = "https://api.openweathermap.org/data/2.5/forecast";
const OPEN_WEATHER_KEY = import.meta.env?.VITE_OPEN_WEATHER_KEY?.trim() || "";
const REQUEST_TIMEOUT_MS = 15000;

export class WeatherLookupError extends Error {
  constructor(code, stage) {
    super(code);
    this.name = "WeatherLookupError";
    this.code = code;
    this.stage = stage;
  }
}

function elapsedSince(startedAt) {
  const now = globalThis.performance?.now?.() ?? Date.now();
  return Math.round(now - startedAt);
}

async function requestJson(url, stage, fetchImpl) {
  const startedAt = globalThis.performance?.now?.() ?? Date.now();
  let response;
  try {
    response = await fetchImpl(url, { signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS) });
  } catch (error) {
    const category = error?.name === "TimeoutError" ? "timeout" : "network";
    console.warn("[weather] request failed", {
      stage,
      provider: new URL(url).hostname,
      category,
      durationMs: elapsedSince(startedAt),
    });
    throw new WeatherLookupError(category, stage);
  }

  console.info("[weather] request completed", {
    stage,
    provider: new URL(url).hostname,
    status: response.status,
    durationMs: elapsedSince(startedAt),
  });
  if (!response.ok) {
    const code = response.status === 401 || response.status === 403
      ? "unauthorized"
      : response.status === 429
        ? "rate_limited"
        : response.status === 404 && stage === "geocoding"
          ? "location_not_found"
          : "provider_error";
    throw new WeatherLookupError(code, stage);
  }

  try {
    return await response.json();
  } catch {
    throw new WeatherLookupError("invalid_response", stage);
  }
}

export function describeWeatherCode(code) {
  if (code === 0) return "Clear sky";
  if ([1, 2, 3].includes(code)) return "Partly cloudy";
  if ([45, 48].includes(code)) return "Fog";
  if ([51, 53, 55, 56, 57].includes(code)) return "Drizzle";
  if ([61, 63, 65, 66, 67, 80, 81, 82].includes(code)) return "Rain";
  if ([71, 73, 75, 77, 85, 86].includes(code)) return "Snow";
  if ([95, 96, 99].includes(code)) return "Thunderstorm";
  return "Conditions unavailable";
}

function isFiniteNumber(value) {
  return typeof value === "number" && Number.isFinite(value);
}

function toCityLocalIso(unixSeconds, timezoneOffsetSeconds) {
  return new Date((unixSeconds + timezoneOffsetSeconds) * 1000).toISOString().slice(0, 16);
}

// Convert OpenWeather condition groups to the WMO-like codes already consumed
// by the existing icon renderer. The text description comes from OpenWeather.
function normalizeConditionCode(code) {
  if (!Number.isInteger(code)) return null;
  if (code >= 200 && code < 300) return 95;
  if (code >= 300 && code < 400) return 51;
  if (code >= 500 && code < 600) return 61;
  if (code >= 600 && code < 700) return 71;
  if (code >= 700 && code < 800) return 45;
  if (code === 800) return 0;
  if (code === 801) return 2;
  if (code === 802) return 2;
  if (code === 803 || code === 804) return 3;
  return null;
}

function buildUrl(base, parameters) {
  const url = new URL(base);
  url.search = new URLSearchParams(parameters);
  return url;
}

function validateCurrent(body) {
  const weather = body?.weather?.[0];
  const required = [body?.coord?.lat, body?.coord?.lon, body?.main?.temp, body?.main?.feels_like,
    body?.main?.humidity, body?.wind?.speed, body?.dt, body?.timezone];
  if (required.some((value) => !isFiniteNumber(value)) || !weather ||
      typeof weather.description !== "string" || !weather.description.trim()) {
    throw new WeatherLookupError("invalid_response", "weather");
  }
  return weather;
}

function validateForecast(body) {
  if (!Array.isArray(body?.list) || body.list.length === 0 || !isFiniteNumber(body?.city?.timezone)) {
    throw new WeatherLookupError("invalid_response", "weather");
  }
  const hourly = body.list.map((item) => {
    const temperature = item?.main?.temp;
    const timestamp = item?.dt;
    const code = item?.weather?.[0]?.id;
    if (!isFiniteNumber(temperature) || !isFiniteNumber(timestamp) || !Number.isInteger(code)) {
      throw new WeatherLookupError("invalid_response", "weather");
    }
    return { time: toCityLocalIso(timestamp, body.city.timezone), temperature_2m: temperature, weather_code: normalizeConditionCode(code) };
  });
  return {
    time: hourly.map((item) => item.time),
    temperature_2m: hourly.map((item) => item.temperature_2m),
    weather_code: hourly.map((item) => item.weather_code),
  };
}

export async function resolveWeatherForLocation(location, fetchImpl = fetch, apiKey = OPEN_WEATHER_KEY) {
  const query = typeof location === "string" ? location.trim() : "";
  if (!query) throw new WeatherLookupError("empty_location", "geocoding");
  if (!apiKey) throw new WeatherLookupError("configuration_missing", "configuration");

  const geocodingUrl = buildUrl(GEOCODING_URL, { q: query, limit: "1", appid: apiKey });
  const geocoding = await requestJson(geocodingUrl, "geocoding", fetchImpl);
  const place = Array.isArray(geocoding) ? geocoding[0] : null;
  if (!place) throw new WeatherLookupError("location_not_found", "geocoding");
  if (typeof place.name !== "string" || !place.name.trim() ||
      !isFiniteNumber(place.lat) || place.lat < -90 || place.lat > 90 ||
      !isFiniteNumber(place.lon) || place.lon < -180 || place.lon > 180) {
    throw new WeatherLookupError("invalid_response", "geocoding");
  }

  const parameters = { lat: String(place.lat), lon: String(place.lon), appid: apiKey, units: "metric" };
  const [currentBody, forecastBody] = await Promise.all([
    requestJson(buildUrl(CURRENT_URL, parameters), "weather", fetchImpl),
    requestJson(buildUrl(FORECAST_URL, parameters), "weather", fetchImpl),
  ]);
  const currentCondition = validateCurrent(currentBody);
  const hourly = validateForecast(forecastBody);
  const timezoneOffset = currentBody.timezone;
  const observedWeatherCode = normalizeConditionCode(currentCondition.id);
  const currentTime = toCityLocalIso(currentBody.dt, timezoneOffset);
  const oneHourRain = currentBody.rain?.["1h"];
  const threeHourRain = currentBody.rain?.["3h"];

  return {
    current: {
      name: place.name,
      country: place.country || "",
      time: currentTime,
      retrievedAt: new Date().toISOString(),
      temperatureC: currentBody.main.temp,
      feelsLikeC: currentBody.main.feels_like,
      humidityPercent: currentBody.main.humidity,
      windSpeedMs: currentBody.wind.speed,
      pressureHpa: isFiniteNumber(currentBody.main.pressure) ? currentBody.main.pressure : null,
      cloudCoverPercent: isFiniteNumber(currentBody.clouds?.all) ? currentBody.clouds.all : null,
      precipitationMm: isFiniteNumber(oneHourRain) ? oneHourRain : isFiniteNumber(threeHourRain) ? threeHourRain : 0,
      weatherCode: observedWeatherCode,
      description: currentCondition.description,
      latitude: place.lat,
      longitude: place.lon,
      forecastDays: 5,
    },
    hourly,
  };
}
