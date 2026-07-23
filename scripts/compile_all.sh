#!/usr/bin/env bash
set -euo pipefail

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_root"

for motion_path in motions/labubu_10cm/*.motion.json; do
    python3 -m compiler \
        robot/labubu_10cm_description.json \
        "$motion_path" \
        compiled/labubu_10cm \
        --sample-rate 1000
done
