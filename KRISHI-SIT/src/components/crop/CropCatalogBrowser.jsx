import React, { useEffect, useRef, useState } from "react";
import { fetchContextualCandidates } from "../../api/cropApi";
import { CROP_CATEGORIES } from "../../config/cropCategories";

const STATUS = { compatible: "Supported by available evidence", conditional: "Conditional", potential_mismatch: "Potential mismatch", not_assessed: "Not assessed" };

function RequirementLine({ label, item }) {
    const values = Object.values(item?.source_values || {}).filter((value) => value !== "" && value !== null);
    return <p className="text-xs text-white/60"><strong className="text-white/80">{label}:</strong> {values.length ? values.join(" · ") : "not recorded"} <span className="text-amber-100/65">({item?.source_status || "missing"}; {item?.units_verified ? "unit defined" : "units unverified"})</span></p>;
}

export default function CropCatalogBrowser({ selectedCategory = "all", farmContext = {}, refreshKey = 0, onPlanCrop }) {
    const { country = "", state = "", district = "", soilType = "", soilTexture = "", drainage = "", waterAvailability = "unknown", soilPh = "", phSource = "not_recorded" } = farmContext;
    const [search, setSearch] = useState("");
    const category = selectedCategory || "all";
    const [page, setPage] = useState(1);
    const [resultState, setResultState] = useState(null);
    const [errorState, setErrorState] = useState(null);
    const [loading, setLoading] = useState(false);
    const [retry, setRetry] = useState(0);
    const requestId = useRef(0);
    const queryKey = JSON.stringify([search, category, page, country, state, district, soilType, soilTexture, drainage, waterAvailability, soilPh, phSource, refreshKey]);
    const data = resultState?.key === queryKey ? resultState.data : null;
    const error = errorState?.key === queryKey ? errorState.message : "";

    useEffect(() => setPage(1), [search, category]);
    useEffect(() => {
        const id = ++requestId.current;
        const requestedKey = queryKey;
        const timer = setTimeout(async () => {
            setLoading(true);
            setErrorState(null);
            try {
                const response = await fetchContextualCandidates({
                    category, search, page, pageSize: 20,
                    country, state, district, soilType, soilTexture, drainage, waterAvailability, soilPh, phSource,
                });
                if (id === requestId.current) setResultState({ key: requestedKey, data: response });
            } catch (reason) {
                if (id === requestId.current) setErrorState({ key: requestedKey, message: reason.message || "Crop catalog is unavailable." });
            } finally {
                if (id === requestId.current) setLoading(false);
            }
        }, 160);
        return () => clearTimeout(timer);
    }, [queryKey, retry, search, category, page, country, state, district, soilType, soilTexture, drainage, waterAvailability, soilPh, phSource, refreshKey]);

    return <section className="rounded-3xl border border-emerald-200/10 bg-[#06130e]/90 p-5 sm:p-7" aria-labelledby="crop-catalog-heading">
        <div className="flex flex-wrap items-end justify-between gap-4"><div><p className="text-xs uppercase tracking-[0.2em] text-emerald-300/70">Master crop catalog · {CROP_CATEGORIES.find((item) => item.id === category)?.label || "All catalog records"}</p><h2 id="crop-catalog-heading" className="mt-1 text-2xl font-semibold text-white">Crop Candidates for Your Farm</h2><p className="mt-2 max-w-3xl text-sm text-white/60">Catalog candidates are for exploration and screening, not guaranteed suitability recommendations. They are independent of the experimental Random Forest.</p></div>{data && <span className="text-sm text-white/55">{data.pagination.total.toLocaleString()} matching records</span>}</div>
        <label className="mt-5 block max-w-xl text-xs text-white/70">Search common or scientific name<input value={search} onChange={(event) => setSearch(event.target.value)} className="mt-1 w-full rounded-lg border border-white/10 bg-slate-900 px-3 py-2 text-sm text-white" placeholder="e.g. chickpea" /></label>
        {!data && !error && <p role="status" className="mt-5 text-sm text-emerald-100/70">Loading crop catalog…</p>}
        {error && <div role="alert" className="mt-5 rounded-xl border border-red-200/20 bg-red-300/10 p-4 text-sm text-red-100">{error}<button type="button" onClick={() => setRetry((value) => value + 1)} className="ml-3 underline">Retry</button></div>}
        {!loading && !error && data?.items?.length === 0 && <p className="mt-5 rounded-xl bg-white/5 p-5 text-sm text-white/65">No verified catalog records match this category and search. No unrelated crops have been substituted.</p>}
        {!loading && !error && data?.items?.length > 0 && <div className="mt-5 space-y-3">{data.items.map((crop) => {
            const assessment = crop.farm_context_assessment || {};
            const canPlan = ["rice", "maize"].includes(String(crop.common_name || "").toLowerCase());
            return <article key={crop.record_key} className="min-w-0 rounded-xl border border-white/6 bg-white/4 p-4">
                <div className="flex flex-wrap items-start justify-between gap-3"><div className="min-w-0"><h3 className="break-words text-lg font-semibold text-white">{crop.common_name || crop.scientific_name || "Unnamed EcoCrop record"}</h3>{crop.scientific_name && <p className="mt-1 text-sm italic text-white/60">{crop.scientific_name}</p>}<p className="mt-1 break-all text-xs text-white/40">{crop.record_key} · EcoPortCode {crop.ecoport_code || "not supplied"}</p></div><span className="rounded-full border border-amber-200/20 bg-amber-100/5 px-3 py-1 text-xs text-amber-100/80">{crop.model_coverage?.supported ? `RF class: ${crop.model_coverage.label}` : "Catalog only"}</span></div>
                <div className="mt-3 flex flex-wrap gap-2">{crop.source_category_terms?.length ? crop.source_category_terms.map((term) => <span key={term} className="rounded-full bg-emerald-200/10 px-2.5 py-1 text-xs text-emerald-100/80">{term}</span>) : <span className="text-xs text-white/45">No source category recorded</span>}</div>
                <p className="mt-3 text-sm text-amber-100/85">Suitability status: {STATUS[assessment.status] || "Not assessed"}</p><p className="mt-1 text-xs text-white/55">{assessment.summary || "Suitability not assessed — insufficient verified regional or environmental data."}</p>
                {assessment.checked_requirements?.map((item) => <p key={item.requirement} className="mt-1 text-xs text-emerald-100/70">Checked {item.requirement}: {item.comparison.replaceAll("_", " ")} ({item.entered_value} {item.unit}; {item.source_status}).</p>)}
                {assessment.not_assessed_requirements?.map((item) => <p key={item.requirement} className="mt-1 text-xs text-white/50">Not assessed — {item.requirement}: {item.reason}</p>)}
                <div className="mt-4 space-y-1.5"><RequirementLine label="Temperature" item={crop.environmental_requirements?.temperature} /><RequirementLine label="Annual rainfall" item={crop.environmental_requirements?.rainfall_annual} /><RequirementLine label="Soil pH" item={crop.environmental_requirements?.soil_ph} /><RequirementLine label="Soil texture" item={crop.environmental_requirements?.soil_texture} /><RequirementLine label="Drainage" item={crop.environmental_requirements?.drainage} /><RequirementLine label="Crop cycle" item={crop.environmental_requirements?.crop_cycle} /></div>
                <p className="mt-2 text-xs text-white/50">Regional suitability: {crop.regional_context?.assessment_status || "not assessed"}. Water suitability: {crop.water_context?.assessment_status || "not assessed"}. Planting window: not assessed without a verified regional calendar.</p>
                {crop.gaez_context?.length > 0 && <div className="mt-3 rounded-xl border border-sky-200/15 bg-sky-100/5 p-3 text-xs text-sky-50/75">{crop.gaez_context.map((context) => <div key={context.source_row_id} className="mb-2 last:mb-0"><strong>{context.country} country context · {context.time_period} · {context.scenario}</strong><p className="mt-1">{context.crop_name}; {context.climate_data_source}; {context.water_management}. Aggregate historical context only; not a farm-level score. Crosswalk: {context.crop_identity_crosswalk_status}.</p>{context.source_url && <a href={context.source_url} target="_blank" rel="noreferrer" className="mt-1 inline-block underline">Source and attribution</a>}</div>)}</div>}
                <details className="mt-3 text-xs text-white/50"><summary className="cursor-pointer">Source and data notes</summary><p className="mt-2">{crop.source?.attribution}. Licence: {crop.source?.license_status}. Plant identity and original source categories are retained; unmapped categories remain unknown.</p>{crop.synonyms && <p className="mt-1">Source synonyms: {crop.synonyms}</p>}</details>
                {canPlan && onPlanCrop && <button type="button" onClick={() => onPlanCrop(crop.common_name)} className="mt-3 rounded-lg border border-emerald-200/20 bg-emerald-200/10 px-3 py-2 text-sm">Plan irrigation</button>}
            </article>;
        })}</div>}
        {data?.pagination?.pages > 1 && <nav className="mt-5 flex items-center justify-end gap-3" aria-label="Crop catalog pages"><button type="button" disabled={page <= 1 || loading} onClick={() => setPage((value) => value - 1)} className="rounded-lg border border-white/10 px-3 py-2 text-sm disabled:opacity-40">Previous</button><span aria-live="polite" className="text-sm text-white/60">Page {data.pagination.page} of {data.pagination.pages}</span><button type="button" disabled={page >= data.pagination.pages || loading} onClick={() => setPage((value) => value + 1)} className="rounded-lg border border-white/10 px-3 py-2 text-sm disabled:opacity-40">Next</button></nav>}
    </section>;
}
