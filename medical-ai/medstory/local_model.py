"""Only scene categories are sent to the local Qwen server. No patient notes or values."""
import json
import os
import re

import httpx

URL = os.getenv("MEDSTORY_QWEN_URL","http://127.0.0.1:8013")
MODEL = "qwen2.5-3b-instruct-q4_k_m.gguf"


def completion(prompt,grammar,max_tokens=128):
    payload = dict(prompt=prompt,grammar=grammar,n_predict=max_tokens,temperature=0,
                   seed=17,cache_prompt=False,stream=False,stop=["<|im_end|>"])
    try:
        with httpx.Client(base_url=URL,timeout=25,trust_env=False) as client:
            health = client.get("/health")
            health.raise_for_status()
            models = client.get("/v1/models")
            models.raise_for_status()
            if not any(item["id"]==MODEL for item in models.json()["data"]):
                raise ValueError("Unexpected local model")
            response = client.post("/completion",json=payload)
            response.raise_for_status()
            data = response.json()
            if data.get("truncated") or data.get("stopped_limit") or not data.get("content"):
                raise ValueError("Incomplete local output")
            return data
    except (httpx.HTTPError,KeyError,TypeError) as exc:
        raise RuntimeError("Local model unavailable") from exc


def select_order(categories):
    if not 1<=len(categories)<=48 or any(not re.fullmatch(r"[a-z_]+",x) for x in categories):
        raise ValueError("Invalid categories")
    prompt = ("<|im_start|>system\nYou are a storyboard editor. Return only a JSON array of "
              "zero-based scene numbers. Include every number once. Preserve clinical context, "
              "and reorder only adjacent symptom scenes if useful.<|im_end|>\n"
              "<|im_start|>user\n"+json.dumps(list(enumerate(categories)))+
              "<|im_end|>\n<|im_start|>assistant\n")
    grammar = 'root ::= "[" number ("," number)* "]"\nnumber ::= [0-9] [0-9]?'
    data = completion(prompt,grammar,max_tokens=4*len(categories)+8)
    return json.loads(data["content"])
