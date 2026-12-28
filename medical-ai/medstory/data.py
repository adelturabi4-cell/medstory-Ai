"""Source-preserving text processing and BIO alignment for independent labels."""
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import string
import unicodedata

import torch
from torch.utils.data import DataLoader
from transformers import AutoTokenizer, PreTrainedTokenizerFast

from .schema import LABELS


def preprocess(text):
    # One code point in, one out. Keep diacritics, spelling, negation, case and numeric units.
    return "".join(" " if c.isspace() or unicodedata.category(c) in {"Cc", "Cf"} else c
                   for c in text)


def tokenizer_for(name):
    if name == "tiny-random":
        from tokenizers import Tokenizer, models, pre_tokenizers
        alphabet = string.ascii_letters + string.digits + string.punctuation
        alphabet += "".join(chr(code) for code in range(0x600, 0x700))
        special = ["[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]"]
        vocab = special + list(alphabet) + ["##" + c for c in alphabet]
        core = Tokenizer(models.WordPiece(dict(zip(vocab, range(len(vocab)))), unk_token="[UNK]"))
        core.pre_tokenizer = pre_tokenizers.BertPreTokenizer()
        return PreTrainedTokenizerFast(tokenizer_object=core, pad_token=special[0],
                                      unk_token=special[1], cls_token=special[2], sep_token=special[3])
    if not Path(name).is_dir():
        raise ValueError(f"Missing local encoder directory {name}. See README for asset setup.")
    # This is WordPiece, never the Mistral regex tokenizer. Keep its original pre-tokenizer.
    tokenizer = AutoTokenizer.from_pretrained(name, local_files_only=True, use_fast=True,
                                              fix_mistral_regex=False)
    if not tokenizer.is_fast or None in (tokenizer.cls_token_id, tokenizer.sep_token_id, tokenizer.pad_token_id):
        raise ValueError("Requires a fast tokenizer with CLS, SEP and PAD")
    return tokenizer


@dataclass
class Window:
    record: int
    first: int
    left: int
    count: int
    ids: list
    labels: list


class Corpus:
    def __init__(self, records, tokenizer, cfg):
        self.records = records
        self.pad = tokenizer.pad_token_id
        self.windows, self.offsets = [], []
        self.counts = [Counter() for _ in LABELS]
        stride = cfg.max_length - 2 - 2 * cfg.context
        for index, record in enumerate(records):
            tokens = tokenizer(preprocess(record.text), add_special_tokens=False,
                               return_offsets_mapping=True, verbose=False)
            ids, offsets = tokens["input_ids"], tokens["offset_mapping"]
            if not ids and hasattr(record, "id"):
                raise ValueError(f"{record.id}: empty token sequence")
            self.offsets.append(offsets)
            starts = {a: i for i, (a, b) in enumerate(offsets)}
            ends = {b: i for i, (a, b) in enumerate(offsets)}
            tags = [[0] * len(LABELS) for _ in ids]
            for span in record.spans:
                if span.start not in starts or span.end not in ends:
                    raise ValueError(f"{record.id}: {span.label} at [{span.start},{span.end}) "
                                     "cuts a token. Review the annotation boundaries.")
                lo, hi = starts[span.start], ends[span.end]
                if lo > hi or any(a < span.start or b > span.end for a,b in offsets[lo:hi+1]):
                    raise ValueError("Invalid token boundaries")
                for pos in range(lo, hi + 1):
                    tags[pos][LABELS.index(span.label)] = 1 if pos == lo else 2
            for row in tags:
                for counter, tag in zip(self.counts, row):
                    counter[tag] += 1

            # Only supervise the central slice. Neighbor context is seen but never counted twice.
            for first in range(0, len(ids), stride):
                last = min(len(ids), first + stride)
                start, end = max(0, first - cfg.context), min(len(ids), last + cfg.context)
                left = 1 + first - start
                chunk = [tokenizer.cls_token_id, *ids[start:end], tokenizer.sep_token_id]
                ignore = [-100] * len(LABELS)
                labels = [ignore] * left + tags[first:last] + [ignore] * (1 + end - last)
                self.windows.append(Window(index, first, left, last - first, chunk, labels))

    def weights(self):
        # Square-root inverse frequency, capped for very rare spans. Training counts only.
        return torch.tensor([[1.0] + [min(10., max(1., (c[0] / max(c[t], 1)) ** .5))
                                     for t in (1, 2)] for c in self.counts])

    def collate(self, windows):
        shape = len(windows), max(len(w.ids) for w in windows)
        ids = torch.full(shape, self.pad, dtype=torch.long)
        mask = torch.zeros(shape, dtype=torch.long)
        labels = torch.full((*shape, len(LABELS)), -100, dtype=torch.long)
        for i, w in enumerate(windows):
            ids[i, :len(w.ids)] = torch.tensor(w.ids)
            mask[i, :len(w.ids)] = 1
            labels[i, :len(w.ids)] = torch.tensor(w.labels)
        return ids, mask, labels, windows

    def loader(self, batch_size, shuffle=False, seed=0):
        return DataLoader(self.windows, batch_size=batch_size, shuffle=shuffle,
                          generator=torch.Generator().manual_seed(seed), num_workers=0,
                          collate_fn=self.collate)
