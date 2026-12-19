# VINNet Research v0.2 — 2026-12-15 UTC

[2.6 private technical catalog and position study](data/V26.md). Review only.

[2.5 technical rankers](data/V25.md) evaluated on development data. No serving change.

[2.4 technical audit](data/V24.md) includes power availability and an electric displacement guard experiment. Runtime unchanged.

[2.3 temporal check](data/V23.md) completed. July–August 2026 consumed, no tuning. Primary coverage missed 80%. Hold rollout.

[2.2 expanded families](data/V22.md) reached the provisional standalone family target. Independent validation pending.

[2.1 family decoder](data/V21.md) is opt-in. Exact-pair performance unchanged.

[2.0 candidate experiment](data/V20.md) completed. Keep service 1.8.

Latest [1.9 audit](data/V19.md) and [development plan](../ROADMAP_v1.9.md).

Latest experiment [v1.8 local feedback queue](data/V18.md). [Private Docker deployment](data/DOCKER.md). [RAM benchmark](data/RAM.md).

[Roadmap](../ROADMAP_v0.2.md) · [R10](R10.md) · [#10](https://github.com/maoshultz-droid/VINNet/issues/10)

R10 scaling complete, LCV class verification partial. 4,200,463 training
vehicles. Joint coverage on 198,037 later vehicles: v0.1 40.04%, model95
61.02%, model98 54.76%. Precision among evaluable answers 97.08%, 96.83%
and 97.32% respectively. R10 contains local build and replay commands.
No published weights. No model predictions for 7,898 novel-family vehicles.
Keep July–August 2026 locked. [R11](R11.md) partial: NZ 925 labeled prefixes reserved,
no new full VIN source. [R11 commit](https://github.com/maoshultz-droid/VINNet/commit/30148555b5c2a9b9d233e3006458a6deff61a4bd).

[R12](R12.md) · [#12](https://github.com/maoshultz-droid/VINNet/issues/12)
experiment complete. Adaptive covers 64.92% at 96.12% joint precision,
including 2,528 correct novel-family pairs. Strict covers 59.92% at 96.87%.
Opt-in only. Rebuild with python -m research.mask_fit, then mask_eval and
mask_replay per R12. [R13](R13.md) · [#13](https://github.com/maoshultz-droid/VINNet/issues/13)
UA manufacture-year candidate coverage 70.73%, exact 67.66%, within one
97.90% among answers. US model year agreed on 12 partial API probes.
[R14](R14.md) · [#14](https://github.com/maoshultz-droid/VINNet/issues/14) US subset: 595,808 patterns, 19/19 known models matched on partial probes. [R13 commit](https://github.com/maoshultz-droid/VINNet/commit/fae488109a6ccb7fe86d3d2711c3ac0736d04c81)
· [R14 commit](https://github.com/maoshultz-droid/VINNet/commit/c1e6602c45c8556db333e428c5594ca28d2b7aa9).

[R15](R15.md) · [#15](https://github.com/maoshultz-droid/VINNet/issues/15)
partial. 8,100 canonical pairs and six Golf generations. Run
`python -m research.catalog_build` after R13. Lookup reach 97.15% given
labels. Next expand authoritative generation references and check alias
ambiguities before R16 comparisons. R11 rights gaps remain. Keep NZ and
July–August 2026 reserved. No release.

## v0.1 history

- [R02](R02.md) [#2](https://github.com/maoshultz-droid/VINNet/issues/2) PASS Cars.com 1600411 distinct format matches, Drom 0/5000. Next R03.
  [commit](https://github.com/maoshultz-droid/VINNet/commit/7e8516116d1e76fd746059b62aab3d02ad460fe1)

- [R03](R03.md) [#3](https://github.com/maoshultz-droid/VINNet/issues/3) PARTIAL UA CC BY registration sample 19774 format matches. Next R04.
  [commit](https://github.com/maoshultz-droid/VINNet/commit/2cbf0b99a3ced1de337c3c868b52e626bfeaaa21)

- [R04](R04.md) [#4](https://github.com/maoshultz-droid/VINNet/issues/4) PASS Arrow 0.1, 81260 vehicles. Next R05.
  [commit](https://github.com/maoshultz-droid/VINNet/commit/084e819d9e3066744a148c0f8a0e7951b7de3c53)

- [R05](R05.md) [#5](https://github.com/maoshultz-droid/VINNet/issues/5) PASS public WMI subset 4/4 manufacturer probes. Next R06.
  [commit](https://github.com/maoshultz-droid/VINNet/commit/16fc4c7bbfcf3a298932f722cc8c455a9c3cb399)

- [R06](R06.md) [#6](https://github.com/maoshultz-droid/VINNet/issues/6) PASS UA only 38472 train, 37223 temporal, 5201 unseen. Next R07.
  [commit](https://github.com/maoshultz-droid/VINNet/commit/6ba63c2d94c59b99a8446a9f60d48b34b15904bb)

- [R07](R07.md) [#7](https://github.com/maoshultz-droid/VINNet/issues/7) PARTIAL 25 comparisons, mask make 99.24% seen, no unseen coverage. Next R08.
  [commit](https://github.com/maoshultz-droid/VINNet/commit/859fb32dda6a1c51c7517b7776b5a1f1e873b073)

- [R08](R08.md) [#8](https://github.com/maoshultz-droid/VINNet/issues/8) PASS local CLI/API and SQLite rules. Next R09.
  [commit](https://github.com/maoshultz-droid/VINNet/commit/084f0cb4e6d98c5cedd45a0a6794aebd10456c1e)

- [R09](R09.md) [#9](https://github.com/maoshultz-droid/VINNet/issues/9) PASS benchmark p95 0.10319 ms. No release. Next independent later holdout.
  [commit](https://github.com/maoshultz-droid/VINNet/commit/49225be7e17c18cb29f00df206216b409c1fd6fa)

## v0.1 checkpoint

R01 [environment](environment_check.md). R02–R09 stages above are historical
checkpoints. [R09 June follow-up](R09-June.json) supersedes the pending
holdout step. Frozen rules answered make on 9,277/10,000 (9,252 correct)
and model on 4,167/10,000 (4,083 correct). UA only. No release.
Rebuild via [R09](R09.md), then run `python -m research.holdout`.
Do not assume /tmp content survives. Exact archive digests required.

Next priority: R03 licensed independent non-UA register, then repeat R06–09
without tuning on June. Open gaps: no verified external generalization,
no model coverage for unseen masks, constrained ML vocabularies and
unconverged MLP. No year or trim support. Keep #1 draft for review.
