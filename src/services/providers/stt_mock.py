from __future__ import annotations

from src.services.providers.base import STTProvider, TranscriptSegment


class MockSTTProvider(STTProvider):
    provider_name = "mock"

    async def transcribe(self, audio_data: bytes, mime_type: str) -> list[TranscriptSegment]:
        return [
            TranscriptSegment(
                segment_id="mock-seg-1",
                speaker="agent",
                start_ms=0,
                end_ms=5000,
                text=(
                    "Hello, thank you for joining the Poonawalla Fincorp onboarding call. "
                    "I will ask a few short questions to help us assess your loan eligibility."
                ),
                confidence=0.99,
                source_audio_uri="docs/demo_script.md",
            ),
            TranscriptSegment(
                segment_id="mock-seg-2",
                speaker="customer",
                start_ms=5000,
                end_ms=13000,
                text=(
                    "I consent to Poonawalla Fincorp collecting my audio, video, location, "
                    "and application details for loan onboarding, risk assessment, and offer generation."
                ),
                confidence=0.99,
                source_audio_uri="docs/demo_script.md",
            ),
            TranscriptSegment(
                segment_id="mock-seg-3",
                speaker="customer",
                start_ms=13000,
                end_ms=18000,
                text="I am salaried and I work at Infosys Limited.",
                confidence=0.96,
                source_audio_uri="docs/demo_script.md",
            ),
            TranscriptSegment(
                segment_id="mock-seg-4",
                speaker="customer",
                start_ms=18000,
                end_ms=23000,
                text="My monthly take-home income is 62,000 rupees.",
                confidence=0.97,
                source_audio_uri="docs/demo_script.md",
            ),
            TranscriptSegment(
                segment_id="mock-seg-5",
                speaker="customer",
                start_ms=23000,
                end_ms=29000,
                text="I need the loan for home improvement and furniture.",
                confidence=0.95,
                source_audio_uri="docs/demo_script.md",
            ),
            TranscriptSegment(
                segment_id="mock-seg-6",
                speaker="customer",
                start_ms=29000,
                end_ms=35000,
                text="Around 2.5 lakh rupees and twenty-four months would be comfortable.",
                confidence=0.94,
                source_audio_uri="docs/demo_script.md",
            ),
            TranscriptSegment(
                segment_id="mock-seg-7",
                speaker="customer",
                start_ms=35000,
                end_ms=39000,
                text="I am 29 years old.",
                confidence=0.95,
                source_audio_uri="docs/demo_script.md",
            ),
        ]
