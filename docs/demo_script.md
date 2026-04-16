# Demo Script: AI-Guided Video Call Onboarding

## Purpose
This is the guided interview for the happy-path demo. The AI agent uses short prompts, waits for a clear answer, and every important response maps to both transcript evidence and a structured field.

## Assumptions
- The customer joined through a valid campaign link.
- Geo-location permission is prompted by the frontend near the opening step.
- Age confirmation is only asked when CV confidence is low or the estimated age is close to a policy boundary.

## Guided Flow

| Step | AI agent prompt | Expected customer response example | System action triggered |
|---|---|---|---|
| 1. Welcome | "Hello, thank you for joining the Poonawalla Fincorp onboarding call. I will ask a few short questions to help us assess your loan eligibility and generate suitable offers." | "Sure." | `audit_event.session_joined`; transcript capture begins. |
| 2. Recording notice | "This session may be recorded for onboarding, audit, and fraud-prevention purposes. Your audio, video, location permission status, and device metadata will be used only for this application flow." | "Okay." | `audit_event.recording_started`; metadata capture stays active. |
| 3. Explicit consent capture | "To continue, please say the following clearly: 'I consent to Poonawalla Fincorp collecting my audio, video, location, and application details for loan onboarding, risk assessment, and offer generation.'" | "I consent to Poonawalla Fincorp collecting my audio, video, location, and application details for loan onboarding, risk assessment, and offer generation." | STT marks this segment as consent evidence; `customer_application.consent_status = granted`; `consent_text` and `consent_timestamp` are stored; `extracted_signal.signal_type = consent`; `audit_event.consent_captured`. |
| 4. Employment type | "Please tell me your current employment type. Are you salaried, self-employed, running a business, or something else?" | "I am salaried." | STT extraction to `customer_application.employment_type`; `extracted_signal.signal_type = employment`. |
| 5. Employer name | "What is the name of your employer or business?" | "I work at Infosys Limited." | STT extraction to `customer_application.employer_name`; employer evidence is attached to the employment signal. |
| 6. Income declaration | "What is your approximate monthly income in rupees? Please mention your take-home salary or average business income." | "My monthly take-home income is 62,000 rupees." | STT parses `customer_application.monthly_income_declared`; `extracted_signal.signal_type = income`; low-confidence parsing becomes a later review flag. |
| 7. Loan purpose | "What do you need this loan for today?" | "I need the loan for home improvement and furniture." | STT extracts `customer_application.loan_purpose`; `extracted_signal.signal_type = purpose`; LLM later normalizes the purpose category. |
| 8. Optional amount preference | "If you already know it, what loan amount are you looking for?" | "Around 2.5 lakh rupees." | STT parses `customer_application.requested_amount`; used as an offer preference, not a hard decision input. |
| 9. Optional tenure preference | "Do you have a preferred repayment period, such as 12, 24, or 36 months?" | "Twenty-four months would be comfortable." | STT parses `customer_application.requested_tenure_months`; stored as offer preference. |
| 10. Conditional age confirmation | "For validation, please tell me your completed age in years." | "I am 29 years old." | Asked only if CV confidence is below threshold, the estimated age is near policy limits, or a mismatch is suspected. STT stores `customer_application.declared_age`; `extracted_signal.signal_type = declared_age`. |
| 11. Closing | "Thank you. I have captured your details. We will now process your application, run policy and risk checks, and prepare eligible offer options if you qualify." | "Okay, thank you." | `audit_event.transcript_completed` after finalization; extraction and assessment pipeline can start. |
| 12. Next steps | "You will see the result on the next screen. If anything needs review, we may ask for a quick manual verification. Otherwise, your eligible offer range will be shown shortly." | "Understood." | `audit_event.application_extracted` after extraction; `/assessment/run` can be triggered. |

## Branching Notes

### If the customer does not provide explicit consent
- AI agent prompt: "I cannot continue without your verbal consent. Would you like me to repeat the consent statement?"
- Expected response example: "No, I do not want to continue."
- System action: `customer_application.consent_status = declined`; `audit_event.consent_declined`; assessment must not run.

### If employment is vague
- AI agent prompt: "Just to confirm, should I mark you as salaried, self-employed, or business owner?"
- Expected response example: "Please mark me as self-employed."
- System action: update normalized employment field while preserving the raw transcript.

### If income is given as a range
- AI agent prompt: "For this application, please state one approximate monthly income figure in rupees."
- Expected response example: "Please take it as 55,000 rupees."
- System action: store the single parsed value and keep the original transcript segment as evidence.

### If age confirmation is not needed
- Skip step 10.
- CV estimate remains stored as a soft validation signal only.

## Demo Notes
- The customer must speak the consent sentence out loud. Checkbox-only consent is not enough for this prototype.
- The AI agent does not approve or reject the loan during the call. It only captures evidence and hands the case to deterministic assessment.
