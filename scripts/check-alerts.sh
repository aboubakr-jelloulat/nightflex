#!/bin/sh
set -eu

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
prometheus_dir=$(CDPATH= cd -- "$script_dir/../infrastructure/monitoring/prometheus" && pwd)
promtool_image=${PROMTOOL_IMAGE:-prom/prometheus:v3.13.5}

exec docker run --rm \
  --network none \
  --read-only \
  --cap-drop ALL \
  --security-opt no-new-privileges:true \
  --tmpfs /tmp:rw,noexec,nosuid,size=64m,mode=1777 \
  --mount "type=bind,src=$prometheus_dir,dst=/work,readonly" \
  --workdir /work/tests \
  --entrypoint /bin/promtool \
  "$promtool_image" test rules alerts.yml
