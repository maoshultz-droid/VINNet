# VINNet Data Acquisition v0.3 — PARTIAL

Latest experiment [v0.7 merge and UA training](V07.md).

Latest update [v0.6 prefix discovery](V06.md). Previous [v0.5 Asia and Canada](V05.md). Previous [v0.4 private acquisition and quality results](V04.md). Earlier v0.3 checkpoint below.

[Stages](DATA_STATUS.md) · [Rights matrix and endpoints](../../source_registry_v03.json) · [Draft PR #1](https://github.com/maoshultz-droid/VINNet/pull/1)

## Private storage — PASS

Authenticated metadata confirmed private access. All four Parquet files were downloaded by revision and SHA-256 verified. All three catalog shards also passed row count and schema checks. HF reported 1,219,197 bytes used. Account quota unknown. Three license notes and three immutable JSON manifests accompany the catalog files. Receipts contain exact paths, source and shard hashes, builder commit and field completeness.

| Private revision | Input | Stored | ZSTD bytes | Terms and receipt |
|---|---:|---:|---:|---|
| [Synthetic](https://huggingface.co/datasets/Mao2/VINNet-Datasets/tree/c71e7616cd64762a8c86a56027ac5dec81e6f5f3) | 2 | 2 | 815 | [Check](storage-check.json) |
| [DfT/DVLA GB](https://huggingface.co/datasets/Mao2/VINNet-Datasets/tree/41c61a8760f1a713825bc1a2d277c87e4b8c0e65) | 91,580 groups / 9,687,894 bytes | 91,580 | 1,101,259 | [OGL v3](uk.json) |
| [RDW NL](https://huggingface.co/datasets/Mao2/VINNet-Datasets/tree/622c792a3c6bd91a3c9f9066812712451f52ed52) | 1,000 rows / 65,466 bytes | 847 unique tuples | 19,971 | [Public Domain metadata](nl.json) |
| [MVS UA](https://huggingface.co/datasets/Mao2/VINNet-Datasets/tree/7621778ef772ff9076c3d90befdbe4ea7001725a) | 3,511,464 represented vehicles | 28,120 groups | 97,152 | [CC BY, attribution and receipt](ua.json) |

Contains public sector information licensed under the Open Government Licence v3.0. Source DfT/DVLA df_VEH0270. Small final shards are below 64 MiB. No raw archives, holdouts, full VINs or owner fields transferred.

## Coverage and limitations — PARTIAL

- GB has 867 distinct make labels, 49,064 raw make/model pairs and 12,946 pairs with multiple fuel/engine-band combinations. 14,839 rows say MODEL MISSING. Annual columns 2015–2025 preserve source tokens including suppression. Engine bands cannot establish exact displacement.
- NL has 105 make labels, 428 raw pairs including a missing model and 124 pairs with multiple variant/version/displacement combinations. Exact tuple deduplication discards observation frequencies. Neither market establishes production country or intended market.
- [Local normalization](join.json) produced 1,609,414 field observations and 34 three-way candidate label matches. No confirmed generation count, vehicle join precision or equipment inference. [D04](D04.md) and [D09](D09.md) describe key checks.
- [US](D03.md) local public rule research only, ZIP 76,760,016 bytes, projected additional Parquet 441,319 bytes. Manufacturer submissions require separate downstream review. [NZTA](nz.json) held out, first 8,388,468 complete CSV bytes only. Nonempty technical fields may include sentinel values. Neither source entered the catalog repository.
- [Ukraine](D02.md) retains the [R10](../R10.md) baseline of 5,238,714 screened unique VINs and 4,200,463 training vehicles. [Fresh local replay](UA_REFRESH.md) reproduced both counts using six SHA-verified archives. CC BY alone does not resolve potential individual linkage and cross-border processing. July/August 2026 locked.
- [Russia/CIS regulation and 40 year-code entries](D04.md), [UAZ](D06.md), [China](D05.md) and [listings](D07.md) remain incomplete. Search strings included «ОТТС УАЗ Lada ГАЗ реестр ЕАЭС», «одобрение типа транспортного средства», 道路机动车辆生产企业及产品, 自動車 型式 指定 一覧 and 자동차 제원. Search responses provided no usable result list. Official publisher pages were checked directly. Brazilian SENATRAN lists a make/model resource, no verified download. No new eligible academic, Kaggle or marketplace sample.

## Training — BLOCKED

Zero new eligible full VINs. No measured incremental VIN-family coverage vs R10. Prioritize lawful UA transfer review, EAEU approvals and permitted OEM/MIIT documents. Resolve derivative rights for vPIC and validate joins independently before considering training. No weights, release or merge.

## Reproduction

Python 3.12, writable venv, 4 CPU quota, 32 GiB RAM, initially 60 GiB free. Earlier GB/NL knowledge build 6.39 s, peak RSS 769,320 KiB. Full suite 47 passed, one third-party AnyIO deprecation warning. Read-only user site required a venv. Use a writable HF_HOME and scoped HF_TOKEN.

```bash
python -m pip install -e '.[dev,scale,experiments]'
pytest -q
python -m research.source_registry_v03 research/source_registry_v03.json
python -m research.data_probe_v03 --source uk_dft_vehicle_stats --max-bytes 1048576 --max-rows 100 --out data/reports/dft-veh0270-sample.json
python -m research.catalog_storage uk --revision 41c61a8760f1a713825bc1a2d277c87e4b8c0e65
python -m research.catalog_storage nl --revision 622c792a3c6bd91a3c9f9066812712451f52ed52
python -m research.catalog_storage ua --revision 7621778ef772ff9076c3d90befdbe4ea7001725a
python -m research.knowledge
python -m research.nz_audit
python -m research.vpic
python -m research.vpic_extra
```

Use the pinned HF versions for exact replay. Live RDW and ArcGIS results can drift. See [storage procedure](../../DATA_STORAGE.md) for writes.
