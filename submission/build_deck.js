const pptxgen = require("pptxgenjs");

// ── Color palette (Poonawalla-inspired deep blue + teal accent) ──
const C = {
  darkBg:    "0A1F44",
  medBg:     "122B5C",
  lightBg:   "F4F7FB",
  white:     "FFFFFF",
  teal:      "00A3E0",
  tealDark:  "007BB5",
  accent:    "00D4AA",
  gold:      "F5A623",
  orange:    "D68820",
  red:       "C23A3A",
  textDark:  "1A2A40",
  textMuted: "5A6A7E",
  textLight: "B8C4D4",
  cardBg:    "162D56",
  cardBorder:"1E3A6C",
};

const mkCardShadow = () => ({ type: "outer", blur: 6, offset: 2, angle: 135, color: "000000", opacity: 0.15 });

// Icon-circle helper: small circle with a single letter/emoji
function addIconCircle(slide, pres, x, y, letter, bgColor) {
  slide.addShape(pres.shapes.OVAL, { x, y, w: 0.38, h: 0.38, fill: { color: bgColor } });
  slide.addText(letter, { x, y, w: 0.38, h: 0.38, fontSize: 14, fontFace: "Calibri", color: C.white, align: "center", valign: "middle", margin: 0 });
}

async function main() {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_16x9";
  pres.author = "Solo Submission";
  pres.title = "Agentic AI Video Call-Based Loan Onboarding";

  // ────────────────────────────────────────────────────────────
  // SLIDE 1: Title
  // ────────────────────────────────────────────────────────────
  {
    const s = pres.addSlide();
    s.background = { color: C.darkBg };
    s.addShape(pres.shapes.RECTANGLE, { x: 0, y: 0, w: 10, h: 0.06, fill: { color: C.teal } });
    s.addText("Agentic AI Video Call-Based\nLoan Onboarding", {
      x: 0.8, y: 1.0, w: 8.4, h: 2.0,
      fontSize: 38, fontFace: "Calibri", bold: true, color: C.white,
      lineSpacingMultiple: 1.1, align: "left", margin: 0,
    });
    s.addText("TenzorX x Poonawalla Fincorp Hackathon  |  PS3", {
      x: 0.8, y: 3.1, w: 8, h: 0.5,
      fontSize: 16, fontFace: "Calibri", color: C.teal, margin: 0,
    });
    s.addShape(pres.shapes.RECTANGLE, { x: 0.8, y: 3.9, w: 2.0, h: 0.42, fill: { color: C.cardBg } });
    s.addText("SOLO SUBMISSION", {
      x: 0.8, y: 3.9, w: 2.0, h: 0.42,
      fontSize: 12, fontFace: "Calibri", bold: true, color: C.teal,
      align: "center", valign: "middle", charSpacing: 3, margin: 0,
    });
    s.addShape(pres.shapes.RECTANGLE, { x: 0, y: 5.325, w: 10, h: 0.3, fill: { color: C.medBg } });
    s.addText("Idea & Execution Plan  |  April 2026", {
      x: 0.8, y: 5.325, w: 8.4, h: 0.3,
      fontSize: 10, fontFace: "Calibri", color: C.textLight, align: "left", valign: "middle", margin: 0,
    });
  }

  // ────────────────────────────────────────────────────────────
  // SLIDE 2: Problem Statement
  // ────────────────────────────────────────────────────────────
  {
    const s = pres.addSlide();
    s.background = { color: C.lightBg };
    s.addShape(pres.shapes.RECTANGLE, { x: 0, y: 0, w: 10, h: 0.06, fill: { color: C.teal } });
    s.addText("THE PROBLEM", {
      x: 0.7, y: 0.35, w: 8, h: 0.5,
      fontSize: 12, fontFace: "Calibri", bold: true, color: C.teal, charSpacing: 4, margin: 0,
    });
    s.addText("Digital Loan Onboarding is Broken", {
      x: 0.7, y: 0.8, w: 8, h: 0.6,
      fontSize: 28, fontFace: "Calibri", bold: true, color: C.textDark, margin: 0,
    });

    const problems = [
      ["60%+ Drop-Off", "Form-heavy flows lose applicants\nmid-journey. High abandonment\nwithout any evidence captured."],
      ["Weak Self-Declared Data", "Typed fields are easy to fake.\nNo real-time validation of\nincome, age, or intent."],
      ["Compliance Gaps", "Checkbox consent lacks an\nevidence trail. Auditing becomes\npainful retroactively."],
    ];
    const cardW = 2.7, cardH = 2.4, startX = 0.7, gap = 0.3;
    for (let i = 0; i < 3; i++) {
      const cx = startX + i * (cardW + gap);
      s.addShape(pres.shapes.RECTANGLE, {
        x: cx, y: 1.7, w: cardW, h: cardH,
        fill: { color: C.white }, shadow: mkCardShadow(),
      });
      s.addShape(pres.shapes.RECTANGLE, { x: cx, y: 1.7, w: cardW, h: 0.06, fill: { color: C.red } });
      s.addText(problems[i][0], {
        x: cx + 0.2, y: 1.95, w: cardW - 0.4, h: 0.45,
        fontSize: 15, fontFace: "Calibri", bold: true, color: C.textDark, margin: 0,
      });
      s.addText(problems[i][1], {
        x: cx + 0.2, y: 2.45, w: cardW - 0.4, h: 1.4,
        fontSize: 12, fontFace: "Calibri", color: C.textMuted, margin: 0,
      });
    }

    s.addShape(pres.shapes.RECTANGLE, { x: 0.7, y: 4.4, w: 8.6, h: 0.7, fill: { color: C.darkBg } });
    s.addText("PS3 calls for a secure, AI-powered video onboarding system that captures real evidence, validates in real time, and produces explainable decisions.", {
      x: 1.0, y: 4.4, w: 8.0, h: 0.7,
      fontSize: 12, fontFace: "Calibri", color: C.white, valign: "middle", margin: 0,
    });
  }

  // ────────────────────────────────────────────────────────────
  // SLIDE 3: Solution Overview
  // ────────────────────────────────────────────────────────────
  {
    const s = pres.addSlide();
    s.background = { color: C.darkBg };
    s.addShape(pres.shapes.RECTANGLE, { x: 0, y: 0, w: 10, h: 0.06, fill: { color: C.teal } });
    s.addText("OUR SOLUTION", {
      x: 0.7, y: 0.35, w: 8, h: 0.4,
      fontSize: 12, fontFace: "Calibri", bold: true, color: C.teal, charSpacing: 4, margin: 0,
    });
    s.addText("Video Call as the Primary Evidence Source", {
      x: 0.7, y: 0.75, w: 8.5, h: 0.6,
      fontSize: 26, fontFace: "Calibri", bold: true, color: C.white, margin: 0,
    });

    const pillars = [
      ["\u{1F3AC}", "One-Session\nOnboarding",  "Link \u2192 auto-filled form\n\u2192 decision, all in one\ndigital flow"],
      ["\u{1F50D}", "Real Evidence\nCapture",    "Audio, video, geo, device,\nIP, alternate-data \u2014 not\njust typed form fields"],
      ["\u{1F9E0}", "ML + Deterministic\nScoring",   "Risk & propensity ML\nmodels inform; rule engine\nstill decides eligibility"],
      ["\u{1F512}", "Audit-Ready\nCompliance",   "Every step persisted with\ntimestamp, evidence ref,\nand checksum"],
    ];
    const pW = 2.0, pH = 2.6, pStartX = 0.5, pGap = 0.2;
    for (let i = 0; i < 4; i++) {
      const px = pStartX + i * (pW + pGap);
      s.addShape(pres.shapes.RECTANGLE, { x: px, y: 1.65, w: pW, h: pH, fill: { color: C.cardBg } });
      s.addShape(pres.shapes.OVAL, { x: px + 0.7, y: 1.85, w: 0.55, h: 0.55, fill: { color: C.tealDark } });
      s.addText(pillars[i][0], { x: px + 0.7, y: 1.85, w: 0.55, h: 0.55, fontSize: 18, align: "center", valign: "middle", margin: 0 });
      s.addText(pillars[i][1], {
        x: px + 0.15, y: 2.55, w: pW - 0.3, h: 0.55,
        fontSize: 13, fontFace: "Calibri", bold: true, color: C.white, align: "center", margin: 0,
      });
      s.addText(pillars[i][2], {
        x: px + 0.15, y: 3.15, w: pW - 0.3, h: 1.0,
        fontSize: 11, fontFace: "Calibri", color: C.textLight, align: "center", margin: 0,
      });
    }

    s.addText("Key design choice: The LLM normalizes and flags \u2014 it never approves. Final decisions are deterministic, explainable, and testable.", {
      x: 0.7, y: 4.6, w: 8.6, h: 0.6,
      fontSize: 12, fontFace: "Calibri", italic: true, color: C.accent, margin: 0,
    });
  }

  // ────────────────────────────────────────────────────────────
  // SLIDE 4: End-to-End Flow
  // ────────────────────────────────────────────────────────────
  {
    const s = pres.addSlide();
    s.background = { color: C.lightBg };
    s.addShape(pres.shapes.RECTANGLE, { x: 0, y: 0, w: 10, h: 0.06, fill: { color: C.teal } });
    s.addText("END-TO-END FLOW", {
      x: 0.7, y: 0.3, w: 8, h: 0.4,
      fontSize: 12, fontFace: "Calibri", bold: true, color: C.teal, charSpacing: 4, margin: 0,
    });
    s.addText("13-Step Journey from Campaign Link to Signed Form", {
      x: 0.7, y: 0.7, w: 9, h: 0.5,
      fontSize: 24, fontFace: "Calibri", bold: true, color: C.textDark, margin: 0,
    });

    const steps = [
      ["01", "Campaign link generated + emailed via Resend"],
      ["02", "Customer opens secure link, starts session"],
      ["03", "Browser captures geo, IP, device, network"],
      ["04", "Verbal consent (versioned prompt + checksum)"],
      ["05", "Audio + video recorded and persisted"],
      ["06", "STT transcript into timestamped segments"],
      ["07", "CV age estimation adds validation signal"],
      ["08", "LLM normalizes persona + red flags"],
      ["09", "Bureau adapter (provided / fixture / synthetic)"],
      ["10", "ML risk + propensity score alongside rules"],
      ["11", "Offers generated when policy allows"],
      ["12", "Auto-filled form: editable + evidence panel"],
      ["13", "Confirm, submit, download PDF / email copy"],
    ];
    for (let i = 0; i < steps.length; i++) {
      const col = i < 7 ? 0 : 1;
      const row = i < 7 ? i : i - 7;
      const sx = 0.7 + col * 4.5;
      const sy = 1.4 + row * (0.34 + 0.06);
      s.addShape(pres.shapes.OVAL, { x: sx, y: sy, w: 0.32, h: 0.32, fill: { color: C.teal } });
      s.addText(steps[i][0], {
        x: sx, y: sy, w: 0.32, h: 0.32,
        fontSize: 10, fontFace: "Calibri", bold: true, color: C.white, align: "center", valign: "middle", margin: 0,
      });
      s.addText(steps[i][1], {
        x: sx + 0.42, y: sy, w: 3.8, h: 0.32,
        fontSize: 12, fontFace: "Calibri", color: C.textDark, valign: "middle", margin: 0,
      });
    }

    s.addShape(pres.shapes.RECTANGLE, { x: 0.7, y: 4.55, w: 8.6, h: 0.6, fill: { color: C.darkBg } });
    s.addText("Full journey completes in one session \u2014 no page reloads, no form switches, no document uploads", {
      x: 1.0, y: 4.55, w: 8.0, h: 0.6,
      fontSize: 13, fontFace: "Calibri", bold: true, color: C.white, valign: "middle", margin: 0,
    });
  }

  // ────────────────────────────────────────────────────────────
  // SLIDE 5: Technical Architecture
  // ────────────────────────────────────────────────────────────
  {
    const s = pres.addSlide();
    s.background = { color: C.darkBg };
    s.addShape(pres.shapes.RECTANGLE, { x: 0, y: 0, w: 10, h: 0.06, fill: { color: C.teal } });
    s.addText("TECHNICAL ARCHITECTURE", {
      x: 0.7, y: 0.3, w: 8, h: 0.4,
      fontSize: 12, fontFace: "Calibri", bold: true, color: C.teal, charSpacing: 4, margin: 0,
    });
    s.addText("Modular Provider Abstraction Layer", {
      x: 0.7, y: 0.7, w: 9, h: 0.5,
      fontSize: 24, fontFace: "Calibri", bold: true, color: C.white, margin: 0,
    });

    const layers = [
      { label: "Browser\nDashboard", x: 0.3, w: 1.4, color: C.tealDark },
      { label: "FastAPI\nRoutes", x: 2.0, w: 1.4, color: C.medBg },
      { label: "Service\nLayer", x: 3.7, w: 1.4, color: C.medBg },
      { label: "Provider\nAbstraction", x: 5.4, w: 1.5, color: C.cardBg },
    ];
    for (const l of layers) {
      s.addShape(pres.shapes.RECTANGLE, {
        x: l.x, y: 1.55, w: l.w, h: 0.9,
        fill: { color: l.color }, line: { color: C.cardBorder, width: 1 },
      });
      s.addText(l.label, {
        x: l.x, y: 1.55, w: l.w, h: 0.9,
        fontSize: 11, fontFace: "Calibri", bold: true, color: C.white, align: "center", valign: "middle", margin: 0,
      });
    }
    for (const ax of [1.7, 3.4, 5.1]) {
      s.addText("\u2192", { x: ax, y: 1.55, w: 0.3, h: 0.9, fontSize: 20, color: C.teal, align: "center", valign: "middle", margin: 0 });
    }

    // External services boxes
    const extBoxes = [
      { label: "Daily.co", x: 7.3, y: 1.45 },
      { label: "Deepgram / Google STT", x: 7.3, y: 1.95 },
      { label: "Rekognition / Google Vision", x: 7.3, y: 2.45 },
      { label: "Claude / Gemini", x: 7.3, y: 2.95 },
      { label: "Mock Providers", x: 7.3, y: 3.45 },
    ];
    for (const eb of extBoxes) {
      s.addShape(pres.shapes.RECTANGLE, { x: eb.x, y: eb.y, w: 2.4, h: 0.42, fill: { color: C.cardBg }, line: { color: C.cardBorder, width: 0.5 } });
      s.addText(eb.label, { x: eb.x, y: eb.y, w: 2.4, h: 0.42, fontSize: 10, fontFace: "Calibri", color: C.textLight, align: "center", valign: "middle", margin: 0 });
    }
    // Arrow from Provider Abstraction to externals
    s.addText("\u2192", { x: 6.9, y: 1.55, w: 0.4, h: 0.9, fontSize: 20, color: C.teal, align: "center", valign: "middle", margin: 0 });

    // Provider table
    const provTable = [
      [
        { text: "Capability", options: { fill: { color: C.teal }, color: C.white, bold: true, fontSize: 11, fontFace: "Calibri" } },
        { text: "Mock (default)", options: { fill: { color: C.teal }, color: C.white, bold: true, fontSize: 11, fontFace: "Calibri" } },
        { text: "AWS / Anthropic", options: { fill: { color: C.teal }, color: C.white, bold: true, fontSize: 11, fontFace: "Calibri" } },
        { text: "GCP", options: { fill: { color: C.teal }, color: C.white, bold: true, fontSize: 11, fontFace: "Calibri" } },
      ],
      ["STT", "MockSTTProvider", "Deepgram / Whisper", "Google Speech-to-Text"],
      ["CV (Age)", "MockCVProvider", "AWS Rekognition", "Google Vision + Vertex AI Gemini"],
      ["LLM", "MockLLMProvider", "Anthropic Claude", "Vertex AI Gemini"],
      ["Video", "MockVideoProvider", "Daily.co", "\u2014"],
    ];
    s.addTable(provTable, {
      x: 0.5, y: 4.05, w: 9.0,
      colW: [1.2, 2.0, 2.6, 3.2],
      border: { pt: 0.5, color: C.cardBorder },
      fontSize: 11, fontFace: "Calibri", color: C.textLight,
      rowH: [0.28, 0.25, 0.25, 0.25, 0.25],
      fill: { color: C.cardBg },
    });
  }

  // ────────────────────────────────────────────────────────────
  // SLIDE 6: GCP Integration
  // ────────────────────────────────────────────────────────────
  {
    const s = pres.addSlide();
    s.background = { color: C.lightBg };
    s.addShape(pres.shapes.RECTANGLE, { x: 0, y: 0, w: 10, h: 0.06, fill: { color: C.teal } });
    s.addText("GCP INTEGRATION", {
      x: 0.7, y: 0.3, w: 8, h: 0.4,
      fontSize: 12, fontFace: "Calibri", bold: true, color: C.teal, charSpacing: 4, margin: 0,
    });
    s.addText("Three Google Cloud Services, One Provider Layer", {
      x: 0.7, y: 0.7, w: 9, h: 0.5,
      fontSize: 24, fontFace: "Calibri", bold: true, color: C.textDark, margin: 0,
    });

    const gcpCards = [
      { title: "Speech-to-Text", desc: "Indic language support\n(en-IN + hi-IN)\nWord-level confidence\nAuto-punctuation", file: "stt_google.py" },
      { title: "Vision API + Gemini", desc: "Vision: face detection\nGemini multimodal: age\nestimation (Vision lacks\nnative age output)", file: "cv_google.py" },
      { title: "Vertex AI Gemini", desc: "Transcript normalization\nPersona classification\nJSON-structured output\nSame schema as Claude", file: "llm_gemini.py" },
    ];
    const gcW = 2.7, gcH = 2.7, gcX = 0.7, gcGap = 0.3;
    for (let i = 0; i < 3; i++) {
      const gx = gcX + i * (gcW + gcGap);
      s.addShape(pres.shapes.RECTANGLE, { x: gx, y: 1.5, w: gcW, h: gcH, fill: { color: C.white }, shadow: mkCardShadow() });
      s.addShape(pres.shapes.RECTANGLE, { x: gx, y: 1.5, w: gcW, h: 0.06, fill: { color: C.teal } });
      s.addText(gcpCards[i].title, {
        x: gx + 0.2, y: 1.75, w: gcW - 0.4, h: 0.45,
        fontSize: 15, fontFace: "Calibri", bold: true, color: C.textDark, margin: 0,
      });
      s.addText(gcpCards[i].desc, {
        x: gx + 0.2, y: 2.25, w: gcW - 0.4, h: 1.4,
        fontSize: 12, fontFace: "Calibri", color: C.textMuted, margin: 0,
      });
      s.addText(gcpCards[i].file, {
        x: gx + 0.2, y: 3.75, w: gcW - 0.4, h: 0.3,
        fontSize: 10, fontFace: "Consolas", color: C.teal, margin: 0,
      });
    }

    s.addShape(pres.shapes.RECTANGLE, { x: 0.7, y: 4.5, w: 8.6, h: 0.65, fill: { color: C.darkBg } });
    s.addText("SDK: google-genai (unified client)  |  Vertex AI mode  |  Region: asia-south1  |  Mock fallback on missing creds", {
      x: 1.0, y: 4.5, w: 8.0, h: 0.65,
      fontSize: 12, fontFace: "Calibri", color: C.white, valign: "middle", margin: 0,
    });
  }

  // ────────────────────────────────────────────────────────────
  // SLIDE 7: Decision Engine
  // ────────────────────────────────────────────────────────────
  {
    const s = pres.addSlide();
    s.background = { color: C.darkBg };
    s.addShape(pres.shapes.RECTANGLE, { x: 0, y: 0, w: 10, h: 0.06, fill: { color: C.teal } });
    s.addText("DECISION ENGINE", {
      x: 0.7, y: 0.3, w: 8, h: 0.4,
      fontSize: 12, fontFace: "Calibri", bold: true, color: C.teal, charSpacing: 4, margin: 0,
    });
    s.addText("13 Deterministic Rules + ML-Informed Scoring", {
      x: 0.7, y: 0.7, w: 9, h: 0.5,
      fontSize: 24, fontFace: "Calibri", bold: true, color: C.white, margin: 0,
    });

    const priorities = [
      { label: "HARD STOP",       color: C.red,    desc: "Consent, age bounds, income floor, purpose, defaults" },
      { label: "MANUAL REVIEW",   color: C.orange, desc: "Age mismatch, low confidence, LLM red flags, multi-signal, very high risk" },
      { label: "CONDITIONAL",     color: C.gold,   desc: "Thin-file / new-to-credit \u2192 constrained offers" },
      { label: "ELIGIBLE",        color: C.accent, desc: "All rules pass \u2192 standard offer generation" },
    ];
    for (let i = 0; i < 4; i++) {
      const py = 1.5 + i * 0.85;
      s.addShape(pres.shapes.RECTANGLE, { x: 0.7, y: py, w: 2.0, h: 0.55, fill: { color: priorities[i].color } });
      s.addText(priorities[i].label, {
        x: 0.7, y: py, w: 2.0, h: 0.55,
        fontSize: 12, fontFace: "Calibri", bold: true, color: C.white, align: "center", valign: "middle", charSpacing: 2, margin: 0,
      });
      s.addText(priorities[i].desc, {
        x: 2.9, y: py, w: 6.5, h: 0.55,
        fontSize: 13, fontFace: "Calibri", color: C.textLight, valign: "middle", margin: 0,
      });
      if (i < 3) {
        s.addText("\u2193", { x: 1.5, y: py + 0.5, w: 0.4, h: 0.35, fontSize: 16, color: C.textMuted, align: "center", valign: "middle", margin: 0 });
      }
    }

    // Rules list
    s.addText("Rules: CONSENT_REQUIRED \u00b7 AGE_MIN/MAX_BOUND \u00b7 INCOME_FLOOR \u00b7 PURPOSE_ALLOWED \u00b7 DEFAULT_EXCLUSION \u00b7 BUREAU_SCORE_MIN \u00b7 DELINQUENCY_LIMIT \u00b7 AGE_MISMATCH_REVIEW \u00b7 LOW_CV_CONFIDENCE \u00b7 LOW_STT_CONFIDENCE \u00b7 LLM_RED_FLAG \u00b7 GEO_SIGNAL_GAP \u00b7 VERY_HIGH_RISK_REVIEW", {
      x: 0.7, y: 4.4, w: 8.6, h: 0.5,
      fontSize: 9, fontFace: "Calibri", color: C.textMuted, margin: 0,
    });

    s.addShape(pres.shapes.RECTANGLE, { x: 0.7, y: 4.9, w: 8.6, h: 0.4, fill: { color: C.cardBg } });
    s.addText("ML models (HistGradientBoosting + LogReg) blend into risk/propensity scores. Rule engine still has final say on eligibility.", {
      x: 1.0, y: 4.9, w: 8.0, h: 0.4,
      fontSize: 12, fontFace: "Calibri", color: C.accent, valign: "middle", margin: 0,
    });
  }

  // ────────────────────────────────────────────────────────────
  // SLIDE 8: Fraud & Compliance
  // ────────────────────────────────────────────────────────────
  {
    const s = pres.addSlide();
    s.background = { color: C.lightBg };
    s.addShape(pres.shapes.RECTANGLE, { x: 0, y: 0, w: 10, h: 0.06, fill: { color: C.teal } });
    s.addText("FRAUD & COMPLIANCE", {
      x: 0.7, y: 0.3, w: 8, h: 0.4,
      fontSize: 12, fontFace: "Calibri", bold: true, color: C.teal, charSpacing: 4, margin: 0,
    });
    s.addText("Five Fraud Signals + Six Alternate-Data Signals", {
      x: 0.7, y: 0.7, w: 9, h: 0.5,
      fontSize: 24, fontFace: "Calibri", bold: true, color: C.textDark, margin: 0,
    });

    const signals = [
      { num: "1", title: "Geo Mismatch",     desc: "Haversine distance check, India bounds, campaign-region expected location" },
      { num: "2", title: "Age Mismatch",     desc: "CV-estimated age vs declared age (\u003E6 year gap, CV confidence \u2265 0.65)" },
      { num: "3", title: "Consent Integrity", desc: "Missing consent keywords or weak verbal evidence in transcript" },
      { num: "4", title: "Low Confidence",    desc: "STT or LLM extraction confidence below safety thresholds" },
      { num: "5", title: "Device Risk",       desc: "VPN prefix detection, automation marker matching in user agent" },
    ];
    for (let i = 0; i < 5; i++) {
      const sy = 1.4 + i * 0.6;
      s.addShape(pres.shapes.OVAL, { x: 0.7, y: sy + 0.04, w: 0.36, h: 0.36, fill: { color: C.tealDark } });
      s.addText(signals[i].num, { x: 0.7, y: sy + 0.04, w: 0.36, h: 0.36, fontSize: 13, fontFace: "Calibri", bold: true, color: C.white, align: "center", valign: "middle", margin: 0 });
      s.addText(signals[i].title, {
        x: 1.2, y: sy, w: 2.3, h: 0.44,
        fontSize: 13, fontFace: "Calibri", bold: true, color: C.textDark, valign: "middle", margin: 0,
      });
      s.addText(signals[i].desc, {
        x: 3.5, y: sy, w: 5.8, h: 0.44,
        fontSize: 12, fontFace: "Calibri", color: C.textMuted, valign: "middle", margin: 0,
      });
    }

    s.addShape(pres.shapes.RECTANGLE, { x: 0.7, y: 4.5, w: 8.6, h: 0.65, fill: { color: C.darkBg } });
    s.addText("Alternate data: geo accuracy \u00b7 device risk \u00b7 STT confidence stability \u00b7 session behaviour \u00b7 age delta \u00b7 completeness \u2014 surfaced in the form's evidence panel and fed to the ML feature set.", {
      x: 1.0, y: 4.5, w: 8.0, h: 0.65,
      fontSize: 11, fontFace: "Calibri", color: C.gold, valign: "middle", margin: 0,
    });
  }

  // ────────────────────────────────────────────────────────────
  // SLIDE 9: Data Model
  // ────────────────────────────────────────────────────────────
  {
    const s = pres.addSlide();
    s.background = { color: C.darkBg };
    s.addShape(pres.shapes.RECTANGLE, { x: 0, y: 0, w: 10, h: 0.06, fill: { color: C.teal } });
    s.addText("DATA MODEL & AUDIT", {
      x: 0.7, y: 0.3, w: 8, h: 0.4,
      fontSize: 12, fontFace: "Calibri", bold: true, color: C.teal, charSpacing: 4, margin: 0,
    });
    s.addText("12 Entities, SHA-256 Checksums, Full Journey Trace", {
      x: 0.7, y: 0.7, w: 9, h: 0.5,
      fontSize: 24, fontFace: "Calibri", bold: true, color: C.white, margin: 0,
    });

    const entities = [
      "campaign_link", "onboarding_session", "customer_application", "transcript_segment",
      "extracted_signal", "bureau_profile", "policy_config", "risk_assessment",
      "llm_classification", "loan_offer", "artifact", "audit_event",
    ];
    for (let i = 0; i < 12; i++) {
      const col = i % 4;
      const row = Math.floor(i / 4);
      const ex = 0.5 + col * 2.3;
      const ey = 1.5 + row * 0.65;
      s.addShape(pres.shapes.RECTANGLE, { x: ex, y: ey, w: 2.1, h: 0.5, fill: { color: C.cardBg }, line: { color: C.cardBorder, width: 1 } });
      s.addText(entities[i], { x: ex, y: ey, w: 2.1, h: 0.5, fontSize: 11, fontFace: "Consolas", color: C.textLight, align: "center", valign: "middle", margin: 0 });
    }

    s.addText("Audit Coverage", { x: 0.7, y: 3.55, w: 4, h: 0.4, fontSize: 14, fontFace: "Calibri", bold: true, color: C.white, margin: 0 });
    const auditItems = [
      "Link creation + Resend delivery, session lifecycle, versioned consent",
      "Transcript, video, audio, CV, LLM, alternate-data, ML metadata",
      "Form lifecycle: opened \u2192 field corrections \u2192 confirmed \u2192 submitted",
      "Artifacts: recording, video, form PDF, campaign email \u2014 all checksummed",
    ];
    s.addText(
      auditItems.map((t, i) => ({ text: t, options: { bullet: true, breakLine: i < auditItems.length - 1, fontSize: 12, fontFace: "Calibri", color: C.textLight } })),
      { x: 0.7, y: 3.95, w: 9, h: 1.2, margin: 0 }
    );
  }

  // ────────────────────────────────────────────────────────────
  // SLIDE 10: Judging Criteria
  // ────────────────────────────────────────────────────────────
  {
    const s = pres.addSlide();
    s.background = { color: C.lightBg };
    s.addShape(pres.shapes.RECTANGLE, { x: 0, y: 0, w: 10, h: 0.06, fill: { color: C.teal } });
    s.addText("JUDGING CRITERIA MAPPING", {
      x: 0.7, y: 0.3, w: 8, h: 0.4,
      fontSize: 12, fontFace: "Calibri", bold: true, color: C.teal, charSpacing: 4, margin: 0,
    });

    const criteria = [
      { title: "End-to-End Digitisation",       points: ["Link \u2192 auto-filled form \u2192 PDF / email copy", "Resend delivery + video + audio persisted", "Seed-demo proves full journey"] },
      { title: "Accuracy & Compliance",          points: ["Versioned consent prompt + segment evidence", "Geo/IP/device + SHA-256 on every artifact", "Form correction trail: old \u2192 new with actor"] },
      { title: "Risk Mitigation",                points: ["13-rule deterministic engine (final say)", "5 fraud signals + 6 alternate-data signals", "Bureau adapter: provided / fixture / synthetic"] },
      { title: "Intelligence & Personalization", points: ["ML risk + propensity (HGB + LogReg)", "LLM normalises persona; never approves", "Personalised offers: amount, tenure, APR, EMI"] },
      { title: "Scalability & Reliability",      points: ["Async FastAPI + SSE live progress stream", "Provider abstraction with mock fallback", "Graceful degrade when ML / Resend missing"] },
    ];
    for (let i = 0; i < 5; i++) {
      const cy = 0.85 + i * 0.88;
      s.addShape(pres.shapes.RECTANGLE, { x: 0.7, y: cy, w: 8.6, h: 0.76, fill: { color: C.white }, shadow: mkCardShadow() });
      s.addText(criteria[i].title, {
        x: 0.9, y: cy + 0.05, w: 2.5, h: 0.66,
        fontSize: 12, fontFace: "Calibri", bold: true, color: C.tealDark, valign: "middle", margin: 0,
      });
      s.addText(
        criteria[i].points.map((p, j) => ({ text: p, options: { bullet: true, breakLine: j < 2, fontSize: 11, fontFace: "Calibri", color: C.textMuted } })),
        { x: 3.5, y: cy + 0.02, w: 5.6, h: 0.72, margin: 0 }
      );
    }
  }

  // ────────────────────────────────────────────────────────────
  // SLIDE 11: Demo Instructions
  // ────────────────────────────────────────────────────────────
  {
    const s = pres.addSlide();
    s.background = { color: C.darkBg };
    s.addShape(pres.shapes.RECTANGLE, { x: 0, y: 0, w: 10, h: 0.06, fill: { color: C.teal } });
    s.addText("DEMO INSTRUCTIONS", {
      x: 0.7, y: 0.3, w: 8, h: 0.4,
      fontSize: 12, fontFace: "Calibri", bold: true, color: C.teal, charSpacing: 4, margin: 0,
    });
    s.addText("Run Locally in Under 60 Seconds", {
      x: 0.7, y: 0.7, w: 9, h: 0.5,
      fontSize: 24, fontFace: "Calibri", bold: true, color: C.white, margin: 0,
    });

    // Quick start
    s.addShape(pres.shapes.RECTANGLE, { x: 0.7, y: 1.45, w: 4.0, h: 1.6, fill: { color: C.cardBg } });
    s.addText("Quick Start", { x: 0.9, y: 1.55, w: 3.6, h: 0.35, fontSize: 14, fontFace: "Calibri", bold: true, color: C.white, margin: 0 });
    s.addText([
      { text: "pip install -r requirements.txt", options: { breakLine: true } },
      { text: "python -m uvicorn src.api.main:app", options: { breakLine: true } },
      { text: "open http://127.0.0.1:8000", options: {} },
    ], { x: 0.9, y: 1.95, w: 3.6, h: 0.9, fontSize: 12, fontFace: "Consolas", color: C.accent, margin: 0 });

    // Demo paths
    s.addShape(pres.shapes.RECTANGLE, { x: 5.1, y: 1.45, w: 4.2, h: 1.6, fill: { color: C.cardBg } });
    s.addText("Seeded Demo", { x: 5.3, y: 1.55, w: 3.8, h: 0.35, fontSize: 14, fontFace: "Calibri", bold: true, color: C.white, margin: 0 });
    s.addText([
      { text: "POST /admin/seed-demo", options: { breakLine: true } },
      { text: "\u2192 Seeds 4 decision outcomes:", options: { breakLine: true } },
      { text: "  eligible, conditional, review, ineligible", options: { breakLine: true } },
      { text: "Returns deep-link to review screen", options: {} },
    ], { x: 5.3, y: 1.95, w: 3.8, h: 0.9, fontSize: 11, fontFace: "Calibri", color: C.textLight, margin: 0 });

    // Live GCP demo
    s.addShape(pres.shapes.RECTANGLE, { x: 0.7, y: 3.35, w: 8.6, h: 1.8, fill: { color: C.cardBg } });
    s.addText("Live GCP Demo (with credentials)", { x: 0.9, y: 3.45, w: 8.2, h: 0.35, fontSize: 14, fontFace: "Calibri", bold: true, color: C.teal, margin: 0 });
    s.addText([
      { text: "1. Generate link (optionally deliver via Resend) \u2192 Start session", options: { breakLine: true } },
      { text: "2. Record Mic + Video \u2192 Upload (Google STT + CV persists both)", options: { breakLine: true } },
      { text: "3. Extract Application \u2192 Gemini persona + alternate data signals", options: { breakLine: true } },
      { text: "4. Run Assessment \u2192 ML + rules \u2192 SSE progress stream updates UI live", options: { breakLine: true } },
      { text: "5. Open auto-filled Form \u2192 correct fields \u2192 Confirm \u2192 Download PDF / Email copy", options: {} },
    ], { x: 0.9, y: 3.9, w: 8.2, h: 1.15, fontSize: 11, fontFace: "Calibri", color: C.textLight, margin: 0 });
  }

  // ────────────────────────────────────────────────────────────
  // SLIDE 12: Limitations & Roadmap
  // ────────────────────────────────────────────────────────────
  {
    const s = pres.addSlide();
    s.background = { color: C.lightBg };
    s.addShape(pres.shapes.RECTANGLE, { x: 0, y: 0, w: 10, h: 0.06, fill: { color: C.teal } });
    s.addText("LIMITATIONS & ROADMAP", {
      x: 0.7, y: 0.3, w: 8, h: 0.4,
      fontSize: 12, fontFace: "Calibri", bold: true, color: C.teal, charSpacing: 4, margin: 0,
    });

    // Left: Limitations
    s.addShape(pres.shapes.RECTANGLE, { x: 0.7, y: 0.85, w: 4.1, h: 3.6, fill: { color: C.white }, shadow: mkCardShadow() });
    s.addText("Prototype Limitations", { x: 0.9, y: 1.0, w: 3.7, h: 0.4, fontSize: 15, fontFace: "Calibri", bold: true, color: C.textDark, margin: 0 });
    const limits = [
      "SQLite + local artifacts (not production-scale)",
      "No live KYC / Aadhaar / PAN integration",
      "No operator auth, rate limiting, or RBAC",
      "ML trained on 8k synthetic rows (demo AUC)",
      "Single-session: no cross-session fraud linkage",
    ];
    s.addText(
      limits.map((t, i) => ({ text: t, options: { bullet: true, breakLine: i < limits.length - 1, fontSize: 12, fontFace: "Calibri", color: C.textMuted } })),
      { x: 0.9, y: 1.5, w: 3.7, h: 2.5, margin: 0 }
    );

    // Right: Roadmap
    s.addShape(pres.shapes.RECTANGLE, { x: 5.2, y: 0.85, w: 4.1, h: 3.6, fill: { color: C.white }, shadow: mkCardShadow() });
    s.addText("Production Roadmap", { x: 5.4, y: 1.0, w: 3.7, h: 0.4, fontSize: 15, fontFace: "Calibri", bold: true, color: C.textDark, margin: 0 });
    const roadmap = [
      "Postgres + S3-compatible artifact storage",
      "Retrain ML on real bureau + acceptance labels",
      "CKYC, PAN, Aadhaar, document OCR, liveness",
      "Human review workflow + reviewer console",
      "Central monitoring, alerting, and tracing",
      "Queue-backed async workers for heavy loads",
    ];
    s.addText(
      roadmap.map((t, i) => ({ text: t, options: { bullet: true, breakLine: i < roadmap.length - 1, fontSize: 12, fontFace: "Calibri", color: C.textMuted } })),
      { x: 5.4, y: 1.5, w: 3.7, h: 2.5, margin: 0 }
    );

    s.addShape(pres.shapes.RECTANGLE, { x: 0.7, y: 4.65, w: 8.6, h: 0.55, fill: { color: C.darkBg } });
    s.addText("All 12 SQLite tables designed for clean Postgres migration. Provider layer supports hot-swap without route changes.", {
      x: 1.0, y: 4.65, w: 8.0, h: 0.55,
      fontSize: 12, fontFace: "Calibri", color: C.white, valign: "middle", margin: 0,
    });
  }

  // ────────────────────────────────────────────────────────────
  // SLIDE 13: Team & Closing
  // ────────────────────────────────────────────────────────────
  {
    const s = pres.addSlide();
    s.background = { color: C.darkBg };
    s.addShape(pres.shapes.RECTANGLE, { x: 0, y: 0, w: 10, h: 0.06, fill: { color: C.teal } });

    s.addText("Solo Submission", {
      x: 0.7, y: 1.1, w: 8.6, h: 0.7,
      fontSize: 34, fontFace: "Calibri", bold: true, color: C.white, margin: 0,
    });
    s.addText("AI-Orchestrated Engineering Workflow", {
      x: 0.7, y: 1.8, w: 8.6, h: 0.5,
      fontSize: 18, fontFace: "Calibri", color: C.teal, margin: 0,
    });

    const tools = [
      { label: "Claude Opus 4.6",  role: "Architecture, plans,\nreviews, escalations" },
      { label: "GPT-5.3 Codex",    role: "Code implementation,\nrefactoring, self-review" },
      { label: "GPT-5.4",           role: "Plan review, recursive\nBLUEPRINT refinement" },
    ];
    for (let i = 0; i < 3; i++) {
      const tx = 0.7 + i * 3.05;
      s.addShape(pres.shapes.RECTANGLE, { x: tx, y: 2.6, w: 2.8, h: 1.5, fill: { color: C.cardBg } });
      s.addShape(pres.shapes.OVAL, { x: tx + 1.05, y: 2.75, w: 0.55, h: 0.55, fill: { color: C.tealDark } });
      s.addText(["O", "C", "R"][i], { x: tx + 1.05, y: 2.75, w: 0.55, h: 0.55, fontSize: 20, fontFace: "Calibri", bold: true, color: C.white, align: "center", valign: "middle", margin: 0 });
      s.addText(tools[i].label, {
        x: tx + 0.15, y: 3.4, w: 2.5, h: 0.3,
        fontSize: 13, fontFace: "Calibri", bold: true, color: C.white, align: "center", margin: 0,
      });
      s.addText(tools[i].role, {
        x: tx + 0.15, y: 3.7, w: 2.5, h: 0.4,
        fontSize: 11, fontFace: "Calibri", color: C.textLight, align: "center", margin: 0,
      });
    }

    s.addText("The system design keeps deterministic decision boundaries explicit and reviewable.", {
      x: 0.7, y: 4.4, w: 8.6, h: 0.5,
      fontSize: 13, fontFace: "Calibri", italic: true, color: C.accent, align: "center", margin: 0,
    });

    s.addShape(pres.shapes.RECTANGLE, { x: 0, y: 5.325, w: 10, h: 0.3, fill: { color: C.medBg } });
    s.addText("TenzorX x Poonawalla Fincorp Hackathon  |  PS3  |  April 2026", {
      x: 0.8, y: 5.325, w: 8.4, h: 0.3,
      fontSize: 10, fontFace: "Calibri", color: C.textLight, align: "center", valign: "middle", margin: 0,
    });
  }

  // ── Save ──
  const outPath = "C:/Users/LENOVO/Specializations/Competitions/TenzorX_Poonawalla/PS3_VideoCall_Onboarding/submission/SUBMISSION_DECK.pptx";
  await pres.writeFile({ fileName: outPath });
  console.log("Deck saved to", outPath);
}

main().catch(err => { console.error(err); process.exit(1); });
