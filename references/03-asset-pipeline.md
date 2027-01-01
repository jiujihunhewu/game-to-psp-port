# 03 · 阶段 2：资产管线（离线转码 → 打包 → 校验）

> 原则：**所有解码、缩放、重采样、重压缩都在 PC 上离线做完**；PSP 运行时只做「读文件 → 拷贝/贴图/播放」。
> 管线写成 `tools/psp/build_*.py`，每个脚本幂等可重跑；最后用 `check_assets.py` 一把校验。

---

## 1. 管线总表（按资源类型）

| 资源 | 输入（阶段 1 产物） | 离线处理 | PSP 产物 |
|---|---|---|---|
| 剧本/脚本 | `script/`（VM 字节码 / JSON / Lua / 文本） | 转自有容器（类/方法/字节码/字面量/字符串池）或指令表 | `script.bin` + `verify_script_bin.py` 往返校验 |
| 文本/配置 | `text/`、`cfg/` | 合并成表（字符串池 + 索引），去重复 | `text.bin` / `cfg.bin` 或 C 数组 |
| 字形 | TTF/OTF 或原版字形页 | `fontTools` 切子集 → 栅格化成 A8 位图页 + 索引 | `glyph_*.bin` + `glyph_index.bin`（KimiKiss：512×512，15×17 格放大到 24×28） |
| 背景 | 原版图 | 缩放到目标有效区（如 389×272 或 640×448） | `bg/*.jpg` 或 raw RGBA |
| 立绘/图集 | 原版图/切片信息 | 合并图集、按需 RGBA4444/预乘、打尾标 | `graph2/` + `*_map.bin`，或 `tex.pack` |
| 小图/UI | 原版图 | 保持 1:1 或 9-slice 信息 | `graph0/` |
| BGM/语音 | WAV/OGG/ADX/FSB5 | 转 MP3（单声道/立体声按需），记录循环点 | `bgm/*.mp3` + `bgm_map.bin`（`loop_start_ms/loop_end_ms`） |
| SE | WAV/ADX | 转 WAV（或 WA2 IMA），短音直接 PCM | `se/*.wav` |
| 口型 | 口型表 | 按语音切帧 → 索引 | `voice/*.mp3` + `voice_map.bin` + `env/*.bin` |
| 视频 | mp4/webm/PSS | ffmpeg → MJPEG/PSP 视频（工具库 `psp-video`） | `video/*.mjpg` + 表 |
| 字符映射 | 原版编码表 | cp932/GBK → Unicode | `psp/src/k2charmap.c`（或 `charmap.bin`） |
| 图标 | 任意 | 生成 `ICON0.PNG`（144×80）、`PIC1.PNG`（480×272） | `psp/ICON0.PNG`、`PIC1.PNG` |
| 全量校验 | 以上 | 缺失清单、体积、交叉引用 | `manifest.txt` |

> 表里文件名是 KimiKiss 的惯例，新工程可自定，但**每类资源必须有对应构建脚本 + 校验**。

---

## 2. 图片：离线预转（raw RGBA + 12 B 尾标）

真机 `probe` 实测：瓶颈是 **CPU 解码**，不是读盘（bg 389×272 JPG ~145 ms，其中 ~140 ms 解码；graph2 512×512 PNG ~166 ms = 92 ms 解码 + 17 ms 预乘；graph0 小图 ~21 ms/张）。

- `make_raw.py` 把图解成 RGBA（非 bg 图在这里按 `div255` 预乘并打标）：
  ```
  offset 0          w*h*4 B RGBA8888（已预乘时 flag 置位）
  offset len-12     "K2BG" u16 w u16 h u32 flags   (flags bit0 = 已预乘)
  ```
- loader `tex_raw_load()` 先查 raw，缺文件/尾标坏回退原 jpg/png。
- 效果：bg 145→56 ms、graph2 150–190→93 ms、graph0 21→7 ms。

**分辨率策略**：原版 1280×720/1920×1080 时先按有效显示区缩放（例如 PSP 480×272 全屏，或 640×448 渲染后缩到 480×272）；缩放用高质量重采样（Lanczos），**不要运行时缩放**。

---

## 3. `tex.pack` + `tex.idx`（K2P2 打包）

- `make_raw.py --pack` 把三类 raw 拼成单个 `tex.pack`（KimiKiss：2138 entries / 1.227 GB）。
- `tex.idx` = `"K2P2"` + u32 count + count × 20 B `(u32 kind, u32 id, u32 off, u32 size, u32 run)`，按 `(kind,id)` 排序。
- `run` = 该 blob 到所在突发 run 末尾的字节数（非 graph0 = size）。
- **突发重排 `burst_order()`**：扫真机日志 `texload k= id= … t=`，按 tick 间隔 ≤15 ms 分突发，把同突发首次出现的 graph0 id 相邻放置（KimiKiss：66 run / 218 id；典型 25 张 654 KB、20 张 819 KB、21 张 526 KB 各落一个 run）。
- loader：`tex_pack_init()` 读 `tex.idx`（magic 不对/缺失 → 回退逐文件 raw）；`tex_pack_find()` 二分；blob ≤1 MB 走读前瞻窗口，>1 MB 走 `rawio pack` 直接 `lseek+read` 进池；无索引回退 `rawio file`。

---

## 4. 音频与视频

- BGM/语音 → MP3（`lame`/ffmpeg），采样率 44.1 kHz；语音可降为单声道 32–64 kbps 省空间（注意真机单声道解码输出 2304 B/帧，见 `09-audio.md` §2）。
- SE → WAV PCM 16-bit（短音直接内存混音）。
- 循环点：从原版音频元数据或脚本里取 `loop_start/loop_end`，写进 `bgm_map.bin`；拿不到就用整曲循环并在 `交接文档` 记「循环点未知」。
- 视频：`ffmpeg -i in.mp4 -vf scale=480:272 -q:v 5 out.mjpg` 或工具库 `psp-video`；PSP 不能解 H.264/VP9。
- **Unity 音频**：`AudioClip` 导出可能是 `.fsb`（FMOD）或 OGG → 先转 WAV 再进管线；3D 空间音效在 2D 游戏里直接忽略。

---

## 5. 体积与内存预算（开工前算清）

| 约束 | 数值 | 应对 |
|---|---|---|
| 记忆棒空间 | 通常 ≥ 1–2 GB 可用 | 语音可保留，视频/图降采样 |
| 单次读盘 | 真机 ~14 MB/s 裸 I/O，open 5–22 ms | 打包 + 突发重排（§3） |
| 连续池 | 20 MB（见 `07-memory.md`） | 单张解码后 ≤ 1 MB（512×512 RGBA 正好 1 MB） |
| 纹理缓存 | 8 MB（30–90 张） | 图集尺寸别超 512×512，避免一次突发超预算 |

体积检查：`check_assets.py` 输出每类资源总大小与最大单文件；`tex.pack` 目标 ≤ 1.3 GB（KimiKiss 量级）。

---

## 6. 校验与验收

```bash
py tools/psp/check_assets.py [--trace]     # 缺文件/体积/交叉引用 → manifest.txt
py tools/psp/verify_script_bin.py          # 脚本容器往返校验
```

验收门：
- [ ] `check_assets.py` 0 问题；每类资源数量与阶段 1 `manifest.txt` 对得上
- [ ] 脚本容器往返一致；字库覆盖游戏实际用到的全部字符（抽文本统计，缺字 = 方块）
- [ ] 图片全部离线预转；无运行时解码路径（或保留回退但日志 0 次）
- [ ] `tex.pack` / `tex.idx` 生成且 `tex.idx` 能被 loader 解析
- [ ] 体积与最大单文件记录进交接文档
- [ ] 改 `script.json` 不新增 selector 名/字面量（旧存档按序号恢复）

---

## 7. 常见坑

- **缺字**：先统计游戏文本里所有码位，再切字体子集；KimiKiss 用 `build_charmap_bin.py` 生成 cp932→Unicode。
- **预乘 alpha**：非 bg 图离线按 `div255` 预乘并打标，运行时不再算。
- **半透明缩放**：运行时缩放会引入误差与耗时；能在离线做的缩放都离线做。
- **音频循环点**：MP3 编码器会加前后静音（gapless 信息 PSP 不认）→ 循环点用毫秒表 + 解码器定位（`09-audio.md` §2）。
- **版本**：管线脚本带版本号/日期，产物 manifest 记录；换资源后先 `check_assets.py` 再打包。
