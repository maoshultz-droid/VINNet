"""Replay frozen CatBoost artifacts and compare policies at calibration targets."""
import json
from time import perf_counter

import numpy as np
from catboost import CatBoostClassifier

from .catalog_storage import sha
from .ranker_v07 import ROOT, candidates, choose, examples, index, metrics, predict, read


def evaluate(tag, policy):
    use_year = tag=="with10"
    path = ROOT/(tag+".cbm")
    if sha(path)!=policy[tag]["sha256"]:
        raise ValueError("Artifact mismatch")
    model=CatBoostClassifier()
    model.load_model(str(path))
    lookup=index(read("train"),use_year)
    calibration=predict(model,examples(lookup,read("calibration"),use_year))
    thresholds={str(target):choose(*calibration,target) for target in (.95,.97,.975,.98,.99)}
    if thresholds["0.97"]!=policy[tag]["cutoff"]:
        raise ValueError("Policy drift")
    truth,winners=predict(model,examples(lookup,read("test"),use_year))
    curve={k:dict(cutoff=t,**metrics(truth,winners,t)) for k,t in thresholds.items()}
    if metrics(truth,winners,thresholds["0.97"])!=policy[tag]["test"]:
        raise ValueError("Evaluation drift")
    # Compare per-call inference to batch replay over a deterministic subset.
    timings=[]
    for f,c in list(winners)[::40]:
        start=perf_counter()
        labels,x=zip(*candidates(lookup,f,c,use_year))
        scores=model.predict_proba(np.asarray(x,dtype=np.float32),thread_count=1)[:,1]
        i=int(scores.argmax())
        timings.append((perf_counter()-start)*1e6)
        score,label=winners[f,c]
        if labels[i]!=label or abs(score-scores[i])>1e-10:
            raise ValueError("Single prediction drift")
    return dict(curve=curve,individual_checks=len(timings),median_us=float(np.median(timings)),
                p95_us=float(np.percentile(timings,95)))


if __name__=="__main__":
    policy=json.loads((ROOT/"policy.json").read_text())
    print(json.dumps({tag:evaluate(tag,policy) for tag in ("with10","eight")},indent=2))
