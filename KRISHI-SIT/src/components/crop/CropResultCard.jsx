import React from "react";

export default function CropResultCard({ crop, index = 1, onSelect }) {
    const matchedProfiles = crop.catalogMatch?.profiles || [];
    const catalogProfile = crop.catalogMatch?.status === "exact" ? matchedProfiles[0] : null;
    return <div className="flex flex-wrap items-center justify-between gap-4 p-4 rounded-xl bg-white/4 border border-white/6">
        <div><div className="text-xs text-white/60">Preliminary model ranking #{index}</div><div className="text-lg font-semibold">{crop.name}</div>
            {Number.isFinite(crop.modelScore) && <div className="text-xs text-white/65 mt-1">Uncalibrated Random Forest vote share: {(crop.modelScore * 100).toFixed(1)}%</div>}
            <div className="text-xs text-white/50 mt-2">{crop.explanation}</div>
            {catalogProfile ? <div className="mt-2 text-xs text-emerald-100/80">
                Exact EcoCrop common-name match: {catalogProfile.scientific_name || "scientific name unavailable"} · {catalogProfile.source_category_terms.join(", ") || "category not recorded"}
            </div> : <div className="mt-2 text-xs text-amber-100/75">EcoCrop profile match: {crop.catalogMatch?.status || "not assessed"}{crop.catalogMatch?.status === "ambiguous" ? ` (${matchedProfiles.length} exact-name records; choose a profile in the catalog below)` : ""}. No profile was inferred by fuzzy matching.</div>}
            {crop.contextualScreening ? <div className="mt-2 text-xs text-amber-100/80">
                Contextual screening: {crop.contextualScreening.status.replaceAll("_", " ")} — {crop.contextualScreening.summary}
                {crop.contextualScreening.checked_requirements.map((item) => <p key={item.requirement} className="mt-1">{item.requirement}: {item.comparison}, entered value source {item.source} (not independently verified).</p>)}
                {crop.contextualScreening.not_assessed_requirements.map((item) => <p key={item.requirement} className="mt-1">Not assessed — {item.requirement}: {item.reason}</p>)}
            </div> : <div className="text-xs text-amber-100/80 mt-2">Farm suitability: not assessed. {crop.contextSummary}</div>}
            {catalogProfile?.gaez_context?.map((context) => <div key={context.source_row_id} className="mt-2 text-xs text-sky-100/70">GAEZ {context.country}, {context.time_period} ({context.scenario}), {context.water_management}: country-level historical context only; not a farm-level recommendation.</div>)}
        </div>
        {onSelect && <button type="button" onClick={onSelect} className="text-sm px-3 py-2 rounded-md bg-emerald-300/15 border border-emerald-200/20">Plan irrigation</button>}
    </div>;
}
