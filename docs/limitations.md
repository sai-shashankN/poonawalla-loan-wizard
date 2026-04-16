# Known Limitations

## Security hardening

- The prototype does not implement full authentication and authorization for internal operator access.
- Secrets are environment-variable based and do not use a production secret manager.
- Transport and storage controls are hackathon-grade, not formally hardened for regulated workloads.

## KYC integration gaps

- There is no live CKYC, PAN, Aadhaar, OCR, liveness, or document verification integration.
- CV age estimation is only a soft signal and cannot serve as identity proof.
- Bureau data is synthetic rather than sourced from a live bureau connector.

## Data retention and PII handling

- Artifact storage uses local filesystem URIs instead of encrypted object storage with retention workflows.
- Transcript and consent data are stored for demo traceability, but production retention and deletion policies are not enforced.
- Field-level masking, tokenization, and data-subject-right workflows are not implemented.

## Scalability testing

- The backend currently targets a single-node SQLite deployment.
- No formal concurrency, soak, or latency benchmarking has been run against judge-scale or production-scale traffic.
- Background job orchestration is lightweight and not backed by a queue or worker system.

## Observability and monitoring

- Logging is present, but there is no production monitoring stack, alerting, or distributed tracing.
- `/health` is a simple readiness/status endpoint rather than a full operational health suite.
- Metrics are dashboard-friendly but not exported to Prometheus or a managed observability system.

## Rate limiting

- The API does not yet enforce per-IP, per-token, or per-session rate limits.
- Abuse controls such as bot detection and WAF integration are outside the prototype scope.

## Authentication and authorization beyond token validation

- Secure link tokens gate customer entry, but there is no complete admin/operator identity model.
- Reviewer actions are not protected by role-based access control.
- Multi-tenant or campaign-level access boundaries are not enforced.

## Why these gaps are acceptable for the hackathon build

- The prototype focuses on proving the end-to-end flow, deterministic decisioning posture, and explainability.
- The current structure deliberately keeps migration paths open for Postgres, object storage, KYC providers, and stronger controls after the hackathon.
