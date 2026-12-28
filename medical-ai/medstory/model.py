"""Multilingual evidence tagger. Independent BIO decisions for each evidence type."""
from pathlib import Path

import torch
from torch import nn
from transformers import DistilBertConfig, DistilBertModel
from safetensors.torch import load_model, save_model

from .schema import LABELS


class Tagger(nn.Module):
    def __init__(self, encoder, train_layers):
        super().__init__()
        self.encoder = encoder
        layers = encoder.transformer.layer
        if train_layers > len(layers):
            raise ValueError("train_layers exceeds encoder depth")
        encoder.requires_grad_(False)
        for layer in list(layers)[len(layers)-train_layers:]:
            layer.requires_grad_(True)
        self.dropout = nn.Dropout(0.1)
        self.classifier = nn.Linear(encoder.config.dim, len(LABELS) * 3)

    def forward(self, ids, mask):
        hidden = self.encoder(input_ids=ids, attention_mask=mask).last_hidden_state
        return self.classifier(self.dropout(hidden)).reshape(*ids.shape, len(LABELS), 3)

    @classmethod
    def initialize(cls, cfg, tokenizer):
        if cfg.model_name == "tiny-random":
            encoder = DistilBertModel(DistilBertConfig(vocab_size=len(tokenizer), n_layers=1,
                                      n_heads=2, dim=32, hidden_dim=64, max_position_embeddings=512))
        else:
            encoder, info = DistilBertModel.from_pretrained(cfg.model_name, local_files_only=True,
                                       use_safetensors=True, output_loading_info=True)
            if info["missing_keys"] or info["mismatched_keys"] or info["error_msgs"]:
                raise ValueError("Incomplete pretrained DistilBERT encoder weights")
        if (encoder.config.vocab_size != len(tokenizer) or
                tokenizer.pad_token_id != encoder.config.pad_token_id or
                cfg.max_length > encoder.config.max_position_embeddings):
            raise ValueError("Model/tokenizer vocabulary or position limits do not match")
        return cls(encoder, cfg.train_layers)

    def save(self, path, tokenizer):
        path = Path(path)
        self.encoder.config.save_pretrained(path)
        tokenizer.save_pretrained(path)
        save_model(self, str(path / "tagger.safetensors"))

    @classmethod
    def restore(cls, path, cfg, device):
        config = DistilBertConfig.from_pretrained(path, local_files_only=True)
        # Avoid a second full copy of the encoder on a memory-limited laptop.
        with torch.device("meta"):
            model = cls(DistilBertModel(config), cfg.train_layers)
        model.to_empty(device=device)
        load_model(model, str(Path(path) / "tagger.safetensors"), device=str(device), strict=True)
        # Non-persistent position_ids are not part of state_dict.
        model.encoder.embeddings.position_ids.copy_(
            torch.arange(config.max_position_embeddings, device=device).unsqueeze(0))
        return model.eval()


def weighted_loss_parts(logits, targets, weights):
    scores = logits.float().log_softmax(dim=-1)
    valid = targets.ne(-100)
    safe = targets.clamp_min(0)
    losses = -scores.gather(-1, safe.unsqueeze(-1)).squeeze(-1)
    factors = weights[torch.arange(len(LABELS), device=targets.device), safe] * valid
    return (losses * factors).sum(), factors.sum()


def token_loss(logits, targets, weights):
    numerator, denominator = weighted_loss_parts(logits, targets, weights)
    return numerator / denominator.clamp_min(1)
