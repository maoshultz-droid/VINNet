"""Local UA pair ranking. No network or serial digits at prediction time."""
from collections import Counter, defaultdict
import json
import re
import argparse
import hashlib
from pathlib import Path
import time
import resource

from catboost import CatBoostClassifier
import numpy as np
import pyarrow.parquet as pq

if __package__:
    from .training_v07 import ROOT
else:
    ROOT = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(name):
    path = ROOT / (name + ".parquet")
    manifest = json.loads((ROOT/"split.json").read_text())
    if manifest["source"] != "ua_mvs" or manifest["overlap"] or sha(path) != manifest["splits"][name]["sha256"]:
        raise ValueError("Unverified training input")
    return zip(*[c.to_pylist() for c in pq.read_table(path).columns])


def masks(family, code, use_year):
    yield family
    if use_year:
        yield family + code
    for i in range(3,8):
        yield family[:i]+"*"+family[i+1:]
    yield family[:3]


def index(rows, use_year=True):
    counts = defaultdict(Counter)
    for family, code, make, model, n in rows:
        for key in masks(family,code,use_year):
            counts[key][make,model] += n
    return {key:(c.total(),c.most_common(1)[0][0],c) for key,c in counts.items()}


def candidates(lookup, family, code, use_year, extra=()):
    groups = [lookup.get(key) for key in masks(family,code,use_year)]
    groups[-1:-1] = extra
    labels = sorted({g[1] for g in groups[:-1] if g})
    for label in labels:
        features = []
        for g in groups:
            if g is None:
                features.extend([0]*5)
            else:
                n, best, counts = g
                features.extend([n,len(counts),counts[label]/n,counts[best]/n,int(label==best)])
        yield label, features


def examples(lookup, rows, use_year, generator=candidates):
    truth = defaultdict(Counter)
    for f,c,a,b,n in rows:
        truth[f,c][a,b] += n
    features, pairs, hits, weights = [], [], [], []
    for key, counts in truth.items():
        for label, x in generator(lookup,*key,use_year):
            features.append(x)
            pairs.append((key,label))
            hits.append(counts[label])
            weights.append(counts.total())
    return truth,pairs,np.asarray(features,dtype=np.float32),np.asarray(hits),np.asarray(weights)


def predict(model, examples):
    truth, pairs, x, _, _ = examples
    winners = {}
    for (key,label),prob in zip(pairs,model.predict_proba(x,thread_count=4)[:,1]):
        if key not in winners or prob > winners[key][0]:
            winners[key] = (float(prob),label)
    return truth,winners


def curve(truth,winners):
    # Combine tied scores before setting thresholds.
    groups = defaultdict(Counter)
    for k,(score,label) in winners.items():
        c = truth[k]
        groups[score].update(answers=c.total(),correct=c[label],
                             evaluable=sum(n for pair,n in c.items() if None not in pair))
    counts = Counter()
    for score in sorted(groups,reverse=True):
        counts.update(groups[score])
        yield score,counts.copy()


def choose(truth,winners,target):
    cutoff = 1.01
    for score,counts in curve(truth,winners):
        if counts["evaluable"]>=1000 and counts["correct"]>=target*counts["evaluable"]:
            cutoff = score
    return cutoff


def metrics(truth,winners,cutoff):
    total = sum(c.total() for c in truth.values())
    known = sum(n for c in truth.values() for pair,n in c.items() if None not in pair)
    counts = Counter(answers=0,correct=0,evaluable=0)
    for score,current in curve(truth,winners):
        if score < cutoff:
            break
        counts=current
    return dict(counts,total=total,known=known,coverage=counts["answers"]/total,
                precision=counts["correct"]/counts["evaluable"] if counts["evaluable"] else None,
                recall=counts["correct"]/known if known else None)


def train(use_year):
    start = time.monotonic()
    tag = "with10" if use_year else "eight"
    lookup = index(read("train"),use_year)
    _,_,x,hits,w = examples(lookup,read("fit"),use_year)
    model = CatBoostClassifier(loss_function="CrossEntropy",iterations=180,depth=6,
        random_seed=17,thread_count=4,learning_rate=0.09,verbose=False,allow_writing_files=False)
    model.fit(x,hits/w,sample_weight=w)
    path = ROOT/(tag+".cbm")
    model.save_model(str(path))
    truth,winners = predict(model,examples(lookup,read("calibration"),use_year))
    threshold = choose(truth,winners,0.97)
    strict = choose(truth,winners,0.975)
    report = dict(sha256=sha(path),bytes=path.stat().st_size,cutoff=threshold,strict_cutoff=strict,
                  calibration=metrics(truth,winners,threshold))
    # Score the reloaded artifact with a frozen policy.
    replay = CatBoostClassifier()
    replay.load_model(str(path))
    truth,winners = predict(replay,examples(lookup,read("test"),use_year))
    report["test"]=metrics(truth,winners,threshold)
    novel={k:v for k,v in truth.items() if k[0] not in lookup}
    report["novel"]=metrics(novel,{k:v for k,v in winners.items() if k in novel},threshold)
    report["seconds"]=round(time.monotonic()-start,2)
    report["peak_KiB"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print(tag,report,flush=True)
    return report


class Decoder:
    """Offline experiment for Ukrainian registration labels only."""

    def __init__(self, strict=False):
        policy=json.loads((ROOT/"policy.json").read_text())
        tag=policy["selected"]
        self.use_year=tag=="with10"
        path=ROOT/(tag+".cbm")
        if sha(path)!=policy[tag]["sha256"]:
            raise ValueError("Model hash mismatch")
        self.lookup=index(read("train"),self.use_year)
        self.model=CatBoostClassifier()
        self.model.load_model(str(path))
        self.cutoff=policy[tag]["strict_cutoff" if strict else "cutoff"]

    def decode(self,prefix):
        if not re.fullmatch("[A-HJ-NPR-Z0-9]{10}",prefix):
            raise ValueError("Expected uppercase VIN10")
        options=list(candidates(self.lookup,prefix[:8],prefix[9],self.use_year))
        if not options:
            return None
        labels,x=zip(*options)
        scores=self.model.predict_proba(np.asarray(x,dtype=np.float32),thread_count=1)[:,1]
        best=int(scores.argmax())
        return labels[best] if scores[best]>=self.cutoff else None


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prefix",nargs="?")
    parser.add_argument("--strict",action="store_true")
    parser.add_argument("--train",action="store_true")
    args=parser.parse_args()
    if args.train and __package__ and not args.prefix:
        result={"with10":train(True),"eight":train(False)}
        result["selected"]=max(result,key=lambda k:result[k]["calibration"]["coverage"])
        (ROOT/"policy.json").write_text(json.dumps(result,indent=2))
    elif args.prefix and not args.train:
        print(json.dumps(Decoder(args.strict).decode(args.prefix),ensure_ascii=False))
    else:
        parser.error("Provide VIN10 for inference or use the training module with --train")
