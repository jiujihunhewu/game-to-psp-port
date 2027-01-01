# 01 · 阶段 0：侦察与裁剪

> 目标：半小时内回答「这是什么引擎、资源长什么样、逻辑在哪、要砍什么」。产出 `README.md`（含五条裁剪）+ 工作文档 + 交接文档骨架。

---

## 1. 识别引擎（看目录结构，别猜）

| 特征 | 引擎/形态 | 下一步 |
|---|---|---|
| `UnityPlayer.dll`、`*_Data/Managed/Assembly-CSharp.dll`、`globalgamemanagers`、`level0`、`sharedassets*.assets`、`*.resS` | **Unity（Mono）** | `02-reverse-assets.md` §3；C# 可反编译 |
| `*_Data/il2cpp_data/Metadata/global-metadata.dat`、`GameAssembly.dll` 或 `libil2cpp.so`、`*.assets` | **Unity（IL2CPP）** | `02-reverse-assets.md` §3.3；先 Il2CppDumper |
| `*.unity3d`、`*.bundle`、`*.ab`（AssetBundle 魔数 `UnityFS`） | Unity AssetBundle | 同上，AssetStudio/UABEA 直接开 |
| 游戏根有 `SYSTEM.CNF`、`SLPS_*.??`/`SLUS_*.??`、`DATA/*.ARC`、`*.AFS`、`*.PACK`、`*.BIN` 分卷 | PS2 光盘 | `02-reverse-assets.md` §2 |
| `*.nsa/*.nsc`、`*.xp3`、`*.arc`+`*.rcf`、`Game.rgss*`、`data.win` | NScripter / KiriKiri / RPGMaker / GameMaker | 找现成解包器；`02-reverse-assets.md` §4 |
| `www/`、`js/`、`*.pak`、`*.assets`（非 Unity 魔数）、`*.lua` | Web/自研/Lua 引擎 | 看脚本是否明文；`02-reverse-assets.md` §4 |

**快速判定命令**：

```bash
# 目录里都有什么扩展名（按数量排序）
find <game_dir> -type f | sed 's/.*\.//' | sort | uniq -c | sort -rn | head -20
# 大文件（决定内存/加载策略）
find <game_dir> -type f -size +10M -exec ls -lh {} \; | head
# 魔数（UnityFS / CRI / 自定义）
for f in <game_dir>/*; do head -c 16 "$f" | strings | head -1; done
```

Unity 判定补充：`*_Data/` 目录存在即 Unity；看 `Managed/` 是 DLL 还是 `il2cpp_data/` 判断 Mono/IL2CPP。

---

## 2. 摸清「资源」与「逻辑」

### 2.1 资源清单（按类型列：数量 / 单文件大小 / 格式 / 是否需要解码）

- 背景 / 立绘（是否差分：face/eye/mouth）/ UI / 图标 / 图集
- 字体（TTF/OTF/位图/Unity TMP SDF 图集）
- 文本（剧本、选项、UI 文案、字库）
- 音频：BGM / SE / 语音（是否带口型）/ 视频
- 动画/特效（序列帧、Spine、Live2D、Unity AnimationClip/Timeline）
- 3D 资源（Mesh/材质/Shader）——**通常裁剪**
- 配置/存档：设置项、已读标记、解锁表、PlayerPrefs

### 2.2 逻辑在哪（决定路线 A/B/C）

- **字节码 VM**（PS2/PC 自制）：找方法表、opcode 分发表、字面量池；字段槽号看 `type` 不看数组下标；`jmp_w/jmp_false_w` 偏移相对指令起始。
- **C#（Unity）**：`Assembly-CSharp.dll` 反编译（dnSpy/ILSpy）→ 找 `MonoBehaviour` 的 `Update/Start/OnClick`、剧本加载器、存档、场景切换；IL2CPP 用 Il2CppDumper 出 `dump.cs` + `script.json`。
- **脚本文件**（Lua/JSON/文本）：先确认是否明文；有 `.lua` 或 `TextAsset` 里是 JSON/剧本的，**直接读，不用逆 VM**。
- **现成引擎脚本**：找格式文档/解包器（NScripter `0.txt`、KiriKiri `.ks`、RPGMaker `Map*.json`）。

### 2.3 原版行为基准（oracle）

- 能录屏/截图的原版流程 → 记录关键场景（标题 → 序章 → 选项 → 存档 → 读档）的**时间点、画面、文本、BGM**。
- 有 PC 版/粉丝 wiki/攻略 → 用来自动生成「路线脚本」（开环 pad）与期望轨迹。
- 若有现成 Python 参考引擎（如 `KimiKissPC/pc/play.py`），**它就是黄金轨迹 oracle，不要重写**。

### 2.4 工具库

先看本机工具库（路径以实际为准）：`E:/移植工具库/` —— `PSP移植AI复用工具`（`psp_ai.py find/audit/budget/audio/psbk/verify`）、`PSP移植统一约定.md`（图片 RGB565/RGBA4444+zlib、WA2 IMA 音频、psp-video）、`psp文字游戏移植快捷键约定.txt`、`PSP稳定性回归/check_text.py`、各游戏复用工具、`目录索引.json`。
文档里的路径可能写成 `F:/pspyiz`，本机实际在 `E:/`，先 `ls` 确认。

---

## 3. 定五条裁剪（写进 README，不中途改）

以 KimiKiss 为例（新工程按实际替换）：

1. 砍非主线：特典剧场、占卜、音乐试听。
2. 音频全部离线转码：PSP 只播（BGM/语音 MP3、SE WAV）。
3. 不做 16:9 重排：640×448 等比缩放 + 左右黑边（480×272 里有效区 389×272，`xoff=46`）。
4. 只支持 64 MB 机器（PSP-2000/3000 / PSV Adrenaline）。
5. 存档只做单槽整堆快照（无缩略图 / 多槽 / 跨版本）。

Unity 游戏的裁剪写法示例：

1. 只做 2D 剧情层：3D 场景、粒子、Shader 后处理、物理全砍。
2. 资源降采样：1920×1080 → 640×448（或 480×272 直出），立绘统一 RGBA4444/PNG 预转。
3. 视频转 MJPEG/PSP 视频；TMP 字体离线烘成位图图集 + 字形表。
4. 只支持 64 MB 机器。
5. 存档重写为键值表（不用 PlayerPrefs 布局）。

---

## 4. 文档与目录

- `README.md`：范围、五条裁剪、路线、当前状态、构建运行、已知差异。
- `PSP移植工作文档.md`：架构、模块映射、资产管线规格、里程碑、验收标准、风险。
- `交接文档.md`：§0 一句话现状、§1 交付物（md5）、§2–4 怎么跑/构建/回归、§5 代码地图、§6 已验证结论（每轮 `### 6.N`）、§7 踩坑、§8 待办、§9 用户约定、§10 检查清单。
- 长程工作文件（阶段 1 起持续写，见 `00-roadmap.md` §6）：`docs/recon.md`（发现 + 任务清单）、`docs/logic.md`（逻辑规格）、`docs/dead_ends.md`（死胡同）。
- 目录骨架用 `scripts/scaffold.py` 生成（见 `00-roadmap.md` §4）。
- 备份：改代码前 `cp` 到 `build/backup/YYYYMMDD_HHMM/`（源文件 + 旧 EBOOT）。

---

## 5. 阶段 0 验收门

- [ ] 引擎类型已确定（Unity Mono/IL2CPP、PS2 自制、其他）
- [ ] 每类资源至少有 1 个成功解包/打开样例
- [ ] 逻辑载体已定位（VM 字节码 / C# 程序集 / 脚本文件 / 配置表）
- [ ] 五条裁剪写进 `README.md`
- [ ] 三份文档骨架就绪，`scaffold.py` 生成目录树
- [ ] 路线（A/B/C）与工作量判断已写进工作文档
