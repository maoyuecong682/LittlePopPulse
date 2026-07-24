#!/usr/bin/env bash
set -euo pipefail

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$project_root"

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
    motions/labubu_10cm/angry_protest.motion.json \
    motions/labubu_10cm/annoyed_shaking_head.motion.json \
    motions/labubu_10cm/curious_peek_around.motion.json \
    motions/labubu_10cm/cute_shy_wave.motion.json \
    motions/labubu_10cm/happy_bouncy_greeting.motion.json \
    motions/labubu_10cm/sad_slump_and_sigh.motion.json \
    motions/labubu_10cm/scared_recoil_and_tremble.motion.json \
    motions/labubu_10cm/shy_hide_and_wave.motion.json \
    motions/labubu_10cm/sleepy_doze.motion.json \
    motions/labubu_10cm/surprised_pop.motion.json \
    --description robot/labubu_10cm_description.json \
    --fps 30 \
    --loop \
    --autoplay
