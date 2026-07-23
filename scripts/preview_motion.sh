#!/usr/bin/env bash
set -euo pipefail

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_root"

motion_id="${1:-annoyed_shaking_head}"
motion_path="motions/labubu_10cm/${motion_id}.motion.json"
if [[ ! -f "$motion_path" ]]; then
    printf '未知动作：%s\n' "$motion_id" >&2
    exit 2
fi

if [[ -n "${BLENDER_BIN:-}" ]]; then
    blender_bin="$BLENDER_BIN"
elif command -v blender >/dev/null 2>&1; then
    blender_bin="$(command -v blender)"
else
    blender_bin="$HOME/.local/bin/blender"
fi

if [[ ! -x "$blender_bin" ]]; then
    printf '找不到 Blender，请设置 BLENDER_BIN。\n' >&2
    exit 1
fi

exec "$blender_bin" blender/labubu_10cm_scene.blend \
    --python blender/preview_authored_motion.py -- \
    "$motion_path" \
    --description robot/labubu_10cm_description.json \
    --fps 30 \
    --loop \
    --autoplay
