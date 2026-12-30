# SWE-Unship: When Passing Tests Should Fail

SWE-Unship evaluates whether coding agents can remove a feature they previously implemented while preserving other behavior that depends on the same code. Agents carry their working tree and conversation history across requests.

**160 tasks · 473 steps · 11 programming languages**

Browse the [task inventory](tasks.csv) for the exact task IDs, source families, languages, paths and Git tree IDs. The [instruction index](instructions.csv) lists each step in order with its path and SHA-256 digest.

## Benchmark composition

| Source | Removal only | Removal with additions | Tasks |
|---|---:|---:|---:|
| E2E-SWE | 24 | 67 | 91 |
| DeepSWE | 35 | 4 | 39 |
| SWEeper | 12 | 3 | 15 |
| SWE-Milestone | 0 | 15 | 15 |
| **Total** | **71** | **89** | **160** |

The 145 two-round tasks require an initial implementation and a revision. The 15 longer tasks contain 6 to 24 steps each, including a final revision. Seven follow full milestone graphs and eight follow dependency-closed subgraphs. An attempt succeeds only if every required step passes. Timeouts score zero.

## Inspect the release

Use Python 3.11 or later. Both commands run offline with the standard library and make no model calls.

```bash
git clone https://github.com/LQgdwind/swe-unship.git
cd swe-unship
python3 verify.py
python3 verify.py --full
```

The first command after cloning checks task identities, package membership, ordered steps, and instruction hashes. The full check also verifies every entry in the package checksum files and the multi-round native input inventory.

## Task packages

Use the four directories below as separate Harbor datasets. The directory names identify upstream versions. The counts in this table and the local manifests describe the selected tasks.

| Package | Tasks | Steps | Verifier image tag |
|---|---:|---:|---|
| [Initial two-round selection](harbor/sweeper-e2e-harbor-71-v2-20261117) | 19 | 38 | `sweflip-harbor-verifier:20261117-v2` |
| [Second two-round selection](harbor/post71-harbor-62-v1-20261122) | 52 | 104 | `sweflip-harbor-verifier:20261122-aligned62-v1` |
| [Revised two-round tasks](harbor/revised-two-round-harbor-74-v1-20261128) | 74 | 148 | `sweflip-harbor-verifier:20261128-revised74-v1` |
| [Multi-round tasks, revision 2](harbor/milestone-harbor-15-r2-20261214) | 15 | 183 | `sweflip-milestone-harbor-verifier:20261214-r2` |

For an example, compare the Helm [initial request](harbor/revised-two-round-harbor-74-v1-20261128/tasks/deepswe-helm-unified-manifest-stream/steps/round1/instruction.md) with its [revision](harbor/revised-two-round-harbor-74-v1-20261128/tasks/deepswe-helm-unified-manifest-stream/steps/round2/instruction.md).

## Running evaluations

Full evaluation requires Linux x86-64, Docker with Compose v2, the pinned container images, a configured external verification backend and model credentials. The images and credentials are external dependencies. Review the upstream host aliases, filesystem paths, and image pins against your own infrastructure before running a job. Some verifiers use paid model calls. Keep credentials outside the solver environment.

Install the pinned Harbor version in an isolated environment.

```bash
uv pip install 'git+https://github.com/laude-institute/harbor.git@110c71b32c268e1d113c3856869202842f8e37a6'
```

Run the following from a two-round package directory after configuring the model in `job.yaml`, the SSH directory in `SWEFLIP_EVAL_SSH_DIR`, and the controller profile in `SWEFLIP_CODEX_PROFILE`. Set `VERIFIER_IMAGE` to the corresponding tag above.

```bash
docker build -t "${VERIFIER_IMAGE:?set the package image tag}" runtime
export CODEX_HOME="${SWEFLIP_CODEX_PROFILE:?set the controller profile path}"
export PYTHONPATH="$PWD/runtime:$PWD/runtime/work/new-bench-runtime/controller${PYTHONPATH:+:$PYTHONPATH}"
python -m sweflip.harbor_support.run run --config job.yaml
```

For the multi-round package, use its dedicated launcher in a fresh shell. The preparation step below assumes that the configured backend already has the frozen images. Run it only on your own configured hosts.

```bash
docker build -t sweflip-milestone-harbor-verifier:20261214-r2 runtime
export PYTHONPATH="$PWD/host${PYTHONPATH:+:$PYTHONPATH}"
python3 tools/prepare.py --cached-images --load-agent-images
python3 tools/run.py run --config job.yaml
```

Keep trajectory resumption enabled. Give the solver access only to the designated environment and current instruction. Verifier tests, reference materials and later instructions must remain outside its workspace.

## Provenance and release notes

This release selects tasks from [nf202/sweflip at b92d183](https://github.com/nf202/sweflip/tree/b92d183f37704dcc5bdfee27099b5feb60997600). It retains the 145 two-round tasks from the earlier evaluation and replaces the four earlier multi-round tasks with the 15 revision 2 sequences. The original package paths and internal `sweflip` module names preserve compatibility with the launchers.

All 473 instructions match the source snapshot. Of the 160 task directories, 159 have identical Git trees. In `sweeper-003`, we removed an embedded API credential from the upstream Adminer snapshot and rebuilt its nested Git baseline. The task instructions and tests are unchanged. The inventory records both tree IDs. We also restored 76 missing native input paths in the multi-round package from byte-identical files whose SHA-256 digests match the upstream manifest.

Upstream code, tests and data retain their respective licenses. See the license files included with the packages. Historical evaluation logs, earlier task variants and model credentials are excluded.
