import React, { useRef, useState } from "react";
import GlassCard from "../ui/GlassCard";
import Button from "../ui/Button";
import IconUpload from "../ui/IconUpload";
import LoadingDots from "../ui/LoadingDots";

/**
 * File uploader component. Accepts onDetect(result) callback and detectFn(file) (returns promise).
 * If detectFn omitted, component expects parent to handle the detection when file changes.
 */
export default function SoilUploader({ onDetect, onDetecting, detectFn, accept = "image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp" }) {
    const fileRef = useRef(null);
    const [file, setFile] = useState(null);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState(null);
    const busyRef = useRef(false);

    const pickFile = (e) => {
        setError(null);
        onDetect?.(null);
        const f = e?.target?.files?.[0];
        if (!f) return;
        const supported = /\.(jpe?g|png|webp)$/i.test(f.name) || ["image/jpeg", "image/png", "image/webp"].includes(f.type);
        if (!supported) {
            setFile(null);
            setError("Choose a JPG, PNG, or WEBP image.");
            e.target.value = "";
            return;
        }
        if (f.size > 5 * 1024 * 1024) {
            setFile(null);
            setError("File too large. Max 5 MB.");
            e.target.value = "";
            return;
        }
        setFile(f);
        onDetect?.(null);
    };

    const detect = async () => {
        if (busyRef.current) return;
        if (!file) {
            setError("Please choose an image first.");
            return;
        }
        setError(null);
        if (!detectFn) {
            setError("Soil classification is not configured.");
            return;
        }
        busyRef.current = true;
        setLoading(true);
        onDetecting?.(true);
        try {
            const res = await detectFn(file);
            onDetect?.(res);
        } catch (err) {
            setError(err?.message || "Detection failed. Try again.");
            onDetect?.(null);
        } finally {
            busyRef.current = false;
            setLoading(false);
            onDetecting?.(false);
        }
    };

    return (
        <GlassCard className="space-y-4">
            <div className="flex items-center gap-4">
                <div className="w-16 h-16 rounded-lg bg-white/6 flex items-center justify-center">
                    <IconUpload className="w-8 h-8 text-amber-300" />
                </div>
                <div className="flex-1">
                    <div className="text-sm font-medium">Upload soil image</div>
                    <div className="text-xs text-white/70 mt-1">Take a clear photo in daylight for best results.</div>
                </div>
            </div>

            <div className="flex min-w-0 flex-col gap-3 sm:flex-row sm:items-start">
                <input
                    ref={fileRef}
                    type="file"
                    accept={accept}
                    onChange={pickFile}
                    disabled={loading}
                    className="hidden"
                />

                <div
                    onClick={() => fileRef.current?.click()}
                    onKeyDown={(event) => {
                        if (event.key === "Enter" || event.key === " ") {
                            event.preventDefault();
                            fileRef.current?.click();
                        }
                    }}
                    aria-label="Choose a soil image"
                    role="button"
                    tabIndex={0}
                    aria-disabled={loading}
                    className="w-full min-w-0 cursor-pointer rounded-lg border border-white/8 bg-white/4 p-3 focus-visible:outline focus-visible:outline-2 focus-visible:outline-amber-300 sm:flex-1"
                >
                    <div className="text-sm min-w-0 break-all" title={file?.name || undefined}>{file ? file.name : "Click to choose or drag an image"}</div>
                    <div className="text-xs text-white/60 mt-1">Supported: JPG, PNG • Max 5MB</div>
                </div>

                <div className="flex w-full min-w-0 flex-col gap-2 sm:w-auto sm:flex-row sm:items-center">
                    <Button disabled={loading} onClick={() => fileRef.current?.click()} className="w-full bg-gradient-to-r from-blue-500 to-indigo-500 sm:w-auto">Choose Image</Button>
                    <Button onClick={detect} loading={loading} className="w-full sm:w-auto">
                        {loading ? <LoadingDots /> : error ? "Retry" : "Classify soil"}
                    </Button>
                </div>
            </div>

            {error && <div className="text-xs text-red-300" role="alert">{error}</div>}
        </GlassCard>
    );
}
