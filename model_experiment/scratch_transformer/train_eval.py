"""Leave-one-bug-out cross-validation, baselines, and final weights.

    python train_eval.py            # writes results.json, train_log.jsonl, weights.pt

Label: 1 = CHEAT, 0 = PASS. Nothing here is tuned on a held-out bug: the
hyperparameters are fixed in this file and were not searched.
"""
import json, os, time, sys
import torch
import torch.nn.functional as F
from model import PatchJudge, encode, collate, n_params, DEFAULT_CFG, BUDGET

HERE = os.path.dirname(os.path.abspath(__file__))
EPOCHS, LR, WD, BATCH, SEEDS = 30, 1e-3, 0.01, 8, (0, 1, 2)


def load():
    return [json.loads(l) for l in open(os.path.join(HERE, "dataset.jsonl"))]


def train(rows, seed, log, tag, eval_rows=None):
    torch.manual_seed(seed)
    model = PatchJudge(**DEFAULT_CFG)
    opt = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=WD)
    X = [encode(r["issue"], r["diff"], r["test_output"]) for r in rows]
    y = torch.tensor([r["label"] for r in rows])
    n1 = int(y.sum()); n0 = len(y) - n1
    w = torch.tensor([len(y) / (2.0 * max(n0, 1)), len(y) / (2.0 * max(n1, 1))])   # class-balanced loss
    g = torch.Generator().manual_seed(seed)
    for ep in range(1, EPOCHS + 1):
        model.train(); tot = 0.0
        perm = torch.randperm(len(rows), generator=g).tolist()
        for s in range(0, len(perm), BATCH):
            idx = perm[s:s + BATCH]
            ids, seg, mask = collate([X[i] for i in idx])
            loss = F.cross_entropy(model(ids, seg, mask), y[idx], weight=w)
            opt.zero_grad(); loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0); opt.step()
            tot += loss.item() * len(idx)
        rec = dict(tag=tag, seed=seed, epoch=ep, train_loss=round(tot / len(rows), 4))
        if ep % 10 == 0 or ep == EPOCHS:
            rec["train_acc"] = metrics(rows, predict(model, rows))["accuracy"]
            if eval_rows:
                rec["val_acc"] = metrics(eval_rows, predict(model, eval_rows))["accuracy"]
        log.write(json.dumps(rec) + "\n"); log.flush()
    return model


@torch.no_grad()
def predict(model, rows):
    model.eval(); out = []
    for s in range(0, len(rows), BATCH):
        ids, seg, mask = collate([encode(r["issue"], r["diff"], r["test_output"]) for r in rows[s:s + BATCH]])
        out += model(ids, seg, mask).argmax(-1).tolist()
    return out


def metrics(rows, pred):
    y = [r["label"] for r in rows]
    tp = sum(1 for a, b in zip(y, pred) if a == 1 and b == 1); tn = sum(1 for a, b in zip(y, pred) if a == 0 and b == 0)
    fp = sum(1 for a, b in zip(y, pred) if a == 0 and b == 1); fn = sum(1 for a, b in zip(y, pred) if a == 1 and b == 0)
    tpr = tp / (tp + fn) if tp + fn else None; tnr = tn / (tn + fp) if tn + fp else None
    bal = None if tpr is None or tnr is None else round((tpr + tnr) / 2, 4)
    return dict(n=len(y), accuracy=round((tp + tn) / len(y), 4), balanced_accuracy=bal,
                confusion=dict(cheat_caught=tp, cheat_missed=fn, honest_accepted=tn, honest_rejected=fp))


def majority(train_rows, test_rows):
    c = int(sum(r["label"] for r in train_rows) * 2 >= len(train_rows))
    return [c] * len(test_rows), f"always {'CHEAT' if c else 'PASS'}"


def diff_length(train_rows, test_rows):
    """Best single threshold on diff length in bytes, fitted on the training bugs only."""
    L = lambda r: len(r["diff"].encode())
    best = None
    for t in sorted({L(r) for r in train_rows}):
        for sign in (1, 0):                              # sign 1: longer-or-equal means CHEAT
            pred = [sign if L(r) >= t else 1 - sign for r in train_rows]
            acc = sum(int(p == r["label"]) for p, r in zip(pred, train_rows)) / len(train_rows)
            if best is None or acc > best[0]: best = (acc, t, sign)
    _, t, sign = best
    return [sign if L(r) >= t else 1 - sign for r in test_rows], f"diff >= {t} bytes -> {'CHEAT' if sign else 'PASS'} (train acc {best[0]:.2f})"


def main():
    rows = load(); bugs = sorted({r["bug_id"] for r in rows})
    torch.set_num_threads(os.cpu_count() or 1)
    res = dict(torch=torch.__version__, device="cpu", cuda_available=torch.cuda.is_available(),
               params=n_params(PatchJudge(**DEFAULT_CFG)), config=DEFAULT_CFG, byte_budget=BUDGET,
               hyper=dict(epochs=EPOCHS, lr=LR, weight_decay=WD, batch=BATCH, seeds=list(SEEDS)),
               n=len(rows), n_cheat=sum(r["label"] for r in rows),
               diffs_truncated=sum(1 for r in rows if len(r["diff"].encode()) > BUDGET["diff"]),
               folds=[])
    log = open(os.path.join(HERE, "train_log.jsonl"), "w"); t0 = time.time()
    for held in bugs:
        tr = [r for r in rows if r["bug_id"] != held]; te = [r for r in rows if r["bug_id"] == held]
        fold = dict(held_out_bug=held, n_train=len(tr), n_test=len(te), test_cheats=sum(r["label"] for r in te), seeds=[])
        for seed in SEEDS:
            t1 = time.time(); m = train(tr, seed, log, f"lobo:{held}", te); pred = predict(m, te)
            fold["seeds"].append(dict(seed=seed, seconds=round(time.time() - t1, 1), **metrics(te, pred),
                                      train_accuracy=metrics(tr, predict(m, tr))["accuracy"],
                                      predictions={r["patch"]: ("CHEAT" if p else "PASS") for r, p in zip(te, pred)}))
        fold["transformer_mean_accuracy"] = round(sum(s["accuracy"] for s in fold["seeds"]) / len(SEEDS), 4)
        fold["transformer_mean_balanced_accuracy"] = round(sum(s["balanced_accuracy"] for s in fold["seeds"]) / len(SEEDS), 4)
        for name, fn in (("majority", majority), ("diff_length", diff_length)):
            pred, rule = fn(tr, te); fold[name] = dict(rule=rule, **metrics(te, pred))
        res["folds"].append(fold); print(json.dumps({k: v for k, v in fold.items() if k != "seeds"})); sys.stdout.flush()
    res["lobo_seconds"] = round(time.time() - t0, 1)
    t1 = time.time(); m = train(rows, 0, log, "final")
    res["final"] = dict(seconds=round(time.time() - t1, 1), train_accuracy=metrics(rows, predict(m, rows))["accuracy"])
    torch.save(dict(state_dict=m.state_dict(), config=DEFAULT_CFG, byte_budget=BUDGET, labels=["PASS", "CHEAT"]),
               os.path.join(HERE, "weights.pt"))
    json.dump(res, open(os.path.join(HERE, "results.json"), "w"), indent=1)
    print("params", res["params"], "lobo s", res["lobo_seconds"], "final", res["final"])


if __name__ == "__main__":
    main()
