# Decision Flow

```mermaid
flowchart TD
    A[Application + Signals Ready] --> B{Consent granted?}
    B -- No --> X[Ineligible]
    B -- Yes --> C{Age within policy bounds?}
    C -- No --> X
    C -- Yes --> D{Income above floor?}
    D -- No --> X
    D -- Yes --> E{Purpose supported?}
    E -- No --> X
    E -- Yes --> F{Historical default or bureau below minimum?}
    F -- Yes --> X
    F -- No --> G{Manual review triggers?}
    G -- Yes --> M[Manual Review]
    G -- No --> H{Thin-file or new-to-credit?}
    H -- Yes --> Y[Conditionally Eligible]
    H -- No --> I{Very high composite risk?}
    I -- Yes --> M
    I -- No --> Z[Eligible]

    G -.-> G1[Examples:\nAge mismatch\nLow STT confidence\nLLM red flag\nGeo signal gap\nMulti-signal fraud correlation]
    X -.-> X1[Hard stops:\nConsent missing\nAge out of bounds\nIncome below floor\nUnsupported purpose\nHistorical default\nBureau score under minimum]
    Y -.-> Y1[Constrained amount / tenure\nReduced pricing flexibility]
    Z -.-> Z1[Standard policy offer generation]
```

## Status Meanings

- `eligible`: clean deterministic pass with standard offer generation.
- `conditionally_eligible`: applicant passes hard rules but receives tighter amount or tenure constraints.
- `manual_review`: no hard rejection, but evidence quality or fraud/compliance signals require human review.
- `ineligible`: at least one hard stop rule blocks automated continuation.
