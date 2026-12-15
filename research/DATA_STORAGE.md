# Persistent VINNet storage — D12 (#32)

## Architecture
GitHub VINNet: code, tests, aggregate reports, manifests without individual identifiers.
Hugging Face dataset repository <owner>/VINNet-Datasets: private by default, owner-provisioned. Store approved normalized Parquet shards, not unfiltered source archives. Hugging Face model repository <owner>/VINNet-Models: optional later, only approved derived artifacts. No paid plan assumed; verify quotas and terms first.

## Layout
```
normalized/<source>/<revision>/part-*.parquet
catalogs/<source>/<revision>/part-*.parquet
patterns/<source>/<revision>/part-*.parquet
manifests/<snapshot>.json
licenses/<source>.md
```
Reserved evaluation data requires separate access-controlled storage, not merely a directory in the training repository. Keep NZ and UA July-August 2026 locked. Quarantine and original archives remain local/private unless specifically authorized.

## Data contract
Full VIN is allowed in approved private normalized storage only after source-specific storage/processing/transfer rights and privacy review. No owner names, addresses, contacts, registration identifiers or free-text listings. Separate full VIN, VIN prefix, chassis/frame and pattern namespaces. Preserve source revision, field-level evidence, market and year semantics, conflict flags. Unknown remains null. Use Parquet ZSTD, target 64–128 MiB shards, DuckDB for local queries. No global exact VIN index required for offline release.

Manifest: schema_version, snapshot_id, created_utc, source_id, source_revision, license_url, rights_review, destination, split, relative_path, sha256, bytes, row_count, identifier_type, builder_commit. Hash every shard; immutable revisions; verify after download. Keep secrets outside Git and use scoped tokens. No public release without separate redistribution review; private hosting does not cure missing rights.

## Execution
1. Owner creates private dataset repository and supplies repository ID (not token in chat).
2. Configure scoped HF_TOKEN securely in execution environment.
3. Test synthetic Parquet upload/download and hash parity, no real VIN.
4. Review UA source terms/privacy and destination eligibility; exclude Cars.com and Drom pending rights. Do not upload reserved evaluation records to training repository.
5. Build approved normalized shards and manifest; upload only after gates pass. Verify remote revision, counts and hashes. Record aggregate report D12.md.
6. Resume D02–D11 with persistent checkpoints. Publish compact SQLite/ONNX only after derived artifact rights and quality review.

Status: design only; no remote dataset created, no uploads performed. Owner must provision storage. 
