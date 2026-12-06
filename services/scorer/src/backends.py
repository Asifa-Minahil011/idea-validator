import json
import os
import re

import httpx

from .schema import RawScore

_local = None


def parse_valid(text: str, valid_ids: set[str]) -> RawScore | None:
    """Return a validated score, or None if the reply breaks any rule."""
    m = re.search(r"\{.*\}", text or "", re.DOTALL)
    if not m:
        return None
    try:
        raw = RawScore(**json.loads(m.group(0)))
    except Exception:  # noqa: BLE001
        return None
    if not set(raw.evidence_ids) <= valid_ids:      # fake evidence ids are rejected
        return None
    if valid_ids and not raw.evidence_ids:          # evidence existed but none was cited
        return None
    return raw


def local_generate(system: str, user: str) -> str:
    """Fine-tuned model: base model plus LoRA adapter, on CPU. Loaded on first use."""
    global _local
    if _local is None:
        import torch
        from peft import PeftModel
        from transformers import AutoModelForCausalLM, AutoTokenizer
        base = os.environ.get("BASE_MODEL", "Qwen/Qwen2.5-1.5B-Instruct")
        tok = AutoTokenizer.from_pretrained(base)
        model = AutoModelForCausalLM.from_pretrained(base, torch_dtype=torch.float32)
        model = PeftModel.from_pretrained(model, os.environ.get("ADAPTER_PATH", "models/lora-adapter"))
        _local = (tok, model.eval())
    tok, model = _local
    import torch
    enc = tok.apply_chat_template(
        [{"role": "system", "content": system}, {"role": "user", "content": user}],
        add_generation_prompt=True, return_tensors="pt", return_dict=True)
    with torch.no_grad():
        out = model.generate(**enc, max_new_tokens=220, do_sample=False,
                             pad_token_id=tok.pad_token_id or tok.eos_token_id)
    return tok.decode(out[0][enc["input_ids"].shape[1]:], skip_special_tokens=True)


def hosted_generate(system: str, user: str) -> str:
    r = httpx.post(
        "https://api.groq.com/openai/v1/chat/completions", timeout=90,
        headers={"Authorization": f"Bearer {os.environ['GROQ_API_KEY']}"},
        json={"model": os.environ.get("LABEL_MODEL", "openai/gpt-oss-20b"),
              "max_tokens": 1200, "temperature": 0.2, "reasoning_effort": "low",
              "messages": [{"role": "system", "content": system},
                           {"role": "user", "content": user}]})
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"] or ""
