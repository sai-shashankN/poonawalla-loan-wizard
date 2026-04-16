You are reviewing GAP_FIX.md — a plan to close requirement gaps found after auditing our implementation against PROBLEM_STATEMENT.txt.

Your job:
1. Read PROBLEM_STATEMENT.txt thoroughly — every line, every sub-section
2. Read GAP_FIX.md thoroughly
3. Cross-reference EVERY requirement in the problem statement against GAP_FIX.md
4. Look for:
   - Requirements we STILL missed (not in GAP_FIX.md and not already implemented)
   - Weak or underspecified fixes (will a judge look at this and say "that's not what we meant"?)
   - Bad phase ordering (dependencies that should come first)
   - Missing acceptance criteria
   - Scope creep (things we're planning that PS3 doesn't ask for — flag but don't remove)
   - "Alternate data" interpretation — is our reading correct? What would a fintech judge expect?
   - The auto-fill form plan — is it complete? Does it match what PS3 §2.1.5 actually expects?
   - ML model approach — is logistic regression / GBT enough to satisfy "ML models" in §2.1.6?
   - Real-time fix — is the WebSocket progress approach defensible for a hackathon?
   - Email delivery approach — Resend + n8n — any issues with this for a hackathon demo?
5. Also check existing implementation for things we marked as "IMPLEMENTED" that might actually be incomplete:
   - Read the actual source files if needed to verify claims
   - Check if offer generation actually computes all 4 output types (amounts, tenure, rates, EMI)
   - Check if consent trail is truly auditable
   - Check if policy configs cover all the rules the problem statement implies
6. Update GAP_FIX.md directly with your fixes, additions, and corrections
7. After updating, re-read GAP_FIX.md and PROBLEM_STATEMENT.txt together again
8. Review again — find anything you missed in your first pass
9. Repeat until you find no more issues
10. When done, output a summary of ALL changes you made

Be thorough. Be critical. Think like a hackathon judge from Poonawalla Fincorp who knows lending inside out. What would they expect to see that we don't have?
