# Mimic Joint Architecture

The Robot Description is the boundary between mechanical topology and
controllable degrees of freedom.

```text
URDF
  -> robot_description.json (all joints + active_joint_list)
  -> action/compiler/UI (active joints only)
  -> JointController (reject slave commands, expand mimic equations)
  -> BlenderInterface (active and derived mimic targets)
```

Format version 3 keeps every URDF joint in `joints`. Each entry carries
`joint_name`, `joint_type`, `control_mode`, `axis`, `limit`, `parent`, and
`child`. A mimic entry additionally carries `mimic_source`, `multiplier`, and
`offset`.

`active_joint_list` is the only command-capability list exposed to motion
authoring, generated action JSON, LLM prompts, compilation, and UI sliders.
Mimic and fixed joints must never appear in those commands. `JointController`
derives every mimic target as:

```text
q_mimic = multiplier * q_source + offset
```

`joint_count` is the number of URDF joints. `active_joint_count` is the number
of directly controllable degrees of freedom; these values are intentionally
not assumed to be equal.
