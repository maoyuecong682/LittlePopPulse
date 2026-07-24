# 10cm Labubu Motion Demo

`labubu_10cm_all_motions.gif` 是十个正式动作的 2×5 同屏工作记录。

- 每格使用对应 `.trajectory.bin` 的 1000 Hz 正式整数轨迹。
- 所有动作严格按正式轨迹的现实速度播放；`1 秒 GIF = 1 秒轨迹`。
- `sad_slump_and_sigh` 和 `sleepy_doze` 为最初动作速度的 `0.5×`，其余八个动作保持 `2×`。
- 标题中的时长是重新安全编译后的真实时长。
- 总时间轴为 22.2 秒，较短动作按自身真实时长独立循环。
- 输出规格：1500×680、10 FPS、222 帧、无限循环。
- GIF 只用于展示，不会修改动作源或正式执行轨迹。
- 生成平台：Ubuntu Linux、Intel Core i9-13900F CPU（24 核/32 线程）、Blender 4.5.11 LTS。
- NVIDIA 驱动在生成时不可用，因此使用 CPU 离屏渲染。

![10cm Labubu 十动作 Demo](labubu_10cm_all_motions.gif)

复现时先用 Blender 生成临时格子视频，再合成 GIF：

```bash
blender --background blender/labubu_10cm_scene.blend \
  --python tools/render_motion_demo_tiles.py -- \
  --output /tmp/lpp_demo_tiles

./scripts/build_motion_demo_gif.sh \
  /tmp/lpp_demo_tiles \
  demo/labubu_10cm_all_motions.gif
```
