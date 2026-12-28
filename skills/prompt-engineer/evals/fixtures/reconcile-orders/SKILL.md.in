---
name: reconcile-orders
description: >
  Use when reviewing order reconciliation results. Triggers reconcile orders,
  check order totals, payment discrepancies. Skip for processing payments.
metadata:
  scope: repo
  author: fixture
  version: "0.0.1"
---

# Reconcile orders

Summarize reconciliation results and suggest what to investigate first.

## Preconditions

- Confirm that the user supplied a readable CSV with `order_id`, `expected_cents`, and `received_cents` columns and integer amounts.

## Algorithm

1. For each row, compute `received_cents - expected_cents`. Keep the rows with a nonzero difference, sorted by `order_id` using lexicographic order, with ties in input order. If no rows differ, record `matched`. Otherwise, record `discrepancies` and list each retained `order_id` with its signed difference in cents.
2. Read the user's notes about the import and use the reconciliation result to suggest which discrepancies to investigate first and why. If the notes are ambiguous, state what information would help prioritize.

## Output

Return the reconciliation status, the differences, and the investigation recommendation.

## Hard Stop Rules

- Stop if the required CSV or columns are missing.

## Definition of Done

- Report the status and any differences, with a recommendation grounded in the user's notes.

## Check commands

- Check the output against the reported status and the CSV fields.

## Gotchas

- Differences are signed integer cents.

## Scope

In: review reconciliation results. Out: changing orders or processing payments.

## Example

Input: order A has 700 expected and 650 received, and the notes mention a partial refund.
Output: `discrepancies`, A −50 cents, investigate the documented refund first.
