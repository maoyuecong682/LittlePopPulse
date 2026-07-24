# LittlePopPulse

Labubu 10cm 四自由度动作设计、mimic 机械联动、连续轨迹编译、Blender 预览和伙伴命令闭环。

## 当前成果

```text
10 个 Motion Authoring 1.0 动作源 JSON
    → 10 个连续 C2 轨迹模型 JSON
    → 10 个 1000 Hz 整数执行轨迹
    → Blender 预览、完整性验证和闭环播放
```

每个正式动作包含：

- `*.motion.json`：人工设计的 Pose 和 Timeline。
- `*.trajectory_model.json`：连续 C2 五次轨迹模型。
- `*.trajectory.bin`：机器人执行真值，带 CRC32 和 SHA-256。
- `*.trajectory_debug.json`：展开节点、速度和加速度。
- `*.compile_report.json`：限位、时长、样本数和哈希报告。

## 10 个动作

| Motion ID | 含义 |
|---|---|
| `angry_protest` | 生气抗议 |
| `annoyed_shaking_head` | 烦躁摇头 |
| `curious_peek_around` | 好奇张望 |
| `cute_shy_wave` | 可爱害羞挥手 |
| `happy_bouncy_greeting` | 开心弹跳问候 |
| `sad_slump_and_sigh` | 难过低落叹气 |
| `scared_recoil_and_tremble` | 害怕后缩颤抖 |
| `shy_hide_and_wave` | 害羞遮掩挥手 |
| `sleepy_doze` | 困倦打瞌睡 |
| `surprised_pop` | 惊讶弹起 |

## Blender 查看

默认查看烦躁摇头：

```bash
./scripts/preview_motion.sh annoyed_shaking_head
```

查看其他动作时替换 Motion ID：

```bash
./scripts/preview_motion.sh cute_shy_wave
./scripts/preview_motion.sh happy_bouncy_greeting
```

脚本会在 Blender 中打开 `blender/labubu_10cm_scene.blend`，调用标准编译器生成临时执行文件，完成 Robot Profile、关节顺序、CRC32 和 SHA-256 验证后自动循环播放。Blender 选择最邻近的官方整数样本，不使用 F-Curve 重新插值。

在 3D 视图右侧栏选择 `LittlePopPulse` 标签，可使用轻量动作面板：

- 调整 `0.1×～3×` 预览速度；
- 暂停并载入一个源 Pose；
- 用显示最小/最大角度的滑条，在关节限位内微调四个 active joint；
- 将修改保存回当前 `.motion.json`；
- 选择 Timeline 动作段并修改段时长，Repeat 段还可修改重复次数；
- 用新 Motion ID 将当前动作另存为新动作。

如果右侧栏隐藏，按 `N` 显示。保存 Pose 后重新打开预览，以标准编译器生成更新后的完整轨迹。

如果 Blender 不在默认路径：

```bash
BLENDER_BIN=/path/to/blender ./scripts/preview_motion.sh annoyed_shaking_head
```

## 查看连续 JSON

一次打开全部 10 个连续模型：

```bash
code -r compiled/labubu_10cm/*.trajectory_model.json
```

连续 JSON 的核心字段：

```text
motion_id              动作 ID
robot_profile_hash     机器人模型绑定哈希
duration_us            编译后的实际时长
joint_order            四个 active joint 的固定顺序
continuity             C2
segments               连续轨迹段
coefficients           每段每关节的六个五次多项式系数
source_motion_hash     动作源哈希
```

每段使用归一化时间：

```text
s = (time_us - start_time_us) / duration_us
q(s) = c0 + c1*s + c2*s² + c3*s³ + c4*s⁴ + c5*s⁵
```

JSON 用于检查和追溯；运行时执行同名 `.trajectory.bin`。

更完整的动作查看说明见 [`motions/labubu_10cm/README.md`](motions/labubu_10cm/README.md)。

## 重新编译

单个动作：

```bash
python3 -m compiler \
  robot/labubu_10cm_description.json \
  motions/labubu_10cm/annoyed_shaking_head.motion.json \
  compiled/labubu_10cm \
  --sample-rate 1000
```

全部动作：

```bash
./scripts/compile_all.sh
```

## 伙伴命令闭环

启动 Blender 闭环节点：

```bash
./scripts/start_closed_loop.sh
```

伙伴写入 `runtime/node_command.json`：

```json
{
  "protocol_version": 1,
  "command_id": "partner-0001",
  "type": "motion.play",
  "motion_id": "annoyed_shaking_head",
  "loop": false,
  "playback_rate": 1.0
}
```

节点在 `runtime/node_status.json` 输出：

```text
ready → accepted → running → completed
```

还支持 `failed`、`duplicate`、`stopped` 和 `motion.stop`。`playback_rate` 限定在 `(0, 1]`；快放会破坏正式轨迹的速度、加速度和 jerk 保证，必须重新编译。

## 验证

```bash
python3 tools/verify_release.py
python3 -m unittest discover -s tests/unit -t . -p 'test_*.py' -v
```

验证内容包括：

- 10 个动作源与 10 套正式输出完整存在。
- 所有二进制通过 CRC32、SHA-256、Profile 和关节顺序检查。
- 编译报告状态全部为 `success`。
- 动作编译具有确定性。

## 静态可视化

```bash
python3 tools/plot_compiled_motion_intensity.py
```

输出：

- `compiled/labubu_10cm/motion_intensity.png`
- `compiled/labubu_10cm/motion_intensity.svg`

散点直接来自最终 `.trajectory.bin` 的官方 1000 Hz 整数样本，没有连线、插值、平滑或降采样。

## 目录

```text
behavior/    动作播放闭环和状态反馈
blender/     Labubu 场景与 Blender 查看脚本
compiled/    10 套正式连续模型和执行文件
compiler/    确定性连续轨迹编译器
controller/  Robot Description 驱动的关节控制
docs/        动作设计与编译规则
motion/      Motion Authoring 数据模型和校验
motions/     10 个动作源 JSON
robot/       Labubu 10cm Robot Description
urdf/        Labubu 10cm URDF 与 mesh
tools/       完整性验证与静态绘图
```
