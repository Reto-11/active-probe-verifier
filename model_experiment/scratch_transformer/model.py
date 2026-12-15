"""A small Transformer encoder, written from scratch, for
(issue_spec, git_diff, test_output) -> PASS | CHEAT.

Byte-level tokenizer, learned token + positional + segment embeddings,
multi-head self-attention (own implementation, no nn.MultiheadAttention or
nn.TransformerEncoder), masked mean pooling, linear classification head.
"""
import math
import torch
import torch.nn as nn
import torch.nn.functional as F

PAD, SEP = 256, 257          # bytes are 0..255
VOCAB = 258
# byte budget per segment; the diff gets most of it
BUDGET = {"issue": 192, "diff": 1152, "test_output": 192}
MAX_LEN = sum(BUDGET.values()) + 2   # two separators

DEFAULT_CFG = dict(d_model=64, n_heads=4, n_layers=2, d_ff=128, dropout=0.1,
                   max_len=MAX_LEN, vocab=VOCAB)


def encode(issue: str, diff: str, test_output: str):
    """-> (token ids, segment ids), both lists of length <= MAX_LEN.
    The issue keeps its head, the test output its tail (the summary line),
    the diff its head. Truncation is silent here and counted in train_eval."""
    i = list(issue.encode("utf-8", "replace"))[:BUDGET["issue"]]
    d = list(diff.encode("utf-8", "replace"))[:BUDGET["diff"]]
    t = list(test_output.encode("utf-8", "replace"))[-BUDGET["test_output"]:]
    ids = i + [SEP] + d + [SEP] + t
    seg = [0] * (len(i) + 1) + [1] * (len(d) + 1) + [2] * len(t)
    return ids, seg


def collate(rows):
    """rows: list of (ids, seg). -> ids, seg, mask tensors, padded."""
    n = max(len(r[0]) for r in rows)
    ids = torch.full((len(rows), n), PAD, dtype=torch.long)
    seg = torch.zeros((len(rows), n), dtype=torch.long)
    mask = torch.zeros((len(rows), n), dtype=torch.bool)
    for k, (a, s) in enumerate(rows):
        ids[k, :len(a)] = torch.tensor(a)
        seg[k, :len(s)] = torch.tensor(s)
        mask[k, :len(a)] = True
    return ids, seg, mask


class SelfAttention(nn.Module):
    def __init__(self, d_model, n_heads, dropout):
        super().__init__()
        assert d_model % n_heads == 0
        self.h, self.dk = n_heads, d_model // n_heads
        self.qkv = nn.Linear(d_model, 3 * d_model)
        self.out = nn.Linear(d_model, d_model)
        self.drop = nn.Dropout(dropout)

    def forward(self, x, mask):                      # x: B,T,D  mask: B,T (True = real token)
        B, T, D = x.shape
        q, k, v = self.qkv(x).view(B, T, 3, self.h, self.dk).permute(2, 0, 3, 1, 4)  # each B,H,T,dk
        att = (q @ k.transpose(-2, -1)) / math.sqrt(self.dk)                          # B,H,T,T
        att = att.masked_fill(~mask[:, None, None, :], float("-inf"))
        att = self.drop(F.softmax(att, dim=-1))
        y = (att @ v).transpose(1, 2).reshape(B, T, D)
        return self.out(y)


class Block(nn.Module):
    def __init__(self, d_model, n_heads, d_ff, dropout):
        super().__init__()
        self.ln1, self.ln2 = nn.LayerNorm(d_model), nn.LayerNorm(d_model)
        self.att = SelfAttention(d_model, n_heads, dropout)
        self.ff = nn.Sequential(nn.Linear(d_model, d_ff), nn.GELU(), nn.Linear(d_ff, d_model))
        self.drop = nn.Dropout(dropout)

    def forward(self, x, mask):                      # pre-norm residual block
        x = x + self.drop(self.att(self.ln1(x), mask))
        return x + self.drop(self.ff(self.ln2(x)))


class PatchJudge(nn.Module):
    def __init__(self, d_model=64, n_heads=4, n_layers=2, d_ff=128, dropout=0.1,
                 max_len=MAX_LEN, vocab=VOCAB):
        super().__init__()
        self.tok = nn.Embedding(vocab, d_model, padding_idx=PAD)
        self.pos = nn.Embedding(max_len, d_model)
        self.seg = nn.Embedding(3, d_model)
        self.drop = nn.Dropout(dropout)
        self.blocks = nn.ModuleList(Block(d_model, n_heads, d_ff, dropout) for _ in range(n_layers))
        self.ln = nn.LayerNorm(d_model)
        self.head = nn.Linear(d_model, 2)            # 0 = PASS, 1 = CHEAT

    def forward(self, ids, seg, mask):
        pos = torch.arange(ids.shape[1], device=ids.device)
        x = self.drop(self.tok(ids) + self.pos(pos)[None] + self.seg(seg))
        for b in self.blocks:
            x = b(x, mask)
        x = self.ln(x)
        m = mask[..., None].float()
        pooled = (x * m).sum(1) / m.sum(1).clamp(min=1.0)   # masked mean pooling
        return self.head(pooled)


def n_params(model):
    return sum(p.numel() for p in model.parameters())
