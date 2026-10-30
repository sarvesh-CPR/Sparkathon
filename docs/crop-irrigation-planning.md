# Crop recommendation and irrigation planning

## Crop recommendation contract

Start the existing Flask crop service from `crop_project1/crop_project/soil_api` with `python main.py` (default `http://127.0.0.1:5000`). It loads the existing `crop_project1/crop_project/model.pkl`; the application does not retrain or substitute a rules engine. `POST /predict` requires JSON values in the training order `N`, `P`, `K`, `temperature`, `humidity`, `ph`, `rainfall`. The CSV records numeric values but does not establish measurement units, source, or collection protocol; the UI therefore marks units as undocumented. No missing model feature is filled with a default. Scores are uncalibrated Random Forest vote shares, not crop suitability or probabilities of success. The API now returns a separate contextual assessment that explicitly abstains (`not_assessed`) because no locally applicable crop-requirement rules are configured.

`soilType` and `landSizeAcres` are accepted as context. The existing model was trained on the seven numeric columns only; image-classified soil type and land area therefore do not change its crop rankings. A soil image class is not a laboratory chemistry result. For frontend configuration, set `VITE_CROP_AI_API_URL=http://localhost:5000`; `VITE_SOIL_API_URL` remains the existing port 5001 service.

Install the crop service requirements with `python -m pip install -r requirements.txt` in its own environment. Run input/API tests from that directory with `python -m unittest test_main.py`.

## Soil-to-crop-to-irrigation flow

On the Smart Farming Soil tab, classify an image with the real soil API, then select **Use soil class for crop planning**. The class is kept in browser session storage and prefills the editable soil context in Crop Recommendation. No N/P/K/pH values are derived from the photo. After valid model measurements are submitted, choose **Plan irrigation** on a recommendation; crop name, soil context, optional area and measurements are carried to the scheduler.

## Irrigation schedule contract

The existing port 5001 soil Flask service also exposes `POST /irrigation/schedule`. From `soil_recomendation_using_images`, start the existing service with `python -m irrigation_scheduler.app`; preserve its configured model paths, CORS origin and `SOIL_MODEL_APPROVED` setting so `/predict` remains available. Required request fields are `crop` (`rice` or `maize` currently), ISO `planting_date`, positive `area_acres`; Rice additionally requires a `duration_category` (`short`, `medium`, `long`). `horizon` is `full_season` or `next_7_days`. The JSON response includes stage day/date ranges and the complete schedule for that horizon. The next-seven-days endpoint filters planned stage check dates against the current date; it is not a repetitive seven-day irrigation template.

Rice duration groups (105/135/150 days) and stage-critical timings are based on Tamil Nadu Agricultural University (TNAU) Paddy ICT-AAS guidance, which lists short, medium and long rice stages. Maize stages and the 95-day reference cycle use the TNAU Agriculture guide's phase ranges (establishment days 1–14, vegetative 15–39, flowering 40–65, maturity 66–95). These are regional reference schedules, not universal crop facts; cultivar, sowing/transplanting method, season, temperature and local recommendations change timing. Other crops are rejected until validated crop/variety data is supplied.

Sources:

- TNAU, Paddy phenological stages and critical-day tables: <https://agritech.tnau.ac.in/govt_schemes_services/aas/paddy.html>
- TNAU, Maize water management and phase guide: <https://agritech.tnau.ac.in/pdf/AGRICULTURE.pdf>
- FAO Irrigation and Drainage Paper 56, crop stages and crop-coefficient method: <https://www.fao.org/4/x0490e/x0490e0a.htm>
- FAO crop water needs vary with climate, crop and growth stage: <https://www.fao.org/4/s2022e/s2022e02.htm>

References checked 24 October 2026. The repository CSV itself does not record dataset source, region, or measurement protocol; its model predictions should be treated as preliminary.

## Water and weather limitations

The scheduler currently emits stage-based **field-check decisions**, not a fixed amount or observed irrigation event. It leaves net depth, gross depth and field volume null because it does not have reference evapotranspiration, effective rainfall, root-zone available water, crop coefficient implementation, or verified system efficiency. Shared helpers are tested for unit conversions: 1 mm over 1 m² equals 1 litre; one acre is 4,046.8564224 m²; gross depth = net depth / explicitly supplied efficiency. The helpers are not used to claim an application volume without defensible inputs.

The separate short-term view may request seven daily precipitation totals from Open-Meteo when latitude/longitude are supplied. It shows retrieval time and provider. Rain forecast on a planned check changes the wording to recheck soil moisture after rain; it does not automatically cancel irrigation. Missing, stale or failed forecast is explicitly reported, and the plan does not invent future weather. Long-range season entries are planned estimates only. Historical irrigation observations are not stored by this feature.

For actual field recommendations and water volumes, supply region/cultivar-specific crop calendars, locally validated growth-stage timings, FAO-56 ET0 or equivalent weather station data, effective rainfall and soil water capacity/root depth, irrigation system type and measured efficiency, and current soil moisture/last irrigation records. The classifier's visual soil label cannot replace any of these measurements.

## Tests

- Irrigation planning: from the repository root, `python -m unittest discover -s soil_recomendation_using_images/tests -p test_crop_schedule.py`.
- Crop API: from `crop_project1/crop_project/soil_api`, `python -m unittest test_main.py`.
- UI: from `KRISHI-SIT`, `npx eslint src/pages/CropRecommend.jsx src/pages/IrrigationSchedule.jsx src/pages/SoilDetection.jsx src/components/crop/CropForm.jsx src/components/crop/CropResultCard.jsx src/components/soil/SoilResultCard.jsx src/api/cropApi.js src/api/irrigationApi.js src/pages/SmartFarming.jsx`; build with `npm run build`.
