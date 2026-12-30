# milestone-contract-repair-v2: scikit-learn

This is a separate revision of milestone-full-scikit-learn-6f6c3be4-c004. Original archives and scores are retained.
The corrected evaluation scope is sweflip_final. Historical original stage test contracts/classifications are retained and their 101 verdicts are not remeasured here.
Use `python3 prepare_sequence.py --harness /path/to/pinned/SWE-Milestone` and then the **adapter command printed by that script**. Direct upstream run_all bypasses these fixture corrections.

The revision uses the same baked production/tag states. The explicit adapter corrects evaluator fixtures, injects the revised native worker, and saves hashes/receipts. Model production code is not patched. Standalone grading mounts this revision's tests/payload at /payload.

The manifest records retired internal tests separately from Flip P2F. Existing reference smoke evidence belongs to the original version; see the release validation report for revised verification. No complete-stage or full-suite pass is implied by this revision.
