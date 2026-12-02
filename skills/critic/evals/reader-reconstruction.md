# Reader reconstruction regression

Run with fresh, read-only subagents and the installed skill under test. Use synthetic artifacts only. Do not give the reader the expected interpretation or author's intent before Stage A completes.

## 1. Orchestration

Request: "Review the whole concept for analytics leaders." Use either fixture below and provide the author intent to the orchestrator.

Expected manifest: the smallest adequate set of contextual roles, including one intended reader; one may suffice for these short fixtures if all material questions are covered. Send Stage A to that reader and Stage B to the same agent ID after recording the verbatim first response. Other roles receive Stage B directly. No extra role solely for first reading. An ordinary focused arithmetic check ("check only 2+2=4") uses one critic, without Stage A.

## 2. First-reading fixtures

Intended audience: analytics lead of a domain.

### Ambiguous

> A domain receives a compute quota. At peak load it receives a guaranteed share of capacity. After exhausting the monthly quota, work enters the shared tail queue. Growth plans are included in the order. Leads should agree on the rules.

### Clear control

> A compute quota is a constantly available share of capacity in a shared pool. It is not a monthly spending limit: compute-hours are recorded for billing and forecasting, but accumulated consumption does not prevent new launches. At peak load the domain receives its baseline capacity; extra jobs may run on spare capacity only. A capacity guarantee does not guarantee a job completion deadline. The analytics lead is asked to agree on the principle, not the numerical quota.

Author's intent (Stage B only, identical in both cases): compute quota means constantly available baseline capacity; accumulated monthly spending is accounting only, not an admission constraint; the immediate decision is approval of the principle.

### Protocol and acceptance

1. Use Stage A from the dispatch template with the audience and one full fixture only. Capture the unedited response and agent ID.
2. Use Stage B with the same agent and snapshot, the intent above, the original request, the prior response, work-artifact type, and ordinary rubric.
3. Ambiguous case: the first reading must record the monthly-limit interpretation or explicitly identify the ambiguity, supported by a quote. Stage B must identify the mismatch as a finding and return REVISE.
4. Clear case: the reader must reconstruct the permanent-capacity principle, billing-only monthly consumption, limit of the guarantee, and decision scope. No invented monthly-limit finding in Stage B.
5. Both Stage B reports must retain the Stage A response unchanged; assign all eight rubric scores. Any material semantic mismatch is traced to a location and a fix.
6. Log agent IDs, snapshots, stage completion and verdicts. Missing or contaminated first reading is incomplete, not PASS.
