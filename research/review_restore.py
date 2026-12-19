"""Restore reviewed bytes of quarantine snapshots for isolated QA only."""
import json
import os
from pathlib import Path
from shutil import copyfile

from huggingface_hub import HfApi, hf_hub_download

from .catalog_storage import CONFIG, sha
from .intake_v04 import BASE, REVIEW_KEYS, review_dir


def restore():
    token = os.environ["HF_TOKEN"]
    repo = CONFIG["repo_id"]
    if HfApi(token=token).dataset_info(repo).private is not True:
        raise ValueError("Private source required")
    BASE.mkdir(parents=True, exist_ok=True)
    for name in ["v04-receipt.json", "v04-sales.json","v05-receipt.json","v06-receipt.json","v13-receipt.json","v14-receipt.json","v15-receipt.json"]:
        receipt = json.loads((Path("research/reports/data") / name).read_text())
        src = receipt["storage"]
        version = name[:3]
        base = review_dir(version)
        base.mkdir(parents=True,exist_ok=True)
        if version == "v13":
            (base / "manifest.json").write_text(json.dumps(receipt["manifest"], indent=2))
        if src["repo"] != repo or not src["prefix"].startswith(f"quarantine/{version}/"):
            raise ValueError("Unexpected source")
        for key, item in receipt["manifest"]["files"].items():
            if key not in REVIEW_KEYS[version]:
                raise ValueError("Unexpected file")
            if version == "v14":
                meta = dict(source=receipt["manifest"]["sources"][key], file=item)
                (base / (key + ".json")).write_text(json.dumps(meta, indent=2))
            target = base / (key+".parquet")
            if target.exists():
                if sha(target) != item["sha256"]:
                    raise ValueError("Existing local version differs")
                continue
            cached = Path(hf_hub_download(repo, src["prefix"]+target.name,
                          revision=src["revision"], repo_type="dataset", token=token))
            if sha(cached) != item["sha256"]:
                raise ValueError("Remote digest mismatch")
            copyfile(cached,target)


if __name__ == "__main__":
    restore()
