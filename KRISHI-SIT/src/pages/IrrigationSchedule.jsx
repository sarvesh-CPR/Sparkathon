import React, { useMemo, useRef, useState } from "react";
import { fetchIrrigationSchedule, fetchRainForecast } from "../api/irrigationApi";

const card = { background: "rgba(255,255,255,.05)", border: "1px solid rgba(56,189,248,.17)", borderRadius: 18, padding: 20 };

export default function IrrigationScheduler() {
    const [form, setForm] = useState(() => {
        const empty = { crop: "", soil_type: "", area_acres: "", planting_date: "", duration_category: "medium", irrigation_method: "unspecified", latitude: "", longitude: "" };
        try {
            const context = JSON.parse(sessionStorage.getItem("krishi.irrigationContext") || "{}");
            const saved = JSON.parse(sessionStorage.getItem("krishi.irrigationForm") || "{}");
            return context.crop ? { ...empty, ...saved, crop: String(context.crop).toLowerCase(), soil_type: context.soilType || saved.soil_type || "", area_acres: context.landSizeAcres || saved.area_acres || "", planting_date: context.plantingDate || saved.planting_date || "" } : { ...empty, ...saved };
        } catch { return empty; }
    });
    const [schedule, setSchedule] = useState(null);
    const [horizon, setHorizon] = useState("full_season");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [fieldErrors, setFieldErrors] = useState({});
    const [forecastInfo, setForecastInfo] = useState(null);
    const [forecast, setForecast] = useState(null);
    const requestVersion = useRef(0);

    const change = (key) => (event) => {
        requestVersion.current += 1;
        const nextForm = { ...form, [key]: event.target.value };
        setForm(nextForm);
        sessionStorage.setItem("krishi.irrigationForm", JSON.stringify(nextForm));
        setSchedule(null);
        setLoading(false);
        setError("");
        setForecast(null);
        setForecastInfo(null);
        setFieldErrors((old) => ({ ...old, [key]: "" }));
    };
    const updatePlan = async (mode = horizon) => {
        const version = ++requestVersion.current;
        setLoading(false);
        setSchedule(null);
        setError("");
        setFieldErrors({});
        if (!form.crop || !form.area_acres || !form.planting_date) {
            setFieldErrors({ crop: !form.crop ? "Choose a crop." : "", area_acres: !form.area_acres ? "Enter field size." : "", planting_date: !form.planting_date ? "Choose planting date." : "" });
            return;
        }
        if (new Date(`${form.planting_date}T00:00:00`).getTime() > Date.now() + 366 * 86400000) {
            setFieldErrors({ planting_date: "Planting date must be within the next 12 months." }); return;
        }
        const hasLatitude = form.latitude !== "";
        const hasLongitude = form.longitude !== "";
        if (hasLatitude !== hasLongitude) {
            setFieldErrors({ latitude: "Enter both coordinates, or leave both blank.", longitude: "Enter both coordinates, or leave both blank." }); return;
        }
        if (hasLatitude && (!Number.isFinite(Number(form.latitude)) || Number(form.latitude) < -90 || Number(form.latitude) > 90 || !Number.isFinite(Number(form.longitude)) || Number(form.longitude) < -180 || Number(form.longitude) > 180)) {
            setFieldErrors({ latitude: "Latitude must be between -90 and 90.", longitude: "Longitude must be between -180 and 180." }); return;
        }
        setLoading(true);
        let weather = null;
        if (mode === "next_7_days" && form.latitude !== "" && form.longitude !== "") {
            try {
                weather = await fetchRainForecast(Number(form.latitude), Number(form.longitude));
                setForecast(weather);
                setForecastInfo({ status: "available", source: "Open-Meteo", fetchedAt: weather.fetched_at });
            } catch {
                setForecast(null);
                setForecastInfo({ status: "unavailable", message: "Forecast could not be loaded; no weather adjustment was applied." });
            }
        } else if (mode === "next_7_days") {
            setForecast(null);
            setForecastInfo({ status: "unavailable", message: "Add latitude and longitude to request an Open-Meteo rainfall forecast." });
        }
        if (version !== requestVersion.current) return;
        try {
            const result = await fetchIrrigationSchedule({
                crop: form.crop, soil_type: form.soil_type || null, area_acres: Number(form.area_acres),
                planting_date: form.planting_date, duration_category: form.crop === "rice" ? form.duration_category : undefined,
                irrigation_method: form.irrigation_method, horizon: mode, weather,
            });
            if (version === requestVersion.current) setSchedule(result);
        } catch (err) {
            if (version === requestVersion.current) {
                setFieldErrors(err.fields || {});
                setError(err.message || "Could not generate the schedule. Check the crop service and inputs.");
            }
        } finally { if (version === requestVersion.current) setLoading(false); }
    };
    const visibleEvents = useMemo(() => schedule?.schedule || [], [schedule]);
    const grouped = useMemo(() => visibleEvents.reduce((all, event) => {
        const key = event.stage || "Planned checks";
        (all[key] ||= []).push(event);
        return all;
    }, {}), [visibleEvents]);
    const printSchedule = () => window.print();

    return <main className="min-h-screen bg-slate-950 text-white px-4 py-8 md:px-8">
        <div className="max-w-6xl mx-auto space-y-6">
            <header><p className="text-sky-300 text-xs tracking-[.2em] uppercase">Crop planning · stage-aware estimates</p><h1 className="text-3xl md:text-5xl font-extrabold mt-2">Irrigation Scheduler</h1><p className="text-white/65 mt-3 max-w-3xl">Create a full crop-cycle plan or inspect field checks due over the next seven days. Planned events are estimates; inspect soil moisture before irrigating.</p></header>
            <section style={card} className="print:hidden">
                <h2 className="text-xl font-semibold mb-4">Field and crop inputs</h2>
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                    <label className="text-sm">Crop *<select value={form.crop} onChange={change("crop")} className="block w-full mt-1 rounded-lg p-3 bg-slate-900 border border-white/15"><option value="">Select crop</option><option value="rice">Rice</option><option value="maize">Maize</option>{form.crop && !["rice", "maize"].includes(form.crop) && <option value={form.crop}>{form.crop} (no verified stage data)</option>}</select>{fieldErrors.crop && <small className="text-rose-300">{fieldErrors.crop}</small>}</label>
                    {form.crop === "rice" && <label className="text-sm">Rice duration group *<select value={form.duration_category} onChange={change("duration_category")} className="block w-full mt-1 rounded-lg p-3 bg-slate-900 border border-white/15"><option value="short">Short · 105 days reference</option><option value="medium">Medium · 135 days reference</option><option value="long">Long · 150 days reference</option></select><small className="text-white/50">TNAU Tamil Nadu reference groups; select a locally suitable variety.</small></label>}
                    <label className="text-sm">Planting/transplanting date *<input type="date" value={form.planting_date} onChange={change("planting_date")} className="block w-full mt-1 rounded-lg p-3 bg-slate-900 border border-white/15" />{fieldErrors.planting_date && <small className="text-rose-300">{fieldErrors.planting_date}</small>}</label>
                    <label className="text-sm">Field area (acres) *<input type="number" min="0.01" step="any" value={form.area_acres} onChange={change("area_acres")} className="block w-full mt-1 rounded-lg p-3 bg-slate-900 border border-white/15" />{fieldErrors.area_acres && <small className="text-rose-300">{fieldErrors.area_acres}</small>}</label>
                    <label className="text-sm">Soil class (optional context)<select value={form.soil_type} onChange={change("soil_type")} className="block w-full mt-1 rounded-lg p-3 bg-slate-900 border border-white/15"><option value="">Not supplied</option>{["Black Soil", "Cinder Soil", "Laterite Soil", "Peat Soil", "Yellow Soil"].map((s) => <option key={s}>{s}</option>)}</select></label>
                    <label className="text-sm">Irrigation method (optional)<select value={form.irrigation_method} onChange={change("irrigation_method")} className="block w-full mt-1 rounded-lg p-3 bg-slate-900 border border-white/15">{["unspecified", "surface", "drip", "sprinkler"].map((s) => <option key={s} value={s}>{s}</option>)}</select></label>
                    <label className="text-sm">Latitude for short forecast (optional)<input type="number" min="-90" max="90" step="any" value={form.latitude} onChange={change("latitude")} className="block w-full mt-1 rounded-lg p-3 bg-slate-900 border border-white/15" />{fieldErrors.latitude && <small className="text-rose-300">{fieldErrors.latitude}</small>}</label>
                    <label className="text-sm">Longitude for short forecast (optional)<input type="number" min="-180" max="180" step="any" value={form.longitude} onChange={change("longitude")} className="block w-full mt-1 rounded-lg p-3 bg-slate-900 border border-white/15" />{fieldErrors.longitude && <small className="text-rose-300">{fieldErrors.longitude}</small>}</label>
                </div>
                <div className="flex flex-wrap gap-3 mt-5"><button type="button" disabled={loading} onClick={() => { setHorizon("full_season"); updatePlan("full_season"); }} className="rounded-lg bg-sky-300 text-slate-950 font-semibold px-4 py-3 disabled:opacity-50">{loading && horizon === "full_season" ? "Generating…" : "Generate full-season plan"}</button><button type="button" disabled={loading} onClick={() => { setHorizon("next_7_days"); updatePlan("next_7_days"); }} className="rounded-lg border border-sky-200/30 px-4 py-3 disabled:opacity-50">Next 7 days</button></div>
                <p className="text-xs text-white/50 mt-3">No soil chemistry is required. Full-season stages currently have source data only for Rice and Maize.</p>
            </section>
            {error && <div role="alert" className="rounded-xl border border-rose-300/30 bg-rose-300/10 p-4">{error}</div>}
            {loading && <div role="status" className="p-6 text-sky-200">Generating schedule from the planning API…</div>}
            {schedule && <div className="space-y-5">
                <section style={card}>
                    <div className="flex flex-wrap justify-between gap-3"><div><p className="uppercase text-xs tracking-widest text-sky-300">{schedule.horizon === "full_season" ? "Full crop season · planned estimates" : "Operational window · next seven days"}</p><h2 className="text-2xl font-bold mt-2">{schedule.crop}</h2></div>{schedule.horizon === "full_season" && <button type="button" onClick={printSchedule} className="print:hidden rounded-lg border border-white/20 px-4 py-2">Print complete season / Save PDF</button>}</div>
                    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 mt-5 text-sm"><div>Planting date<strong className="block">{schedule.planting_date}</strong></div><div>Estimated completion<strong className="block">{schedule.estimated_completion_date}</strong></div><div>Duration<strong className="block">{schedule.duration_days} days</strong></div><div>Area<strong className="block">{schedule.area.value} acre · {schedule.area.area_square_metres.toFixed(0)} m²</strong></div></div>
                    <p className="text-sm text-white/65 mt-4">Method: {schedule.irrigation_method}. Water volume is not estimated because crop ET, effective rainfall, soil water capacity and system efficiency are not established.</p>
                    {schedule.data_source && <p className="text-xs text-sky-200/80 mt-2">Crop-stage source: <a href={schedule.data_source.split(": ")[1]} target="_blank" rel="noreferrer" className="underline">{schedule.data_source.split(": ")[0]}</a></p>}
                    {schedule.assumptions.map((item) => <p key={item} className="text-xs text-amber-100/70 mt-2">• {item}</p>)}
                </section>
                {schedule.horizon === "full_season" && <section style={card}><h2 className="text-xl font-semibold">Growth-stage overview</h2><div className="grid sm:grid-cols-2 gap-3 mt-4">{schedule.growth_stages.map((stage) => <article key={stage.name} className="rounded-xl bg-white/5 p-4"><h3 className="font-semibold">{stage.name}</h3><p className="text-sm text-sky-100/80">Days {stage.day_range[0]}–{stage.day_range[1]}</p><p className="text-xs text-white/60">{stage.date_range[0]} to {stage.date_range[1]}</p><p className="text-sm text-white/70 mt-2">{stage.guidance}</p></article>)}</div></section>}
                {schedule.horizon === "next_7_days" && <section style={card}><h2 className="font-semibold">Forecast status</h2><p className="text-sm mt-2">{schedule.weather?.status === "available" ? `Source: ${schedule.weather.source} · forecast retrieved ${schedule.weather.forecast_timestamp}. Rainfall is forecast data, not observed field rainfall.` : forecastInfo?.message || "Forecast unavailable, stale or invalid; no weather adjustment was applied."}</p>{forecast?.daily?.map((day) => <p key={day.date} className="text-xs text-white/65">{day.date}: forecast precipitation {day.precipitation_mm} mm</p>)}</section>}
                <section style={card}><h2 className="text-xl font-semibold">{schedule.horizon === "full_season" ? `Complete season calendar (${visibleEvents.length} entries)` : `Next-seven-days checks (${visibleEvents.length} entries)`}</h2>{Object.entries(grouped).map(([stage, entries]) => <div key={stage} className="mt-5"><h3 className="font-semibold text-sky-200 border-b border-white/10 pb-2">{stage}</h3><div className="space-y-2 mt-3">{entries.map((event) => <article key={`${event.date}-${event.day_after_planting}`} className="rounded-xl bg-white/5 p-4 grid gap-2 md:grid-cols-[150px_110px_1fr]"><div><strong>{event.date}</strong><p className="text-xs text-white/50">Day {event.day_after_planting}</p></div><div className="text-xs text-sky-100">{event.action_type === "weather_adjusted_suggestion" ? "Weather-adjusted suggestion" : "Planned check"}</div><div><p className="text-sm">{event.action}</p><p className="text-xs text-white/50 mt-1">{event.notes}</p><p className="text-xs text-amber-100/70 mt-1">No planned water depth or volume; actual application requires field inspection.</p></div></article>)}</div></div>)}{!visibleEvents.length && <p className="text-sm text-white/60 mt-3">No scheduled decision dates fall inside this view. Inspect crop stage and soil moisture; the API did not fabricate daily irrigation events.</p>}</section>
                <p className="text-xs text-white/45">Not historical records. Record actual irrigation separately; the current application has no event-history persistence.</p>
            </div>}
        </div>
        <style>{`@media print { body { background: white !important; } main { background: white !important; color: black !important; } section, article { break-inside: avoid; color: black !important; background: white !important; border-color: #ccc !important; } .print\\:hidden { display: none !important; } }`}</style>
    </main>;
}
