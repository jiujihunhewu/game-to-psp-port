# game-to-psp-port

> 视觉小说 / ADV（2D）游戏移植到 PSP 的分阶段工程手册与工具包（Agent Skill 格式）。
> 来源引擎不限：PS2 / PC 自制引擎、Unity（Mono / IL2CPP）、其他现成引擎。

以 KimiKiss（PS2 视觉小说 → PSP，2026-12-28 → 2027-01-01 完整实战）为蓝本，并吸收了社区 skill（`psp-developer`、`unity-asset-extract`、`game-ripper`、`re-skill`、`universal-modder`）的可迁移经验。

## 安装

把整个仓库放进你的 Agent skills 目录，目录名保持 `game-to-psp-port`：

```bash
# Claude Code / 通用 Agent Skills
git clone https://github.com/jiujihunhewu/game-to-psp-port.git ~/.claude/skills/game-to-psp-port

# WorkBuddy（本机实际路径）
# C:/Users/admin/.workbuddy-ai/skills/game-to-psp-port/
```

Agent 在遇到「移植游戏到 PSP」「Unity 视觉小说上 PSP」「PS2 游戏移植」「排查 8002013C / OOM / 电流声 / 卡顿 / 加载慢」等任务时会自动加载；也可以直接说「用 game-to-psp-port」。

## 范围

- **做**：2D 视觉小说 / ADV（背景 + 立绘 + 文本 + 音频 + 简单转场/动画），来源为 PS2/PC 自制引擎、Unity Mono/IL2CPP 或其他引擎。
- **不做**：3D 游戏、物理、Shader 后处理、Live2D/Spine 运行时（裁剪或劝退）。PSP 的 GE/GU、VFPU、Media Engine 资料在 `references/14-external-refs.md` 里指向外部来源，不进入主线。

## 三条路线（阶段 0 决定）

| 路线 | 适用 | 做法 |
|---|---|---|
| A. 兼容 VM 重写 | PS2/PC 自制字节码 VM | 反汇编 opcode → 写 C VM → 脚本原样跑（KimiKiss 路线） |
| B. 资源抽取 + 逻辑重建 | Unity 2D 视觉小说 / ADV | AssetRipper / UnityPy 抽资源，C# 只当规格，用通用 ADV 引擎重放 |
| C. 转格式 | NScripter / KiriKiri / RPGMaker / Ren'Py 等 | 解包 → 转成自有脚本/资产 |

## 九个阶段

| 阶段 | 内容 | 参考 |
|---|---|---|
| 0 侦察与裁剪 | 识别引擎/格式、资源与逻辑清单、五条裁剪 | `references/01-recon.md` |
| 1 逆向资源 | 通用逆向 + PS2/PC 归档与 VM + Unity 专章（UnityCFS、TypeTree-stripped、AssetRipper headless、UnityPy、Il2CppDumper） | `references/02-reverse-assets.md` |
| 2 资产管线 | 离线转码/打包/校验、`tex.pack` | `references/03-asset-pipeline.md` |
| 3 引擎与逻辑 | 共享 C 引擎、ADV 解释器、PC 驱动 `k2test` | `references/04-engine.md` |
| 4 编译 | pspdev、Makefile、导入库 8002013C、`fixup_imports.py`、编译期陷阱 | `references/05-build.md` |
| 5 PSP 平台后端 | 入口/渲染/音频/输入/存档、PPSSPP vs 真机 | `references/06-psp-backend.md` |
| 6 内存 | 自适应堆、20 MB 连续池、预算/回收 | `references/07-memory.md` |
| 7 性能 | 加载（突发读/预读/记忆棒 I/O）、软件渲染、音频三线程 | `references/08-render-loading.md`、`09-audio.md` |
| 8 验证与真机 | 四流回归、帧对比、PPSSPP 冒烟、真机 diag 循环 | `references/10-verification.md`、`11-device-debug.md` |
| 9 交付 | memstick、zip、README、md5、USB 拷贝安全、清理 | `references/12-delivery.md` |

另：`references/00-roadmap.md`（总览/长程工作文件）、`13-case-kimikiss.md`（案例）、`14-external-refs.md`（外部来源与许可证）。

## 随附脚本（`scripts/`）

| 脚本 | 用途 |
|---|---|
| `scaffold.py` | 新建移植工程骨架（目录、`psp/Makefile`、`fixup_imports.py`、`docs/{recon,logic,dead_ends}.md`、README/交接文档骨架、`psp.ini`） |
| `fixup_imports.py` | PSP ELF 导入表重建（`-lpspuser` 构建必用，配合 `NO_FIXUP_IMPORTS=1`） |
| `diag_report.py` | 解析真机 `diag.err`：内存/性能/音频/加载失败/rawio 汇总 |
| `make_zip.py` | memstick 目录打 zip（STORED，保留 `PSP/GAME/<Game>/` 前缀） |
| `deploy_ppsspp.py` | 部署到 PPSSPP 游戏目录（小文件复制 + assets Junction） |

模板：`assets/templates/Makefile.psp`、`assets/templates/psp.ini`。

## 快速开始

```bash
py scripts/scaffold.py --dir E:/PS2Port/NewGamePSP --name NewGame --title "NewGame PSP"
# 然后按 references/00-roadmap.md 阶段 0 → 9 推进
```

## 验证

- `SKILL.md` frontmatter（`name` / `description` / `agent_created`）通过 Agent Skills 校验；
- 文档间引用、文件清单、脚本语法与实跑（`scaffold.py`、`diag_report.py`、`make_zip.py`、`deploy_ppsspp.py --help`）均已检查；
- `diag_report.py` 在真实真机日志（PSV Adrenaline，68 s / 110 s）上验证输出正确。

## 来源与许可

本仓库为原创整理的流程文档与脚本（`fixup_imports.py` 来自 KimiKiss 移植工程）。文中引用的外部项目（`psp-developer`、`unity-asset-extract`、`game-ripper`、`re-skill`、`universal-modder` 等）版权归各自作者，许可证与范围边界见 `references/14-external-refs.md`。未包含任何商业游戏资源或 SDK 代码。
