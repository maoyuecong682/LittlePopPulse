# Labubu 10cm `.motion.json` 动作写作指南

本文用于指导动作设计者或 ChatGPT 生成可直接转换为 Motion Authoring `.motion.json` 的关键姿态和时间线方案。目标是描述人工设计结果，不是生成连续轨迹。

## 1. 任务目标

一次生成 10 个情绪明显不同、适合 Labubu 10cm 表现的短动作。每个动作必须完整描述：

- 动作 ID 和情绪意图；
- 3–7 个关键 Pose；
- 每个 Pose 的全部 6 个关节值；
- Pose 是 Stop 还是 Pass Through；
- Transition、Hold、Repeat 时间线；
- 总时长和设计说明。

动作应能仅依靠头部、双眼和双臂清楚表达情绪，不得假设模型拥有腰、腿、手腕或手指关节。

## 2. 机器人固定信息

```text
robot_id: labubu_10cm
profile_hash: dc51d58d9ee4a317aee0211d36719a29e97e214a9a90c8f18d8ae3cd453635a2
position unit: radian
time unit: microsecond
```

固定关节顺序：

```text
1. joint_yaw
2. joint_roll
3. joint_eye_left
4. joint_eye_right
5. joint_arm_left
6. joint_arm_right
```

每个 Pose 必须包含这 6 个关节，不能缺少，也不能增加不存在的关节。

## 3. 关节能力和安全设计范围

| 关节 | URDF 限位 | 推荐动作范围 | 表现作用 |
|---|---:|---:|---|
| `joint_yaw` | `[-1.5708, 1.5708]` | `[-0.65, 0.65]` | 左右转头、摇头、回避 |
| `joint_roll` | `[-0.3491, 0.3491]` | `[-0.25, 0.25]` | 歪头、模拟身体左右扭动 |
| `joint_eye_left` | `[-0.12, 0.12]` | `[-0.09, 0.09]` | 视线、怀疑、回避 |
| `joint_eye_right` | `[-0.12, 0.12]` | `[-0.09, 0.09]` | 视线、怀疑、回避 |
| `joint_arm_left` | `[-1.5708, 0]` | `[-1.25, 0]` | 左臂抬起；数值越负抬得越高 |
| `joint_arm_right` | `[0, 1.5708]` | `[0, 1.25]` | 右臂抬起；数值越正抬得越高 |

除非动作意图明确，不要长期使用 URDF 极限值。左右视觉方向最终以 Blender 预览为准。

## 4. Pose 写作规则

Pose 是一个完整静态姿态。推荐命名使用小写英文和下划线，例如：

```text
idle
notice
lean_left
arms_up
cute_pause
return_ready
```

每个动作通常包含：

- 一个自然起点 `idle`，通常全部关节为 `0.0`，并设为 Stop；
- 1–5 个表达情绪的中间 Pose；
- 必要时增加一个明显的高潮或停顿 Pose；
- 最终通过 Timeline 回到 `idle`，便于单次播放和循环衔接。

Stop 使用原则：

- `stop: true`：需要明确停顿、定格、蓄力或动作结束的 Pose；
- `stop: false`：摇摆、挥动等应连续经过的 Pose。

不要把所有 Pose 都写成 Stop，否则动作会显得机械。也不要把所有 Pose 都写成 Pass Through；至少自然起点或情绪定格点应为 Stop。

## 5. Segment 写作规则

### Transition

```json
{
  "type": "transition",
  "from": "idle",
  "to": "notice",
  "duration_us": 450000
}
```

表示在指定时间内从一个 Pose 进入另一个 Pose。推荐范围为 `250000–900000 us`。

### Hold

```json
{
  "type": "hold",
  "pose": "cute_pause",
  "duration_us": 400000
}
```

表示保持一个 Pose。推荐范围为 `150000–800000 us`。

### Repeat

```json
{
  "type": "repeat",
  "between": ["wave_left", "wave_right"],
  "count": 3,
  "half_cycle_us": 280000
}
```

一次 Repeat 是完整的：

```text
Pose A → Pose B → Pose A
```

因此 Repeat 从 A 开始，也在 A 结束，总时长为：

```text
count × 2 × half_cycle_us
```

推荐 `count` 为 2–4，`half_cycle_us` 为 `180000–450000 us`。

## 6. Timeline 连续性

相邻 Segment 必须首尾一致。

正确：

```text
Transition idle → left
Repeat left ↔ right       # 结束在 left
Transition left → idle
```

错误：

```text
Transition idle → left
Repeat right ↔ left       # 从 right 开始，和上一段断裂
```

每个动作的第一个 Segment 必须明确起点。推荐最后一个 Segment 回到 `idle`。

## 7. 表现力设计原则

- 一次只安排 1–2 个主表达通道，其余关节做较小呼应。
- `joint_yaw` 适合表达拒绝、寻找、兴奋张望；`joint_roll` 适合表达可爱、疑惑和身体扭动。
- 双眼可同步表示注意力，也可轻微不对称表示怀疑或调皮；不要让眼睛长期顶在限位。
- 左右臂的符号相反。视觉对称动作通常写为等幅反号，例如左臂 `-0.8`、右臂 `0.8`。
- 单侧主动作时，另一侧应保留约主动作 15%–40% 的呼应幅度。
- 生气、慌张等快速动作可以缩短半周期，但不要让所有动作都高频重复。
- 害羞、难过等动作应使用较长 Transition、较小幅度和明确 Hold。
- 动作总时长推荐 1.8–6.0 秒；同一批 10 个动作不要全部使用相同节奏。

## 8. 10 个情绪的差异要求

10 个动作必须在意图、主关节、节奏和轮廓上有明显差异。建议覆盖但不限于：

```text
开心、害羞、好奇、生气、烦躁、难过、害怕、惊讶、得意、困倦
```

不要只改变动作名称而复用相同 Pose。每个动作至少应在以下三项中有两项明显不同：

- 主运动关节；
- 运动幅度；
- Segment 结构；
- 重复次数或节奏；
- Stop/Hold 的位置。

## 9. 禁止生成的内容

本阶段不要输出：

- Blender 帧号、F-Curve 或关键帧插值；
- 每帧或高频关节采样；
- 五次多项式、B-spline、Hermite 或 minimum-jerk 系数；
- 速度、加速度轨迹；
- `.trajectory.bin`；
- Blender 对象名或矩阵；
- 腰、腿、手指等不存在的关节；
- 超出上述 URDF 限位的关节值。

## 10. 提交给 ChatGPT 的推荐提示词

可将下面内容连同本指南一起提交：

```text
请严格按照《Labubu 10cm .motion.json 动作写作指南》，设计 10 个情绪各异的动作方案。

要求：
1. 每个动作包含 motion_id、中文情绪说明、设计意图、3–7 个 Pose 和完整 Timeline。
2. 每个 Pose 必须明确 Stop 或 Pass Through，并列出全部 6 个关节的弧度值。
3. Timeline 只能使用 Transition、Hold、Repeat，时间使用整数微秒。
4. 保证相邻 Segment 首尾连续，Repeat 按 A→B→A 解释。
5. 每个动作给出计算后的总时长。
6. 10 个动作必须在幅度、节奏、主关节和情绪轮廓上明显不同。
7. 不要生成连续轨迹、帧数据、曲线系数或 Blender 数据。
8. 先输出动作设计方案供审核，不要省略任何 Pose 的关节值。
```

## 11. 单个动作输出模板

```text
动作 ID：
情绪：
设计意图：
预计总时长：

Pose 1
- ID：idle
- 类型：Stop
- joint_yaw：0.0
- joint_roll：0.0
- joint_eye_left：0.0
- joint_eye_right：0.0
- joint_arm_left：0.0
- joint_arm_right：0.0

Pose 2
- ID：...
- 类型：Stop / Pass Through
- 六个关节值：...

Timeline
1. Transition：idle → ...，duration_us = ...
2. Hold：...，duration_us = ...
3. Repeat：... ↔ ...，count = ...，half_cycle_us = ...
4. Transition：... → idle，duration_us = ...

总时长计算：
表现力说明：
需要在 Blender 中重点确认的视觉方向：
```

ChatGPT 的输出应首先是可审核的动作蓝图。确认后，再由本项目按照固定 Robot Profile 写成并验证正式 `.motion.json`。
