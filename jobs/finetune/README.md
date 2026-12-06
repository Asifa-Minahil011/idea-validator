# Fine-tuning pipeline (M10t)

## Data
- 53 ideas from the knowledge base, 6 dimensions each, drafted with Groq `gpt-oss-120b` and `gpt-oss-20b` using versioned rubrics (`rubrics/*.yaml`).
- 72 labels on 12 test ideas were checked by hand; 36 of 72 changed in the first round, 19 of 42 in the second. Notes in `docs/hand-check-notes.md`.
- Split by idea: train 203, val 23, test 72. Level 5 down-sampled from 76 to 46 to reduce label generosity. Flagged labels (25) dropped.

## Training
- Base `Qwen/Qwen2.5-1.5B-Instruct`, QLoRA 4-bit, fp16.
- LoRA rank 16, alpha 32, dropout 0.05, targets q/k/v/o.
- Learning rate 2e-4, cosine, 3 epochs, batch 2 x accumulation 8. Free Colab T4.
- Training loss 2.86 to 1.84 over 35 steps.

## Serving
- `services/scorer` loads base model plus adapter on CPU.
- Output validated against schema; evidence ids must come from the given evidence; one retry, then hosted fallback (counted in `/metrics`).
- Adapter trained with a newer peft. Unknown keys (`alora_invocation_tokens`, `arrow_config`, others) were removed from `adapter_config.json` to load with peft 0.13.2.

## Known limits
- Only 203 training rows, labels are model-generated apart from the hand-checked test set.
- Several test ideas are blog posts rather than products.
- CPU latency is high for a 1.5B model.
