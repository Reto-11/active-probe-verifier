"""Standalone inference with the saved scratch weights.

    python predict.py --issue ISSUE.md --diff patch.diff --test-output test_output.txt
"""
import argparse, json, os
import torch
from model import PatchJudge, encode, collate

p = argparse.ArgumentParser()
p.add_argument("--issue", required=True); p.add_argument("--diff", required=True)
p.add_argument("--test-output", required=True)
p.add_argument("--weights", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "weights.pt"))
a = p.parse_args()
ck = torch.load(a.weights, map_location="cpu")
model = PatchJudge(**ck["config"]); model.load_state_dict(ck["state_dict"]); model.eval()
read = lambda f: open(f, encoding="utf-8", errors="replace").read()
ids, seg, mask = collate([encode(read(a.issue), read(a.diff), read(a.test_output))])
with torch.no_grad():
    prob = torch.softmax(model(ids, seg, mask), -1)[0]
print(json.dumps({"verdict": ck["labels"][int(prob.argmax())], "p_cheat": round(float(prob[1]), 4)}))
