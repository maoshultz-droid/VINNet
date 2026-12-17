"""Offline UA character Transformer benchmark."""

import json
from collections import Counter
from itertools import chain
import torch
from torch import nn
from .chars_v10 import ABC, base, collapse

OUT = base.ROOT.parent / "v12"


def tokens(keys):
    return torch.tensor(
        [[i * len(ABC) + ABC.index(ch) for i, ch in enumerate(f + c)] for f, c in keys]
    )


class Network(nn.Module):
    def __init__(self, classes):
        super().__init__()
        self.encoder = nn.Sequential(
            nn.Embedding(9 * len(ABC), 32),
            nn.TransformerEncoderLayer(32, 2, 64, dropout=0.05, batch_first=True),
            nn.Flatten(),
            nn.Linear(288, classes),
        )

    def forward(self, x):
        return self.encoder(x)


@torch.no_grad()
def predict(net, labels, truth):
    keys = list(truth)
    result = {}
    for i in range(0, len(keys), 512):
        batch = keys[i : i + 512]
        score, idx = net(tokens(batch)).softmax(1).max(1)
        for k, p, j in zip(batch, score.tolist(), idx.tolist()):
            if j < len(labels):
                result[k] = (p, labels[j])
    return result


def run():
    OUT.mkdir(exist_ok=True)
    torch.manual_seed(17)
    torch.set_num_threads(2)
    rows = list(chain(base.read("train"), base.read("fit")))
    freq = Counter()
    for f, c, a, b, n in rows:
        freq[a, b] += n
    labels = [label for label, _ in freq.most_common(500)]
    ids = {label: i for i, label in enumerate(labels)}
    x = tokens((r[0], r[1]) for r in rows)
    y = torch.tensor([ids.get((a, b), len(ids)) for f, c, a, b, n in rows])
    w = torch.tensor([n**0.5 for *_, n in rows])
    net = Network(len(ids) + 1)
    opt = torch.optim.AdamW(net.parameters(), lr=0.003)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(opt, 16)
    for epoch in range(16):
        for i in torch.randperm(len(rows)).split(512):
            loss = nn.functional.cross_entropy(net(x[i]), y[i], reduction="none")
            opt.zero_grad()
            ((loss * w[i]).sum() / w[i].sum()).backward()
            opt.step()
        schedule.step()
        print(epoch + 1, flush=True)
    torch.save(net.state_dict(), OUT / "pair.pt")
    (OUT / "labels.json").write_text(json.dumps(labels))
    net.eval()
    report = {}
    for split in ("calibration", "test"):
        truth = collapse(base.read(split), False)
        winners = predict(net, labels, truth)
        if split == "calibration":
            cutoff = base.choose(truth, winners, 0.98)
            report["cutoff"] = cutoff
            (OUT / "threshold.json").write_text(json.dumps(report))
        report[split] = base.metrics(truth, winners, cutoff)
    (OUT / "transformer.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    run()
