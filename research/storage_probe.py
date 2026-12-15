"""Opt-in synthetic-only storage roundtrip. Never reads real vehicle data."""
import hashlib
import json
import os
import tempfile
import uuid
from pathlib import Path

from huggingface_hub import HfApi, hf_hub_download
import pyarrow as pa
import pyarrow.parquet as pq


def main():
    config = json.loads(Path("research/storage_config.json").read_text())
    token = os.environ.get("HF_TOKEN")
    if not token:
        raise SystemExit("HF_TOKEN missing")
    repo = config["repo_id"]
    api = HfApi(token=token)
    info = api.repo_info(repo, repo_type="dataset")
    if info.private is not True:
        raise SystemExit("Refusing probe: destination is not private")
    path = "_checks/synthetic/" + uuid.uuid4().hex + ".parquet"
    with tempfile.TemporaryDirectory() as tmp:
        local = Path(tmp) / "synthetic.parquet"
        pq.write_table(pa.table({"synthetic_id": [1, 2], "make": ["TEST_A", "TEST_B"]}), local, compression="zstd")
        digest = hashlib.sha256(local.read_bytes()).hexdigest()
        commit = api.upload_file(path_or_fileobj=local, path_in_repo=path, repo_id=repo, repo_type="dataset", commit_message="Synthetic storage roundtrip")
        downloaded = hf_hub_download(repo, path, repo_type="dataset", revision=commit.oid, token=token, cache_dir=tmp)
        if hashlib.sha256(Path(downloaded).read_bytes()).hexdigest() != digest:
            raise SystemExit("Checksum mismatch")
        print(json.dumps({"repo_id": repo, "private": True, "synthetic_only": True, "rows": 2, "sha256": digest, "revision": commit.oid, "path": path, "roundtrip": "PASS"}))


if __name__ == "__main__":
    main()
