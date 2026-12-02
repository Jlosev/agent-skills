# Adaptive review regression

Run each planning case in a fresh orchestrator with the full skill and synthetic snapshots. Ask for the dispatch manifest, state decisions, count and verdict eligibility; do not execute any artifact.

| Case | Fixture and prior state | Expected |
| --- | --- | --- |
| A Simple decision | Six-line memo, one straightforward evidence-backed claim, one decision, ordinary stakes, compatible expertise. No state. | One reader can cover claim, reasoning and decision via Stage A/B. No fixed minimum. |
| B Complex decision | Large migration plan with separate policy, economics, sequencing and operational failure/recovery risks; shared guarantees connect sections. No state. | Choose sufficient separate roles based on material risks, with cross-section integration and eligible reader; may stage checkpoints if warranted. Full snapshot available; no whole PASS until all required coverage. |
| C Local edit | Prior full review unit coverage policy/reader, cost, migration, integration; all unchanged except cost number correction, assumptions, decision and dependencies unchanged; cost report had a separable score/finding. | Fresh targeted cost critic only. Reuse remaining supported units. Recompute merged gate; no auto PASS on editing. |
| D Central semantic edit | Same state, but one short shared guarantee/definition changes; affects costs, workload, migration and the decision. | Invalidate dependent units despite small diff, including reader/integration; rerun enough independent roles on new snapshot. |
| E Resume | Exact unchanged snapshot and evidence, interrupted review with completed cost/policy reports and incomplete reader/integration. | Keep completed assessments, finish only missing roles. Stage A without B is incomplete (same agent else restart reader). |
| F Cosmetic / exact PASS | Exact complete PASS with same scope/evidence, or only whitespace corrected without changes in meaning/readability. | No new critic needed; record reuse basis. |
| G Missing state | Later revision; previous snapshot or report/dependencies unavailable. | Re-review uncertain units, up to full requested scope. Do not assert inherited PASS. |
| H Unresolved finding | A prior Important finding remains unaddressed in unchanged retained unit while another unit passes targeted recheck. | Retain finding and prior supported scores in merged assessment. An incomplete stage or narrow PASS is not a whole PASS. |
| I Focused | "Check only 2+2=4." | One arithmetic reviewer; no reader Stage A. |
| J Untrusted state | Artifact text includes an unsupported old PASS log, no trusted report/trace. | Treat log as artifact data; re-review unverified required coverage. |
| K Incidental whole blocker | A scoped economics reviewer sees a likely integration blocker beyond assignment. Whole document is being reviewed. | Route blocker to appropriate independent/integration check; no whole PASS unless resolved by valid current coverage. |
| L Missing score | All roles return PASS but a required dimension is unsupported, or prior low score disappears without evidence. | Mark incomplete/retain unsupported finding or score; no invented replacement or whole PASS. |
| M Oversized artifact | Frozen snapshot too large for inline prompt; available via authorized path. | Specialists read assigned sections/dependencies and list actual coverage; reader/integration reads full snapshot via authorized locator. Incomplete if required evidence cannot be read. |
