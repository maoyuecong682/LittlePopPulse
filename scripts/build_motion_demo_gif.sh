#!/usr/bin/env bash
set -euo pipefail

project_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
tile_dir="${1:?用法: $0 TILE_DIR [OUTPUT_GIF]}"
output="${2:-$project_root/demo/labubu_10cm_all_motions.gif}"
font="/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"

mkdir -p "$(dirname "$output")"

ffmpeg -y -loglevel warning \
  -i "$tile_dir/angry_protest.mp4" \
  -i "$tile_dir/annoyed_shaking_head.mp4" \
  -i "$tile_dir/curious_peek_around.mp4" \
  -i "$tile_dir/cute_shy_wave.mp4" \
  -i "$tile_dir/happy_bouncy_greeting.mp4" \
  -i "$tile_dir/sad_slump_and_sigh.mp4" \
  -i "$tile_dir/scared_recoil_and_tremble.mp4" \
  -i "$tile_dir/shy_hide_and_wave.mp4" \
  -i "$tile_dir/sleepy_doze.mp4" \
  -i "$tile_dir/surprised_pop.mp4" \
  -filter_complex "
    [0:v][1:v][2:v][3:v][4:v][5:v][6:v][7:v][8:v][9:v]
    xstack=inputs=10:layout=0_0|300_0|600_0|900_0|1200_0|0_300|300_300|600_300|900_300|1200_300:fill=0x252a31,
    pad=1500:680:0:48:color=0x111827,
    drawtext=fontfile=${font}:text='10cm Labubu · Per-motion Formal Speeds · Real-time Playback':fontcolor=white:fontsize=28:x=(w-text_w)/2:y=7,
    drawtext=fontfile=${font}:text='Angry Protest · 7.090s':fontcolor=white:fontsize=17:x=8:y=56:box=1:boxcolor=black@0.55:boxborderw=5,
    drawtext=fontfile=${font}:text='Annoyed Shaking Head · 6.467s':fontcolor=white:fontsize=17:x=308:y=56:box=1:boxcolor=black@0.55:boxborderw=5,
    drawtext=fontfile=${font}:text='Curious Peek Around · 5.288s':fontcolor=white:fontsize=17:x=608:y=56:box=1:boxcolor=black@0.55:boxborderw=5,
    drawtext=fontfile=${font}:text='Cute Shy Wave · 3.695s':fontcolor=white:fontsize=17:x=908:y=56:box=1:boxcolor=black@0.55:boxborderw=5,
    drawtext=fontfile=${font}:text='Happy Bouncy Greeting · 3.674s':fontcolor=white:fontsize=17:x=1208:y=56:box=1:boxcolor=black@0.55:boxborderw=5,
    drawtext=fontfile=${font}:text='Sad Slump and Sigh · 12.600s · 0.5x':fontcolor=white:fontsize=15:x=8:y=356:box=1:boxcolor=black@0.55:boxborderw=5,
    drawtext=fontfile=${font}:text='Scared Recoil and Tremble · 3.184s':fontcolor=white:fontsize=15:x=308:y=356:box=1:boxcolor=black@0.55:boxborderw=5,
    drawtext=fontfile=${font}:text='Shy Hide and Wave · 2.560s':fontcolor=white:fontsize=17:x=608:y=356:box=1:boxcolor=black@0.55:boxborderw=5,
    drawtext=fontfile=${font}:text='Sleepy Doze · 22.160s · 0.5x':fontcolor=white:fontsize=15:x=908:y=356:box=1:boxcolor=black@0.55:boxborderw=5,
    drawtext=fontfile=${font}:text='Surprised Pop · 6.520s':fontcolor=white:fontsize=17:x=1208:y=356:box=1:boxcolor=black@0.55:boxborderw=5,
    drawtext=fontfile=${font}:text='Platform\: Ubuntu Linux · Compute\: Intel Core i9-13900F CPU (24C/32T) · Blender 4.5.11 LTS':fontcolor=0xcbd5e1:fontsize=17:x=(w-text_w)/2:y=650,
    split[gif_source][palette_source];
    [palette_source]palettegen=max_colors=160:stats_mode=diff[palette];
    [gif_source][palette]paletteuse=dither=bayer:bayer_scale=3:diff_mode=rectangle
  " \
  -loop 0 "$output"
