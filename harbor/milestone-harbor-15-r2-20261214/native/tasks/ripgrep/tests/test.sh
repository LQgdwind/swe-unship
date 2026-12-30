#!/bin/bash
set -euo pipefail
mkdir -p /results /logs/verifier
python3 /payload/worker.py grade --state round1
python3 -c "import json; from pathlib import Path; Path('/logs/verifier/reward.txt').write_text(str(json.load(open('/results/result.json'))['reward']))"
