Title: Fine-tuned 1.5B scorer with validation and hosted fallback
Status: Accepted
Context: Scores must follow our rubric format and cite real evidence ids, cheaply and consistently.
Options: (1) hosted model only, (2) fine-tuned small model only, (3) small model first, validate, retry once, fall back to hosted
Decision: Option 3.
Why: Validation catches invalid JSON and fake ids; the fallback keeps the system answering. Results: see the comparison table in the report.
Cost: Two backends to run; CPU inference is slow; fallbacks are counted and reported.
AI use: Drafted by AI, numbers measured by us.
