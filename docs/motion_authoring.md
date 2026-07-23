# Motion Authoring Pipeline v1

Motion Authoring lets a user pose the active robot with the existing joint sliders and save those complete key poses as a compiler-facing action design. It does not create continuous curves, Blender keyframes, or sampled trajectories.

## Control and data flow

```text
Robot Control sliders
  → shared ManualPoseController
  → JointController validation
  → BlenderInterface

Motion Authoring UI
  → Operators
  → AuthoringSession (sole editable project state)
  ├─ ManualPoseRobotAdapter → the same ManualPoseController
  └─ MotionProject → validator → motion_io → .motion.json
```

The adapter reads the absolute targets maintained by the shared controller. Capture always stores every controllable joint in Robot Description order. Loading a Pose submits one complete batch through `JointController`; Motion Authoring never edits Blender object matrices directly.

## Blender workflow

1. Start the desired robot with its matching configuration, for example `./urdf/labubu_10cm/open_blender_ui.sh`.
2. In the 3D Viewport press `N`, then open the `Motion Authoring` tab.
3. Confirm Robot Status shows the expected ID, joint count, and `Ready`.
4. Enter a Motion Name and click `New Motion`.
5. Use the existing `Robot` tab sliders to pose the robot.
6. Enter a Pose Name, choose `Stop` or `Pass Through`, and click `Capture Pose`.
7. Repeat for every key pose. Select a Pose to load, update, delete, or reorder it.
8. Choose `Transition`, `Hold`, or `Repeat`, fill its Pose references and microsecond timing, then click `Add Segment`.
9. Select segments to update, delete, or reorder them.
10. Click `Validate Motion`. Resolve any reported broken reference, discontinuity, timing, limit, or Robot Profile error.
11. Click `Save Motion` to save the current valid project or `Export Motion JSON` to write the compiler input under `motions/`.
12. Use `Load Motion` to reopen a saved valid project. Loading rejects files for a different Robot Profile before changing the current project.

Save and Export intentionally write the same canonical schema. Save records the working file path in the current session; Export is the explicit compiler-delivery action. Both require a fully valid project.

## Document fields

- `schema_version`: authoring schema version, currently `1.0`. This distinguishes an authored design from the existing `robot-motion-quintic` continuous trajectory format.
- `motion_id`: non-empty action identifier.
- `robot_profile.robot_id`: active Robot Description `robot.id`.
- `robot_profile.profile_hash`: active Robot Description `_build.urdf_sha256`.
- `units`: joint positions are radians and all times are integer microseconds.
- `joint_order`: every controllable joint in Robot Description order.
- `poses`: ordered JSON object keyed by stable Pose ID/name. Each item stores `name`, `stop`, and a complete `joints` object. Joint values are emitted at a consistent 12-decimal precision.
- `timeline`: ordered segments. Segment `id` is an application-level authoring ID, not a Blender object ID.

Segment meanings:

- `transition`: `from`, `to`, and positive `duration_us`.
- `hold`: `pose` and positive `duration_us`.
- `repeat`: `between: [pose_a, pose_b]`, positive `count`, and positive `half_cycle_us`. One count is a full `A → B → A` cycle, so its duration is `count × 2 × half_cycle_us` and it ends at Pose A.

Adjacent segments must connect exactly: the next start Pose must equal the previous end Pose. This makes the first Pose and every subsequent action relationship explicit without choosing an interpolation algorithm.

## Manual acceptance checklist

- Launch both the 10cm and 38cm robot configurations and confirm the displayed Robot ID and joint count change dynamically.
- Create a project and capture a zero Pose; confirm the exported Pose contains every current controllable joint.
- Move several sliders, capture another Pose, move the robot elsewhere, then Load Pose and visually confirm all joints restore together.
- Update a selected Pose and verify its ID/list position remain unchanged.
- Delete and reorder unreferenced Poses. Confirm deletion of a referenced Pose reports an error.
- Add, update, delete, and reorder each Segment type. Confirm a deliberately broken order fails validation with the expected Pose IDs.
- Save, close/reload the project, and compare Pose order, values, types, Timeline order, timing, count, and total duration.
- Try loading the file under a different robot configuration; confirm it is rejected as a Robot Profile mismatch.
- Inspect the JSON and confirm it contains no Blender object paths, frames, F-Curves, interpolation settings, or high-frequency samples.

## Deferred to Motion Compiler

The v1 authoring pipeline does not interpolate between Poses, enforce velocity or acceleration limits, generate splines/minimum-jerk curves, sample at execution frequency, quantize values, or write `.trajectory.bin`. Those operations consume this validated source in the next stage.
