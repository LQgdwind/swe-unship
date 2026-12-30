#!/bin/bash
set -euo pipefail
mkdir -p /root/.ssh
cp -R /credentials/ssh/. /root/.ssh/
chmod -R go-rwx /root/.ssh
exec python3 /opt/sweflip/sweflip/harbor_support/grade.py --phase 2
