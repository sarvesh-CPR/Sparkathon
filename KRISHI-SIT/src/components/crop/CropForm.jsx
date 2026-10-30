import React, { useState } from "react";
import InputField from "../ui/InputField";
import Button from "../ui/Button";
import GlassCard from "../ui/GlassCard";
import { CROP_CATEGORIES, DRAINAGE_OPTIONS, INDIAN_STATES_AND_UTS, SOIL_TEXTURE_OPTIONS } from "../../config/cropCategories";

const SOIL_CLASSES = ["Black Soil", "Cinder Soil", "Laterite Soil", "Peat Soil", "Yellow Soil"];
const MODEL_FIELDS = [
    ["n", "Nitrogen (N)"], ["p", "Phosphorus (P)"], ["k", "Potassium (K)"],
    ["temp", "Temperature"], ["humidity", "Relative humidity"], ["ph", "Soil pH"], ["rainfall", "Rainfall"],
];
const TRAINING_RANGES = { n: [0, 140], p: [5, 145], k: [5, 205], temp: [8.825674745, 43.67549305], humidity: [14.25803981, 99.98187601], ph: [3.504752314, 9.93509073], rainfall: [20.21126747, 298.5601175] };

const fieldClass = "mt-1 w-full min-w-0 rounded-lg border border-white/10 bg-slate-900 px-3 py-2.5 text-sm text-white focus:border-emerald-300 focus:outline-none focus:ring-2 focus:ring-emerald-300/20";

export default function CropForm({ initial = {}, selectedCategory, onEdit, onAnalyzeModel, modelLoading = false, categoryCounts = {} }) {
    const [form, setForm] = useState({ country: "", category: "all", waterAvailability: "unknown", soilType: "", soilTexture: "", drainage: "", phSource: "not_recorded", ...initial });
    const [errors, setErrors] = useState({});
    const [modelErrors, setModelErrors] = useState({});

    const update = (key) => (event) => {
        const next = { ...form, [key]: event.target.value };
        setForm(next);
        setErrors((current) => ({ ...current, [key]: "" }));
        onEdit?.(next);
    };

    const analyzeModel = (event) => {
        event.preventDefault();
        const nextErrors = {};
        MODEL_FIELDS.forEach(([key, label]) => {
            const value = form[key] === "" || form[key] === undefined ? NaN : Number(form[key]);
            const range = TRAINING_RANGES[key];
            if (!Number.isFinite(value)) nextErrors[key] = `${label} is required.`;
            else if (value < range[0] || value > range[1]) nextErrors[key] = `Enter a value in the dataset range ${range[0]}–${range[1]}.`;
        });
        setModelErrors(nextErrors);
        if (!Object.keys(nextErrors).length) onAnalyzeModel?.(form);
    };

    return <GlassCard className="space-y-5">
        <div>
            <h2 className="text-xl font-semibold text-white">Build your farm context</h2>
            <p className="mt-1 text-sm text-white/60">Browse source-tagged crop records and see which profile fields can be compared. A planting date is not required here.</p>
        </div>

        <div className="space-y-5">
            <fieldset className="grid gap-3 sm:grid-cols-2">
                <legend className="mb-2 text-sm font-semibold text-emerald-100">1. Farm location</legend>
                <label className="text-xs text-white/75">Country<select value={form.country || ""} onChange={update("country")} className={fieldClass}><option value="">Not selected</option><option value="India">India</option><option value="Other">Other</option></select></label>
                <label className="text-xs text-white/75">State / union territory<select value={form.state || ""} onChange={update("state")} className={fieldClass}><option value="">Not selected</option>{INDIAN_STATES_AND_UTS.map((state) => <option key={state}>{state}</option>)}</select></label>
                <label className="text-xs text-white/75 sm:col-span-2">District (optional)<input value={form.district || ""} onChange={update("district")} className={fieldClass} maxLength={120} placeholder="Enter your district" /></label>
                <p className="text-xs text-white/45 sm:col-span-2">State and district are recorded as your context. No state-level crop requirements or planting calendar are configured yet.</p>
            </fieldset>

            <fieldset>
                <legend className="mb-2 text-sm font-semibold text-emerald-100">2. Crop group</legend>
                <label className="text-xs text-white/75">Filter source-tagged catalog<select value={selectedCategory ?? form.category ?? "all"} onChange={update("category")} className={fieldClass}>{CROP_CATEGORIES.map((item) => <option key={item.id} value={item.id}>{item.label}{categoryCounts[item.id] !== undefined ? ` (${categoryCounts[item.id]})` : ""}</option>)}</select></label>
                <p className="mt-1 text-xs text-white/45">Only categories with exact EcoCrop category-term mappings have catalog records. Zero-result groups remain available as filters and will not be filled with unrelated crops.</p>
            </fieldset>

            <fieldset className="grid gap-3 sm:grid-cols-2">
                <legend className="mb-2 text-sm font-semibold text-emerald-100">3. Soil and water context</legend>
                <label className="text-xs text-white/75 sm:col-span-2">Visual soil class (optional; separate from a soil test)<select value={form.soilType || ""} onChange={update("soilType")} className={fieldClass}><option value="">Not supplied</option>{SOIL_CLASSES.map((soil) => <option key={soil}>{soil}</option>)}</select></label>
                {form.soilSource === "image-classification" && <p className="-mt-2 text-xs text-amber-100 sm:col-span-2">Prefilled from soil image classification. This is visual context only; it does not measure nutrients, pH, moisture or fertility.</p>}
                <label className="text-xs text-white/75">Soil texture (optional)<select value={form.soilTexture || ""} onChange={update("soilTexture")} className={fieldClass}><option value="">Not supplied</option>{SOIL_TEXTURE_OPTIONS.map((value) => <option key={value}>{value}</option>)}</select></label>
                <label className="text-xs text-white/75">Drainage (optional)<select value={form.drainage || ""} onChange={update("drainage")} className={fieldClass}><option value="">Not supplied</option>{DRAINAGE_OPTIONS.map((value) => <option key={value.value} value={value.value}>{value.label}</option>)}</select></label>
                <label className="text-xs text-white/75">Water availability<select value={form.waterAvailability || "unknown"} onChange={update("waterAvailability")} className={fieldClass}><option value="unknown">Unknown</option><option value="rain_fed">Rain-fed</option><option value="assured_irrigation">Assured irrigation</option><option value="drip">Drip</option><option value="sprinkler">Sprinkler</option><option value="other">Other</option></select></label>
                <label className="text-xs text-white/75">Field area in acres (optional)<input type="number" min="0" step="any" value={form.landSizeAcres || ""} onChange={update("landSizeAcres")} className={fieldClass} />{errors.landSizeAcres && <span role="alert" className="mt-1 block text-red-300">{errors.landSizeAcres}</span>}</label>
                <label className="text-xs text-white/75">Measured soil pH (optional)<input type="number" min="0" max="14" step="any" value={form.soilPh ?? ""} onChange={update("soilPh")} className={fieldClass} aria-describedby="soil-ph-note" />{errors.soilPh && <span role="alert" className="mt-1 block text-red-300">{errors.soilPh}</span>}</label>
                <label className="text-xs text-white/75">pH source<select value={form.phSource || "not_recorded"} onChange={update("phSource")} className={fieldClass}><option value="not_recorded">Not recorded</option><option value="soil_lab">User-declared lab report</option><option value="field_meter">User-declared field meter</option><option value="external_measurement">Other measurement</option><option value="estimated">Estimate / unverified</option></select></label>
                <p id="soil-ph-note" className="text-xs text-white/45 sm:col-span-2">A pH value is compared only to EcoCrop soil-pH ranges. User-entered measurements are not independently verified. The classifier's five visual classes are not chemical measurements.</p>
            </fieldset>
            <p className="text-xs text-emerald-100/65">Farm context is kept separate from the Random Forest. To request model candidates, enter all seven numeric inputs below.</p>
        </div>

        <details className="rounded-xl border border-amber-100/15 bg-amber-100/[0.04] p-4">
            <summary className="cursor-pointer text-sm font-semibold text-amber-100">Advanced: experimental Random Forest</summary>
            <p className="mt-2 text-xs leading-relaxed text-white/60">Optional. Requires all seven model inputs. Their units and collection protocol are undocumented, and the model was fitted on the available 2,200-row dataset without independent held-out evaluation. Results are experimental vote shares, not crop-success probabilities. No values are prefilled.</p>
            <form onSubmit={analyzeModel} className="mt-4 space-y-3" noValidate>
                <div className="grid gap-3 sm:grid-cols-2">{MODEL_FIELDS.map(([key, label]) => <div key={key}><InputField id={key} type="number" label={`${label} (unit unverified) *`} value={form[key] ?? ""} onChange={update(key)} />{modelErrors[key] && <p role="alert" className="mt-1 text-xs text-red-300">{modelErrors[key]}</p>}</div>)}</div>
                <p className="text-xs text-white/45">Values must fall in the model dataset's observed numeric range. This range is not an agronomic validity range.</p>
                <Button type="submit" disabled={modelLoading}>{modelLoading ? "Running experimental model…" : "Run experimental model"}</Button>
            </form>
        </details>
    </GlassCard>;
}
