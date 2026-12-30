#!/bin/bash
set -euo pipefail
/usr/local/bin/product-container-entrypoint &
export HOST=0.0.0.0 PORT=3000 BROWSER=none
cd /workspace/product
product-yarn start >/tmp/solver-product.log 2>&1 &
wait -n
