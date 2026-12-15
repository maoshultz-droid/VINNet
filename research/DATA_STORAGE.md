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

## Catalog execution

The [verified checkpoint](reports/data/DATA_ACQUISITION_SUMMARY.md) has three explicit SHA-256 exceptions in storage_config.catalog_pins for aggregate UK, projected NL and [grouped UA](reports/data/UA_REFRESH.md) catalogs. allow_real_upload remains false for general datasets. No code path for training, quarantine or holdouts is enabled by these exceptions.

Run `python -m research.catalog_storage uk --upload` or substitute `nl`. The builder accepts only pinned source bytes, checks the exact header, preserves token strings and removes identical tuples. It targets 96 MiB ZSTD shards with a 128 MiB ceiling. It materializes these small catalog inputs in RAM. Use a streaming projection for larger sources before extending the allowlist.

Re-run after interruption. Partial source downloads request the missing range and verify the whole file. HF handles content-addressed transfer retries. A parent-commit check protects the atomic manifest, license and shard commit. Existing snapshots are read back and verified. New source revisions require a new reviewed hash in both registry and config. Do not replace a pin to bypass unexpected source drift. Restore historical snapshots with their matching builder checkout and --revision. No large interrupted HF upload was tested.

Current paths use catalogs/models and catalogs/homologations. Reserve catalogs/{manufacturers,generations,engines,transmissions}, patterns/{wmi,vds,vin_masks} and normalized/{ukraine,usa,europe,russia,cis,china,japan,korea,other} for future approved revisions. No placeholder records.
