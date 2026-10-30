import React, { useRef, useState } from "react";
import CropForm from "../components/crop/CropForm";
import CropResultCard from "../components/crop/CropResultCard";
import { fetchCropRecommendations } from "../api/cropApi";

const MODEL_IRRIGATION_CROPS = new Set(["rice", "maize"]);

export default function CropRecommendation({ onOpenIrrigation }) {
    const [initial] = useState(() => {
        try { return { ...JSON.parse(sessionStorage.getItem("krishi.cropPlanningContext") || "{}"), ...JSON.parse(sessionStorage.getItem("krishi.cropForm") || "{}") }; }
        catch { return {}; }
    });
    const [formValues, setFormValues] = useState({ country: "", category: "all", waterAvailability: "unknown", ...initial });
    const [modelResults, setModelResults] = useState(null);
    const [modelLoading, setModelLoading] = useState(false);
    const [modelError, setModelError] = useState("");
    const requestVersion = useRef(0);

    const onEdit = (values) => {
        setFormValues(values);
        sessionStorage.setItem("krishi.cropForm", JSON.stringify(values));
        requestVersion.current += 1;
        setModelResults(null);
        setModelError("");
        setModelLoading(false);
    };

    const analyzeModel = async (values) => {
        const version = ++requestVersion.current;
        setFormValues(values);
        sessionStorage.setItem("krishi.cropForm", JSON.stringify(values));
        setModelResults(null);
        setModelError("");
        setModelLoading(true);
        try {
            const result = await fetchCropRecommendations(values);
            if (version === requestVersion.current) setModelResults(result);
        } catch (error) {
            if (version === requestVersion.current) setModelError(error.message || "Experimental model is unavailable.");
        } finally {
            if (version === requestVersion.current) setModelLoading(false);
        }
    };

    const openIrrigation = (cropName) => {
        if (!onOpenIrrigation) return;
        const context = { crop: cropName, soilType: formValues.soilType || "", landSizeAcres: formValues.landSizeAcres || "", plantingDate: "", country: formValues.country || "", state: formValues.state || "", district: formValues.district || "", waterAvailability: formValues.waterAvailability || "unknown" };
        sessionStorage.setItem("krishi.irrigationContext", JSON.stringify(context));
        sessionStorage.removeItem("krishi.irrigationForm");
        onOpenIrrigation(context);
    };

    return <main className="min-h-screen bg-[radial-gradient(ellipse_at_top,_#103724_0%,_#06130d_44%,_#020906_100%)] px-4 py-8 text-white sm:px-6 lg:px-8">
        <div className="mx-auto max-w-7xl">
            <header className="mb-7"><p className="text-xs uppercase tracking-[0.24em] text-emerald-300/75">KRISHI crop planning</p><h1 className="mt-2 text-3xl font-bold sm:text-4xl">Crop Recommendation</h1><p className="mt-3 max-w-3xl text-sm leading-relaxed text-white/60">Use the available crop profiles and farm context for preliminary screening. Missing evidence remains visible; results are not guarantees of suitability.</p></header>
            <div className="grid items-start gap-6 xl:grid-cols-[minmax(320px,0.8fr)_minmax(0,1.2fr)]">
                <section className="min-w-0 rounded-3xl border border-emerald-200/15 bg-[#06130e]/90 p-4 shadow-xl sm:p-6" aria-label="Crop recommendation inputs"><CropForm initial={initial} selectedCategory={formValues.category} onEdit={onEdit} onAnalyzeModel={analyzeModel} modelLoading={modelLoading} /></section>
                <div className="min-w-0 space-y-5">
                    <section className="rounded-3xl border border-amber-200/15 bg-[#10130b]/90 p-5 sm:p-6" aria-labelledby="crop-results-heading">
                        <p className="text-xs uppercase tracking-[0.2em] text-amber-200/60">Experimental model · 22 supported crops</p>
                        <h2 id="crop-results-heading" className="mt-1 text-xl font-semibold text-amber-100">Crop Recommendations</h2>
                        <p className="mt-3 text-xs leading-relaxed text-white/55">These are the Random Forest's actual top candidates from the seven numeric inputs. Vote shares are uncalibrated and are not farm-specific success probabilities. Catalog crops outside the model's 22 trained labels are not predicted here.</p>
                        {modelLoading && <p role="status" className="mt-4 text-sm text-amber-100/75">Running the experimental model…</p>}
                        {modelError && <div role="alert" className="mt-4 rounded-xl border border-red-200/20 bg-red-300/10 p-4 text-sm text-red-100">{modelError}<button type="button" className="ml-3 underline" onClick={() => analyzeModel(formValues)}>Retry</button></div>}
                        {!modelLoading && !modelError && !modelResults && <p className="mt-4 text-sm text-white/45">Enter all seven experimental inputs on the left and run the analysis. Your farm-context fields alone do not create a model prediction.</p>}
                        {!modelLoading && modelResults && <div className="mt-4 space-y-3">{modelResults.recommendations?.length ? modelResults.recommendations.map((item, index) => {
                            const crop = { name: item.crop, modelScore: item.model_score, explanation: item.explanation, catalogMatch: item.catalog_match };
                            const canPlan = MODEL_IRRIGATION_CROPS.has(String(item.crop).toLowerCase());
                            return <CropResultCard key={`${item.crop}-${index}`} crop={crop} index={index + 1} onSelect={canPlan ? () => openIrrigation(item.crop) : undefined} />;
                        }) : <p className="text-sm text-white/55">The model returned no positive-vote candidates for these inputs.</p>}<p className="text-xs text-white/45">Submitted features: {Object.keys(modelResults.input_features || {}).join(", ")}.</p></div>}
                    </section>
                </div>
            </div>
        </div>
    </main>;
}
