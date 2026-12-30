#!/bin/bash
set -euo pipefail
mkdir -p /root/.ssh
cp -R /credentials/ssh/. /root/.ssh/
chmod -R go-rwx /root/.ssh
exec python3 -m sweflip.harbor_support.grade_aligned --phase 1
