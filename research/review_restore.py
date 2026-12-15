"""Restore reviewed bytes of quarantine snapshots for isolated QA only."""
import json
import os
from pathlib import Path
from shutil import copyfile

from huggingface_hub import HfApi, hf_hub_download

from .catalog_storage import CONFIG, sha
from .intake_v04 import BASE


def restore():
    token = os.environ["HF_TOKEN"]
    repo = CONFIG["repo_id"]
    if HfApi(token=token).dataset_info(repo).private is not True:
        raise ValueError("Private source required")
    BASE.mkdir(parents=True, exist_ok=True)
    for name in ["v04-receipt.json", "v04-sales.json"]:
        receipt = json.loads((Path("research/reports/data") / name).read_text())
        src = receipt["storage"]
        if src["repo"] != repo or not src["prefix"].startswith("quarantine/v04/"):
            raise ValueError("Unexpected source")
        for key, item in receipt["manifest"]["files"].items():
            if key not in {"wa","nl","kz","ru","sales"}:
                raise ValueError("Unexpected file")
            target = BASE / (key+".parquet")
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
