"""Stage only trusted inference files for the private Compose deployment."""

import shutil
from pathlib import Path

ROOT = Path("data/processed")
ARTIFACTS = {
    "": "us.db wmi.db",
    "v07": "split.json train.parquet fit.parquet",
    "v08": "policy.json fields.parquet technical.json catboost.pkl masks.pkl",
    "v09": "policy.json catboost.pkl masks.pkl",
    "v10": "combined.json make.pkl pair.pkl",
    "v11": "specialist_policy.json fields.parquet tech_policy.json cc.cbm fuel.cbm",
    "v12": "confidence.json engines.parquet fields.parquet tech_policy.json manufacture_year.cbm labels.json pair.pt",
    "v13": "policy.json year.cbm",
    "v14": "pair.cbm",
    "v15": "stack.cbm",
    "v16": "policy.json sweep.json asia.cbm na.cbm eu.cbm",
}


def stage(source=ROOT, destination=Path("data/staging/runtime")):
    files = [
        Path(folder) / name
        for folder, names in ARTIFACTS.items()
        for name in names.split()
    ]
    for path in files:
        if not (source / path).is_file():
            raise FileNotFoundError(source / path)
    destination.mkdir(mode=0o700, parents=True, exist_ok=False)
    # The container UID can traverse the mounted subtree only.
    for path in files:
        target = destination / "processed" / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / path, target)
        target.chmod(0o444)
        target.parent.chmod(0o755)
    optional = source / "descriptor-v1.sqlite"
    if optional.is_file():
        index = destination / "processed" / optional.name
        shutil.copyfile(optional, index)
        index.chmod(0o444)
    print(f"Staged {len(files)} inference files")


if __name__ == "__main__":
    stage()
