# Motion Compiler v1

`compiler` turns Motion Authoring schema `1.0` documents into one continuous C2
model and one authoritative integer execution file. It is independent of
Blender:

```bash
python3 -m compiler \
  robot/labubu_10cm_description.json \
  motions/labubu_10cm/happy_bouncy_greeting.motion.json \
  compiled \
  --sample-rate 1000
```

The public Python entry points are:

```python
from compiler import (
    compile_motion,
    evaluate_trajectory,
    read_trajectory_binary,
    verify_trajectory_binary,
)
```

## Profile interpretation

Robot Description format v2 is accepted directly as a Robot Profile. Joint
dictionary insertion order is authoritative unless an explicit `joint_order`
is present. Position/default/velocity come from the description. If
`limits.acceleration` or `limits.jerk` is absent, v1 uses respectively
`4 rad/s²` and `40 rad/s³`; each is recorded as `compiler_default` in the
compile report and may be overridden by adding the corresponding limit field.
These values are compiler policy, not claims about physical Labubu hardware.

## Mathematical and deterministic rules

Repeat expands as complete `A → B → A` cycles. Hold creates a constant segment
whose endpoints are stops. Stop and per-joint reverse nodes use zero velocity
and acceleration. Pass-through velocity uses the non-uniform, monotonic PCHIP
weighted harmonic mean. The replaceable v1 acceleration estimator returns zero.

Each segment stores six normalized-time Hermite coefficients. Position,
velocity, acceleration, and jerk all use
`compiler.canonical_evaluator`; derivatives are analytic and use fixed Horner
operation order. Limit checking includes endpoints and 999 deterministic
interior points. Violating segments are lengthened by the velocity ratio,
square root of acceleration ratio, or cube root of jerk ratio, with 5% margin,
then every node derivative and segment is rebuilt. Compilation fails after 12
unsuccessful retries and reports joint, integer time, type, actual, and limit.

Sampling uses `time_us = sample_index * time_step_us`, never accumulated float
time. The final endpoint is added when duration is not an exact sample
multiple. Position and velocity are multiplied by 1,000,000 and centrally
rounded half to even; non-finite and int32-overflow values are rejected.

Python `float` is IEEE-754 binary64, but independent floating recomputation on
other platforms is not promised to be bit-identical. Deterministic execution
comes from one canonical compilation and quantization followed by every
platform consuming the same integer `.trajectory.bin`.

## Binary format v1

All multibyte integers are little-endian:

```text
8 bytes  magic "LBTRJ001"
uint16   format version
uint32   canonical JSON header byte length
bytes    canonical UTF-8 JSON header
repeat sample_count:
  uint64 time_us
  int32  position_urad[joint_count]
  int32  velocity_urad_s[joint_count]
uint32   CRC32 of every preceding byte
32 bytes SHA-256 of every preceding byte including CRC32
```

The header contains robot/source/model hashes, sample rate and step, ordered
joints, counts, duration, scale factors, rounding rule ID, and layout.
`verify_trajectory_binary` validates format, length, joint order/count, time
coverage, CRC32, internal SHA-256, and optional expected profile identity.

## Blender preview

Run `blender/preview_authored_motion.py` inside Blender. It invokes the standard
compiler into a temporary directory, verifies the binary, and selects the
nearest official integer sample (ties choose earlier). It does not create an
F-Curve, use Bezier/smoothstep, or recalculate a polynomial.
