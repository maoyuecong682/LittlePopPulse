# Labubu 10cm：10 个动作查看说明

## 1. 最小工作总结

已为 Labubu 10cm 完成 10 个四自由度动作；两个 mimic joint 由 controller
依据 URDF 机械关系自动联动，并完成从关键姿态设计到连续执行轨迹的完整流程：

```text
Motion Authoring 1.0 动作源 JSON
    → 连续 C2 轨迹模型 JSON
    → 1000 Hz 整数执行文件
    → Blender 播放与完整性验证
```

当前结果：

- 10 个动作源文件：`motions/labubu_10cm/*.motion.json`
- 10 个连续轨迹模型：`compiled/labubu_10cm/*.trajectory_model.json`
- 10 个最终执行文件：`compiled/labubu_10cm/*.trajectory.bin`
- 10 个调试文件和 10 个编译报告
- 所有执行文件均绑定 `labubu_10cm` Robot Profile，并带有 CRC32 和 SHA-256 校验
- 编译器会检查位置、速度、加速度、jerk 和 C2 连续性

## 2. 动作清单

| 动作 ID | 动作含义 |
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

## 3. 在 Blender 中查看动作

从仓库根目录运行下面的命令。修改第一行的动作 ID，即可查看其他动作：

```bash
motion_id=annoyed_shaking_head

ROBOT_CONFIG=configs/labubu_10cm.json blender \
  blender/labubu_10cm_scene.blend \
  --python blender/preview_authored_motion.py -- \
  "motions/labubu_10cm/${motion_id}.motion.json" \
  --description robot/labubu_10cm_description.json \
  --fps 30 \
  --loop \
  --autoplay
```

播放说明：

- Blender 会先调用标准编译器生成临时执行轨迹。
- 临时二进制通过 Robot Profile、关节顺序、CRC32 和 SHA-256 验证后才会播放。
- Blender 根据时间选择最邻近的官方整数样本，不使用 F-Curve 重新插值。
- `--loop` 表示循环播放；去掉后只播放一次。
- `--autoplay` 表示打开 Blender 后立即播放。

如果系统找不到 `blender`，可将命令中的 `blender` 替换为：

```text
/home/user/.local/bin/blender
```

## 4. 查看 10 个连续 JSON

连续轨迹模型位于：

```text
compiled/labubu_10cm/*.trajectory_model.json
```

在 VS Code 中一次打开全部 10 个文件：

```bash
code -r compiled/labubu_10cm/*.trajectory_model.json
```

单个文件示例：

```bash
code -r compiled/labubu_10cm/annoyed_shaking_head.trajectory_model.json
```

连续 JSON 中最重要的字段：

```text
motion_id              动作 ID
robot_id               机器人 ID
robot_profile_hash     机器人模型绑定哈希
duration_us            编译后的实际总时长
joint_order            固定关节顺序
continuity             连续性等级，当前为 C2
segments               连续轨迹分段
coefficients           每个关节每一段的 6 个五次多项式系数
source_motion_hash     动作源 JSON 的 SHA-256
```

每段时间采用：

```text
s = (time_us - start_time_us) / duration_us
```

每个关节的位置由以下五次多项式表示：

```text
q(s) = c0 + c1*s + c2*s² + c3*s³ + c4*s⁴ + c5*s⁵
```

这些 JSON 已使用两空格缩进整理，可以直接阅读。它们用于检查连续模型；机器人最终执行时应读取同名 `.trajectory.bin`，不能从 JSON 自行采用另一种插值方式。

## 5. 查看编译结果

每个动作对应四个正式输出：

```text
<motion_id>.trajectory_model.json   连续 C2 模型
<motion_id>.trajectory.bin          最终整数执行轨迹
<motion_id>.trajectory_debug.json   展开节点和导数调试信息
<motion_id>.compile_report.json     限位、时长、样本数和哈希报告
```

例如：

```bash
code -r \
  compiled/labubu_10cm/annoyed_shaking_head.trajectory_model.json \
  compiled/labubu_10cm/annoyed_shaking_head.trajectory_debug.json \
  compiled/labubu_10cm/annoyed_shaking_head.compile_report.json
```

## 6. 重新编译单个动作

```bash
python3 -m compiler \
  robot/labubu_10cm_description.json \
  motions/labubu_10cm/annoyed_shaking_head.motion.json \
  compiled/labubu_10cm \
  --sample-rate 1000
```

## 7. 验证

运行 Motion Authoring、连续轨迹和编译器测试：

```bash
python3 -m unittest \
  tests.unit.motion.test_motion_authoring \
  tests.unit.motion.test_trajectory \
  tests.unit.compiler.test_motion_compiler \
  -v
```

静态动作强度对比图：

- `compiled/labubu_10cm/motion_intensity.png`
- `compiled/labubu_10cm/motion_intensity.svg`

绘图脚本：

```bash
python3 tools/plot_compiled_motion_intensity.py
```
