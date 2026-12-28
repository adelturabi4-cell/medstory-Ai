"""Run an actual tensor operation and backward pass, including CUDA when available."""
from importlib.metadata import version
import platform
import json
import sys

import torch
import tesserocr
import pymupdf
import fastapi
import transformers

device = "cuda" if torch.cuda.is_available() else "cpu"
a = torch.ones(32, 32, device=device, requires_grad=True)
(a @ a).mean().backward()
assert a.grad is not None and torch.isfinite(a.grad).all() and (a.grad != 0).all()
print(json.dumps(dict(python=sys.version, os=platform.platform(),
    versions={p: version(p) for p in ("torch", "transformers", "fastapi", "tesserocr", "pymupdf", "pillow")},
    cuda_runtime=torch.version.cuda, device=device,
    gpu=torch.cuda.get_device_name() if device == "cuda" else None,
    vram=torch.cuda.get_device_properties(0).total_memory if device == "cuda" else None,
    bf16=device == "cuda" and torch.cuda.is_bf16_supported(), backward="ok"), indent=2))
