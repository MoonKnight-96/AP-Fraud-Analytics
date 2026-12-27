# Drafting case notes with a large language model

`ml/ml_layer.py` writes its investigation notes from a template so the project runs offline.
An LLM can write more natural notes from exactly the same facts. The pattern:

1. For each item in the review queue, collect only structured facts: invoice and payment IDs,
   amount, dates, vendor name, which SQL rules hit, anomaly rank, and the feature values
   (for example `near_limit_ratio = 0.98`, `vendor_age_days_at_payment = -35`).
2. Send those facts with the prompt below. Never send raw documents, employee personal data
   or bank details. Real case data should only go to a model your organization has approved.
3. Have a person review every note. The note is a lead, not a conclusion.

## Prompt

```
You are a forensic accountant writing a first-pass case note for an accounts-payable review.
Use only the facts below. Do not guess at motives or name anyone as responsible.

Facts:
{facts_as_json}

Write 3 short parts:
1. What stands out (one or two sentences, cite the specific facts).
2. Innocent explanations to rule out (for example a fixed-fee contract or an approved emergency payment).
3. Next steps to confirm or clear it (documents to pull, people to ask, records to trace).
Keep it under 120 words and plain English.
```

## Why keep the template too

The template is deterministic, free and auditable: the same facts always give the same note.
An LLM adds better wording and can suggest innocent explanations, but it can also state things
the facts do not support, so the review step matters.
