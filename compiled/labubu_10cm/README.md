# Labubu 10cm compiled motions

This directory contains the canonical Motion Compiler v1 outputs for all ten
Labubu 10cm authored motions. They were compiled at 1000 Hz against
`robot/labubu_10cm_description.json`.

Each motion has four files:

- `*.trajectory.bin`: authoritative integer execution trajectory, including
  CRC32 and SHA-256 integrity data.
- `*.trajectory_model.json`: continuous C2 trajectory model.
- `*.trajectory_debug.json`: readable sampled trajectory for inspection.
- `*.compile_report.json`: source/model hashes, limit sources, time scaling,
  sample count, and final binary SHA-256.

Consumers should execute `*.trajectory.bin`. The JSON files support inspection,
debugging, and traceability and should not be independently re-interpolated by
the runtime.
