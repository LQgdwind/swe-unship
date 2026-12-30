Private evaluator; never mount into a solver workspace.

Run `python grade.py --phase 1 --image sha256:IMAGE_ID --host HOST` and `python grade.py --phase 2 --image sha256:IMAGE_ID --host HOST`. For active paired semantic gates also supply `--round1-image sha256:FIRST_IMAGE_ID`. Both images must be the solver's own immutable snapshots. Each suite uses a disposable clone; reference production edits are never installed. Deferred original tests are mandatory in phase 2.
