# KRISHI Soil AI

## Supplied model and data

The MobileNetV2 model bundle is stored at:

```text
model_artifacts/KRISHI_Soil_MobileNetV2_bundle/
  soil_classifier.keras
  class_labels.json
  evaluation.json
  dataset_manifest.json
```

`class_labels.json` is authoritative. Output indices are, in order: Black Soil, Cinder Soil, Laterite Soil, Peat Soil, Yellow Soil. The model version is `krishi-soil-mobilenetv2-v1`, input is 224×224 RGB, and the API resizes bilinearly and normalizes float32 values to `[0,1]`. The serialized model contains the MobileNetV2 scaling layer that maps `[0,1]` to `[-1,1]`. The API checks that layer, metadata, input shape, output shape, and class count before caching the model. It loads once per process and never trains during startup.

The manifest records the Roboflow Universe source `https://universe.roboflow.com/a-eckfh/soil-type-identification`, version v1, CC BY 4.0, and attribution: “Soil Type Identification v1, provided by a Roboflow user. Source: https://universe.roboflow.com/a-eckfh/soil-type-identification. Licence: CC BY 4.0. Creator name not specified in the README.” The bundle records 4,202 images, with train/valid/test counts 3,570/428/204. Individual labels have not been independently checked against soil ground truth.

## Evaluation status

The bundled report records validation accuracy **93.93%** and validation macro-F1 **93.39%**. The preliminary held-out test report records accuracy **94.12%**, macro precision **90.69%**, macro recall **94.37%**, and macro-F1 **92.32%** over 204 images. The report warns of perceptual near-duplicate candidates across splits. These scores may be optimistic and are not independently validated real-world accuracy. The model also does not measure pH, NPK, fertility, or reject non-soil images. Its returned softmax score is uncalibrated.

## Python environment and API

The model was saved with TensorFlow 2.21.0. The service requirements are aligned to TensorFlow 2.21; use a compatible 64-bit Python environment (Python 3.12 is suitable). The current machine's Python 3.14 environment has none of the required ML/API packages, so it cannot run the API without a separate compatible environment. TensorFlow's compatibility table lists 2.21 for Python 3.10–3.13. [Official TensorFlow version table](https://www.tensorflow.org/install/source#gpu).

From this directory, create the environment and install the declared requirements when package access is available:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Set the model paths and keep the release gate disabled until a human reviews the artifact and real inference:

```powershell
$env:SOIL_MODEL_PATH = (Resolve-Path "model_artifacts\KRISHI_Soil_MobileNetV2_bundle\soil_classifier.keras").Path
$env:SOIL_LABELS_PATH = (Resolve-Path "model_artifacts\KRISHI_Soil_MobileNetV2_bundle\class_labels.json").Path
$env:SOIL_ALLOWED_ORIGINS = "http://localhost:5173"
$env:SOIL_PORT = "5001"
$env:SOIL_MODEL_APPROVED = "false"
.\.venv\Scripts\python.exe -m irrigation_scheduler.app
```

The environment variables are `SOIL_MODEL_PATH`, `SOIL_LABELS_PATH`, `SOIL_ALLOWED_ORIGINS`, `SOIL_PORT`, and `SOIL_MODEL_APPROVED`. The app defaults to the supplied bundle paths and a disabled release gate. `GET /` is process health. `POST /predict` accepts multipart field `file`, validates JPEG/PNG/WEBP content up to 5 MB and 20 megapixels, and returns `prediction.soil_class`, `prediction.model_score`, and `score_interpretation: uncalibrated_softmax_score`. Disabled or unavailable model assets return 503 JSON. No chemistry values are returned.

## React integration

The Soil Detection page calls `classifySoilImage` in `KRISHI-SIT/src/api/soilApi.js`, which posts the actual selected file in multipart field `file` to `${VITE_SOIL_API_URL}/predict` (default `http://localhost:5001/predict`) with a 30-second timeout. The UI displays the returned class and uncalibrated model score, and shows API/network/timeout errors with a retry option. It does not call the soil mock or fall back to simulated output. Configure `VITE_SOIL_API_URL` in `KRISHI-SIT/.env` for the backend origin.

Start the frontend from `KRISHI-SIT`:

```powershell
npm run dev
```

There is no dedicated frontend test script. Run targeted lint and a production build with the project's installed dependencies:

```powershell
node_modules\.bin\eslint.cmd src/pages/SoilDetection.jsx src/components/soil/SoilUploader.jsx src/components/soil/SoilResultCard.jsx src/api/soilApi.js
npm run build
```

## Tests and remaining verification

Run Python API tests from this directory after installing the compatible requirements:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

Current API tests use a stub predictor and verify request validation and response errors; they do not prove model accuracy. Verify actual model loading and inference with the supplied `.keras` artifact before setting `SOIL_MODEL_APPROVED=true`. Keep the approval gate false until that real inference check and human review pass. The previous local run could not execute Python tests because TensorFlow, Pillow, NumPy, Flask, and Flask-Cors are unavailable in the installed environment.
# Local inference timing and frontend timeout

Inference reads the original upload bytes with TensorFlow's image decoder and
`tf.image.resize(..., method="bilinear")`, matching the notebook's image loader.
It then converts to float32 `[0,1]`; the model's embedded scaling layer applies
`2*x-1`. The API route and `predict_soil()` convenience function share this
predictor preprocessing path.

On the Windows CPU test machine, a fresh real-model predictor process measured
9.150 s to import TensorFlow and load the model, 1.644 s for its first
inference, then 0.130 s for the next inference. The API route's first held-out
image request took 12.512 s including image decoding and route handling. The
React client therefore uses a finite 120,000 ms timeout by default, configurable
with `VITE_SOIL_REQUEST_TIMEOUT_MS`; keep this generous enough for cold starts,
but do not disable it. The API logs image decode, prediction, and total request
timings without logging filenames or image contents. Restart the API after code
changes to enable those logs in the running process.
