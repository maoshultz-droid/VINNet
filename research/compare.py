"""Bounded closed-output baselines on an approved local manifest."""
import hashlib
import json
import pickle
import resource
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
from catboost import CatBoostClassifier
from sklearn.metrics import f1_score
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import OneHotEncoder

from .canonical import OUT


def metrics(y, pred, conf):
    y, pred, conf = np.asarray(y), np.asarray(pred), np.asarray(conf)
    ok = y == pred
    covered = pred != ""
    ece = 0.
    bins = np.minimum((conf*10).astype(int),9)
    for b in range(10):
        mask = covered & (bins == b)
        if mask.any():
            ece += abs(ok[mask].sum()-conf[mask].sum())
    return dict(n=len(y), accuracy=float(ok.mean()), coverage=float(covered.mean()),
                conditional=float(ok[covered].mean()) if covered.any() else None,
                macro_f1=float(f1_score(y,pred,labels=np.union1d(y,pred[covered]),
                                        average="macro",zero_division=0)),
                ece=ece/int(covered.sum()) if covered.any() else None)


def fit(method, pairs):
    if method in ("frequency","wmi","mask"):
        width = {"frequency":0,"wmi":3,"mask":8}[method]
        counts = defaultdict(Counter)
        for x,y in pairs:
            counts[x[:width]][y] += 1
        table = {x:(c.most_common(1)[0][0],max(c.values())/c.total())
                 for x,c in counts.items()}
        def predict(xs):
            return tuple(zip(*(table.get(x[:width],("",0.)) for x in xs)))
        return predict, len(pickle.dumps(table))
    # Bound model vocabulary and tree cost. Retain rare truths at evaluation.
    top = {k for k,_ in Counter(y for _,y in pairs).most_common(16)}
    x,y = zip(*[(list(x),y) for x,y in pairs if y in top])
    encoder = OneHotEncoder(handle_unknown="ignore",sparse_output=False,dtype=np.float32)
    matrix = encoder.fit_transform(x)
    if method == "cat":
        model = CatBoostClassifier(iterations=30, depth=5, thread_count=2,
                                   verbose=False, random_seed=42, allow_writing_files=False)
    else:
        model = MLPClassifier(hidden_layer_sizes=(48,), max_iter=16,
                              batch_size=256, random_state=42, early_stopping=True)
    model.fit(matrix, np.array(y))
    def predict(xs):
        matrix = encoder.transform(list(map(list,xs)))
        opts = {"thread_count":2} if method == "cat" else {}
        p = model.predict_proba(matrix, **opts)
        return model.classes_[p.argmax(1)], p.max(1)
    return predict, len(pickle.dumps((encoder, model)))


def compare():
    path = OUT/"split.parquet"
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != json.loads(Path("research/reports/R06.json").read_text())["sha256"]:
        raise ValueError("manifest not approved")
    rows = pq.read_table(path).to_pylist()
    result = {}
    for field in ["make","body","fuel","model","year"]:
        groups = defaultdict(list)
        for r in rows:
            if r[field] is not None:
                groups[r["group"]].append((r["family"],str(r[field])))
        for name in ["frequency","wmi","mask","cat","mlp"]:
            start = time.perf_counter()
            predict, size = fit(name,groups["train"])
            stats = dict(bytes=size,fit_s=time.perf_counter()-start)
            for g in ["temporal","unseen"]:
                xs,y = zip(*groups[g])
                start = time.perf_counter()
                pred,conf = predict(xs)
                elapsed = time.perf_counter()-start
                stats[g] = metrics(y,pred,conf)
                stats[g]["batch_us_per_row"] = elapsed*1e6/len(xs)
            result[field+"."+name] = stats
            print(field,name,round(stats["temporal"]["accuracy"],4),
                  round(stats["unseen"]["accuracy"],4),flush=True)
    result["peak_KiB"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print(result["peak_KiB"])
    Path("research/reports/R07.json").write_text(json.dumps(result,indent=2)+"\n")


if __name__ == "__main__":
    compare()
