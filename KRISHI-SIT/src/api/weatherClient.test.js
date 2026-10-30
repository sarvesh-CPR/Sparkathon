import assert from "node:assert/strict";
import test from "node:test";
import { describeWeatherCode, resolveWeatherForLocation, WeatherLookupError } from "./weatherClient.js";

const KEY = "test-key-never-used-for-network";
const geocoding = [{ name: "Lonavala", state: "Maharashtra", country: "IN", lat: 18.75, lon: 73.4 }];
const current = {
  coord: { lat: 18.75, lon: 73.4 },
  weather: [{ id: 801, description: "few clouds", icon: "02d" }],
  main: { temp: 28, feels_like: 29, humidity: 60, pressure: 1008 },
  wind: { speed: 2.5 }, clouds: { all: 35 }, dt: 1793268000, timezone: 19800,
};
const forecast = {
  city: { name: "Lonavala", country: "IN", timezone: 19800 },
  list: [
    { dt: 1793278800, main: { temp: 28 }, weather: [{ id: 801 }] },
    { dt: 1793289600, main: { temp: 27 }, weather: [{ id: 500 }] },
  ],
};

function jsonResponse(body, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

test("geocodes Lonavala and maps OpenWeather current and five-day forecast contracts", async () => {
  const calls = [];
  const result = await resolveWeatherForLocation(" Lonavala ", async (url) => {
    const requestUrl = new URL(url);
    calls.push(requestUrl);
    if (requestUrl.pathname.endsWith("/geo/1.0/direct")) return jsonResponse(geocoding);
    if (requestUrl.pathname.endsWith("/data/2.5/weather")) return jsonResponse(current);
    if (requestUrl.pathname.endsWith("/data/2.5/forecast")) return jsonResponse(forecast);
    throw new Error("Unexpected provider endpoint");
  }, KEY);

  assert.equal(calls.length, 3);
  assert.equal(calls[0].hostname, "api.openweathermap.org");
  assert.equal(calls[0].searchParams.get("q"), "Lonavala");
  assert.equal(calls[0].searchParams.get("limit"), "1");
  assert.equal(calls[1].searchParams.get("lat"), "18.75");
  assert.equal(calls[1].searchParams.get("lon"), "73.4");
  assert.equal(calls[1].searchParams.get("units"), "metric");
  assert.equal(calls.every((url) => url.searchParams.get("appid") === KEY), true);
  assert.equal(result.current.name, "Lonavala");
  assert.equal(result.current.country, "IN");
  assert.equal(result.current.temperatureC, 28);
  assert.equal(result.current.description, "few clouds");
  assert.equal(result.current.weatherCode, 2);
  assert.equal(result.current.forecastDays, 5);
  assert.equal(result.hourly.time.length, 2);
  assert.equal(result.hourly.weather_code[1], 61);
});

test("requires a configured key without sending a request", async () => {
  let calls = 0;
  await assert.rejects(
    resolveWeatherForLocation("Lonavala", async () => { calls += 1; }, ""),
    (error) => error instanceof WeatherLookupError && error.code === "configuration_missing",
  );
  assert.equal(calls, 0);
});

test("rejects empty and unknown locations without requesting current weather", async () => {
  await assert.rejects(resolveWeatherForLocation("  ", fetch, KEY), (error) => error.code === "empty_location");
  let calls = 0;
  await assert.rejects(
    resolveWeatherForLocation("Nowhere", async () => { calls += 1; return jsonResponse([]); }, KEY),
    (error) => error instanceof WeatherLookupError && error.code === "location_not_found" && error.stage === "geocoding",
  );
  assert.equal(calls, 1);
});

test("reports authorization, rate-limit and stage-specific provider failures", async () => {
  await assert.rejects(
    resolveWeatherForLocation("Lonavala", async () => jsonResponse({}, 401), KEY),
    (error) => error.code === "unauthorized" && error.stage === "geocoding",
  );
  let count = 0;
  await assert.rejects(
    resolveWeatherForLocation("Lonavala", async (url) => {
      const parsed = new URL(url);
      if (parsed.pathname.endsWith("/geo/1.0/direct")) return jsonResponse(geocoding);
      count += 1;
      return jsonResponse({}, 429);
    }, KEY),
    (error) => error.code === "rate_limited" && error.stage === "weather",
  );
  assert.ok(count > 0);
});

test("rejects malformed locations and incomplete current or forecast data", async () => {
  await assert.rejects(
    resolveWeatherForLocation("Lonavala", async () => jsonResponse([{ ...geocoding[0], lat: "18.75" }]), KEY),
    (error) => error.code === "invalid_response" && error.stage === "geocoding",
  );
  await assert.rejects(
    resolveWeatherForLocation("Lonavala", async (url) => {
      const parsed = new URL(url);
      if (parsed.pathname.endsWith("/geo/1.0/direct")) return jsonResponse(geocoding);
      if (parsed.pathname.endsWith("/data/2.5/weather")) return jsonResponse(current);
      return jsonResponse({ city: { timezone: 0 }, list: [] });
    }, KEY),
    (error) => error.code === "invalid_response" && error.stage === "weather",
  );
});

test("maps network timeouts and OpenWeather codes to existing UI condition groups", async () => {
  await assert.rejects(
    resolveWeatherForLocation("Lonavala", async () => { throw Object.assign(new Error("timeout"), { name: "TimeoutError" }); }, KEY),
    (error) => error.code === "timeout" && error.stage === "geocoding",
  );
  assert.equal(describeWeatherCode(0), "Clear sky");
  assert.equal(describeWeatherCode(61), "Rain");
  assert.equal(describeWeatherCode(999), "Conditions unavailable");
});
