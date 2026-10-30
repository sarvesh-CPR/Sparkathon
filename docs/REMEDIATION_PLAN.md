# Morpheus / Krishi Remediation Plan

## Discovered architecture

- `KRISHI-SIT`: React/Vite frontend.
- Go services: `auth`, `cart`, `payment-service`, `crops`, `vegetable-service`,
  `fruits`, `pulses`, `farmer-essentials`, `coldstorage`, `godowns`, and
  `rentals-service`.
- Python services: `soil_recomendation_using_images` and
  `crop_project1\crop_project\soil_api`.
- MongoDB is used by the authentication and cart services.
- Stripe Checkout is used by `payment-service`.

## Baseline findings

- Go modules compile, but services contain no automated tests.
- The frontend build is available, while lint has unused-variable failures.
- Checkout trusted prices and titles supplied by the browser.
- Stripe session verification was unauthenticated and did not verify ownership
  or payment status.
- JWT validation was duplicated and did not consistently enforce the signing
  algorithm.
- Authentication CORS was permissive.
- The image prediction service used the uploaded filename directly, retained
  uploads, and enabled Flask debug mode.
- Frontend service URLs and payment success behavior were hard-coded.
- There was no shared API contract, CI workflow, local orchestration, or
  service health/readiness convention.

## Implementation phases

### Phase 1: security boundaries

- Make checkout prices authoritative on the server.
- Authenticate and authorize Stripe session verification.
- Enforce JWT signing algorithms and claims.
- Validate input and handle persistence/signing errors.
- Secure uploads and disable production debug behavior.
- Restrict CORS and administrative seed operations.
- Ensure environment files and credentials are not committed.

### Phase 2: reliability

- Add MongoDB indexes and atomic cart updates.
- Add pagination and query limits to catalog APIs.
- Add HTTP timeouts, graceful shutdown, health/readiness endpoints, and
  structured errors.
- Centralize configuration and remove frontend hard-coded URLs.

### Phase 3: maintainability and delivery

- Add shared authentication/configuration helpers.
- Add unit, integration, and end-to-end tests.
- Add OpenAPI contracts, Docker Compose, CI, dependency scanning, and secret
  scanning.
- Document deployment, environment variables, payment lifecycle, and data
  ownership.

## Acceptance criteria

1. A client cannot lower or replace the price used for a Stripe checkout.
2. Session verification requires a valid token and returns only an owned,
   paid session.
3. Invalid JWT algorithms, malformed requests, and missing configuration fail
   explicitly.
4. Uploaded files cannot control filesystem paths and are removed after use.
5. Frontend builds and lint passes for all touched files.
6. Targeted Go, Python, and frontend validation commands are recorded with
   actual results.
