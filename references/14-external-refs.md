# 14 · 外部参考（skill / 仓库清单、已吸收内容、范围边界）

> 本 skill 的定位是**视觉小说 / ADV（2D）→ PSP 的端到端流程**。下面这些外部仓库是它的养分来源，也是超出范围时的去处。使用前自行核对 LICENSE 与合法性边界（多数项目要求自备合法游戏数据，不含游戏资源）。

---

## 1. 已吸收进本 skill 的内容

| 来源仓库 | 是什么 | 吸收到哪里 |
|---|---|---|
| [SandstoneDev/psp-developer](https://github.com/SandstoneDev/psp-developer) | PSP 自制程序开发 skill（pspdev/PSPSDK、EBOOT、真机陷阱、测量纪律；许可证 PS2RC License 1.2，fork 需署名） | `05-build.md` §5（编译/启动期陷阱）、`06-psp-backend.md` §7（硬件/OS 事实、退出顺序）、`08-render-loading.md` §1.5b（记忆棒 I/O 实测与规则）、`11-device-debug.md` §7–8（仪器化、A/B、复测模板）、`12-delivery.md` §8（USB 拷贝安全） |
| [RobertPeng/agent_skills](https://github.com/RobertPeng/agent_skills) → `unity-asset-extract` | Unity 资源提取 skill（UnityCFS 头、TypeTree-stripped "Unreadable"、Il2CppDumper/DummyDll、UnityPy 版本回退、AssetRipper 用法、故障表） | `02-reverse-assets.md` §3.8–3.12 |
| [duckop102/game-ripper](https://github.com/duckop102/game-ripper) | Claude Code skill：Unity 手游 APK/XAPK 拆包、AssetRipper 无头/HTTP API、Cpp2IL、音频去重分类、证据标签报告 | `02-reverse-assets.md` §3.10（AssetRipper headless API、分工与版本限制） |
| [vgrichina/re-skill](https://github.com/vgrichina/re-skill) | 复古 ROM → Web 的长程逆向 skill（`REVERSE.md` / `labels.csv` / `dead_ends.md` / `re_loop.sh`，10 次调用死胡同规则） | `00-roadmap.md` §6（长程工作文件）、`SKILL.md` 铁律 18 |
| [rehan-remade/universal-modder](https://github.com/rehan-remade/universal-modder) → `reverse-engineering` | 按代码类型选逆向工具、未知格式 round-trip 校验、把发现写进 MODLOG | `00-roadmap.md` §6（`recon.md` 记发现）、`02-reverse-assets.md` §1（导出即校验） |
| [trilwu/secskills](https://github.com/trilwu/secskills) → `reversing-unity-il2cpp` | Mono/IL2CPP 判定、Il2CppDumper/Il2CppInspector 备选、版本不匹配的常见失败 | `02-reverse-assets.md` §3.1/§3.3/§3.9 |

---

## 2. 其他相关仓库（未直接吸收，可自行取用）

| 仓库 | 是什么 | 何时看 |
|---|---|---|
| [SandstoneDev/universal-ps2-recompiler](https://github.com/SandstoneDev/universal-ps2-recompiler) | PS2 → PSP 移植 agent kit（12 个 skill + 知识库 + 自动下载校验 PS2RC） | 想做「PS2 静态重编译」而不是重写引擎时；仓库状态自行确认 |
| [SandstoneDev/PS2RC](https://github.com/SandstoneDev/PS2RC) | PS2 → PSP 静态重编译器本体 | 同上 |
| [P4nda0s/reverse-skills](https://github.com/P4nda0s/reverse-skills) | 逆向 skill 集：`rev-u3d-dump`（IL2CPP 符号 → IDA/Ghidra 脚本）、`rev-frida`、`rev-unicorn-debug` 等 | IL2CPP 方法体要上 Ghidra/IDA 时 |
| [dslsdzc/rev-skills](https://github.com/dslsdzc/rev-skills) | 大型逆向 skill 集：`re-game`（Unity/Unreal）、`re-console` 等 | 需要更广的逆向工具箱时 |
| [Byrgenwerth-Labs/Game-Decompilation-Skill-For-Claude](https://github.com/Byrgenwerth-Labs/Game-Decompilation-Skill-For-Claude) | 字节一致反编译方法论（orchestrator + 并行 matcher + worktree 合并） | 有源码级重编译需求时 |
| [gameport.games/systems/psp](https://gameport.games/systems/psp) | PSP 重编译/原生移植项目索引（100+ 项目） | 找同类游戏的移植先例 |
| [pspdev](https://github.com/pspdev) | PSPSDK / 工具链 / 文档（`vfpu-docs`、`psp-ghidra-scripts`、`ebootsigner`、`psplinkusb`） | 查系统 API 与工具 |

---

## 3. 范围边界：3D / 硬件加速资料去哪看

本手册主线是 2D 视觉小说，**不包含**以下内容；需要时直接读 `psp-developer` 的对应 references：

| 主题 | 在 `psp-developer` 的位置 |
|---|---|
| sceGu/sceGum 渲染、GE 几何/纹理/UV/调色板 | `references/rendering.md`、`textures-uv.md`、`ge-arithmetic.md` |
| VFPU 数学 | `references/vfpu-math.md` |
| Media Engine（视频/音频解码加速） | `references/media-engine.md`、`movies-mpeg.md` |
| 超频 / 电源 / 睡眠 / 退出 | `references/overclocking.md`、`power-exit-sleep.md` |
| 流式架构 / 内存压缩 / 性能剖析 | `references/streaming-architecture.md`、`ram-compression.md`、`optimization-profiling.md` |
| PSPLink / 调试工具 / 真机 A/B | `references/debug-tools.md`、`instrumentation.md`、`real-hw-gotchas.md` |
| 从 PC C++ 代码库移植（3D 引擎） | `references/porting-pc-codebases.md` |

> 视觉小说用不到的：GE/GU、VFPU、Media Engine、物理、3D 流式地图。遇到「必须上 3D」的需求，先按 `00-roadmap.md` §2.2 裁剪或劝退。

---

## 4. 与外部 skill 并存时的注意

- 本机用户级 skill 目录只保留 `game-to-psp-port` 一个移植 skill，避免多个 skill 同时触发互相打架；需要 psp-developer 的 3D 资料时按上表直接查它的仓库，不必安装。
- 若自行安装 `psp-developer`：它的 `scripts/doctor.py` 可做构建环境自检，`scripts/port_audit.py` 可扫源码里的高代价模式（对 VN 也有参考价值：heap size、open 次数等）。
- 许可证：`psp-developer` 为 PS2RC License 1.2（fork 须署名 SandstoneDev 与本仓库及社区）；`universal-modder`、`re-skill` 为 MIT；其余以各自仓库为准。
