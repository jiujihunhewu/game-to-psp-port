# 04 · 阶段 3：引擎与逻辑（共享 C 引擎，PC 先行）

> 一份 C 源码两个目标：PC 控制台版 `k2test.exe`（oracle / 回归 / 截图 / 存读档）与 PSP 版 `EBOOT.PBP`。
> 平台差异只隔离在 `pspmain.c` + 平台后端（渲染/音频/输入/存档/`_sbrk`）；游戏逻辑、渲染核心、音频状态机全部共用。

---

## 1. 引擎结构（按职责，文件名可自定）

| 模块 | 职责 | KimiKiss 文件 |
|---|---|---|
| 入口（PSP） | 读 `psp.ini` → 找 assets → 建 VM/渲染器/音频 → 主循环（`sceCtrl` 或 padfile → 切片调度 → 脏帧渲染 → present）→ 退出打 prof | `pspmain.c` |
| 入口（PC） | 控制台驱动：trace / 截图 / 存读档 / `--keyboard` / 开环 pad | `k2main.c` |
| 逻辑/脚本 | VM 或解释器（值/对象/类/方法/opcode/异常/显式帧栈）或状态机 | `k2vm.c`、`k2builtins.c`、`k2sched.c`、`k2native.c` |
| 数据 | 资产表加载（`script.bin`/字形/图/音频表/口型表）、字符映射 | `k2assets.c`、`k2charmap.c` |
| 音频状态 | 脚本可见音频状态机 + 事件轨迹 + 口型（PC/PSP 共用，**不发声**） | `k2audio.c` |
| 表现 | 软件渲染 + 纹理/缓存/池 | `k2render.c` |
| 存档/输入/菜单 | 单槽快照、输入抽象、开发用 SELECT 菜单（默认关） | `k2save.c`、`k2input.c`、`k2menu.c` |
| 平台后端 | 音频设备（sceAudio/sceMp3）、PSP 输入、PSP 存档路径 | `k2pspaudio.c`、`k2pspio.c` |
| 汇编内核（可选） | PSP 手写轴向预乘双线性（与 C bit-exact） | `k2axis.S` |

**设计原则**
- 逻辑与表现分离：`k2audio.c` 只在 PC/PSP 共用层记状态与轨迹，真正出声在平台后端；渲染同理（软件渲染共用，present 在平台层）。
- 帧保护：任何缓存淘汰都不能释放「本帧仍持有指针」的缓冲（用 `last_frame == frame_no` 标记，不是 `tick`）。
- 所有大缓冲走连续池（`07-memory.md`），小对象留 newlib 堆。
- 错误可观测：每个子系统有 `diag` 计数（load failed / oom / decerr / evicts …），真机排错靠这些数字。

---

## 2. 逻辑从哪来（按阶段 0 的路线）

### 2.1 路线 A：字节码 VM（KimiKiss）

- 按 `02-reverse-assets.md` §2.2 的 opcode 表实现；字段槽号看 `type` 不看数组下标；`jmp_w/jmp_false_w` 偏移相对指令起始；`send argc` 必须等于 arity。
- 对象模型：类 → 方法表 → 字节码；内置类（Array/String/Integer/Float/Vector/Dictionary/Iterator/System）单独实现；native 原语表（如 `MemoryCard`、`sprite_spin`）。
- 调度：线程（KThread）+ 虚拟时钟（sleep 最小堆、`on_time`），**不要用真实 `time()`**，否则 PC 回放不可复现。
- selector 表按序号进存档 → 不能新增 selector 名或字面量；新 native 只能复用已有选择器名 + 空闲 arity，方法追加在表尾。

### 2.2 路线 B：Unity 逻辑重建（数据驱动）

把 C# 逻辑翻译成「数据 + 通用解释器」，而不是逐行翻 C：

```
剧本/脚本表（指令流）   ─┐
配置表（角色/立绘/音频） ─┼─→ 通用 ADV 解释器（C） ─→ 渲染/音频状态
存档键值表              ─┘
```

- **指令集**从 `docs/logic.md` 归纳：`say/choice/jump/set/if/bg/bgm/se/voice/show/hide/wait/fade/end` 之类，20–40 条足够覆盖视觉小说/ADV。
- 剧本源（`TextAsset`/JSON/Lua）→ 阶段 2 离线编译成指令表 `script.bin`（文本池 + 指令数组）。
- 复杂玩法（小游戏、卡牌、SLG）单独评估：要么单独写一个模块，要么裁剪。
- C# 里的数值逻辑（伤害、好感度、解锁条件）逐条抄进 `docs/logic.md` 再实现，写单测向量对拍。

### 2.3 路线 C：转格式

把原引擎脚本转成自有指令表（同 B 的格式），尽量保留原语义；转不了的指令显式记 `TODO` 并裁剪。

---

## 3. PC 驱动 `k2test.exe` 用法（KimiKiss 版，新工程照搬参数风格）

```
k2test <assets_dir> <virtual_ms> [--pad=ms:d:trig,...] [--pad-file=path] [--keyboard]
       [--trace-audio] [--trace-gfx] [--trace-talk] [--trace-text]
       [--seed=N] [--slices=MS] [--frame=ppm] [--shot=MS:ppm] [--save-at=MS:file] [--load=file]
```

- 虚拟时钟驱动：`<virtual_ms>` 毫秒后退出；`--pad-file` 开环回放（每行带 `seq`，同一毫秒可多次）。
- 四流 trace：`--trace-gfx/--trace-audio/--trace-talk/--trace-text`（供回归对比）。
- 截图：`--shot=MS:path.ppm` / `--frame=ppm`。
- 调试环境变量（PC 专用；PSP 无 `getenv`，对应 `psp.ini` 键）：
  `K2_DEBUG_UI/RENDER/STAND/GFX/PAD/MC/SAVE`、`K2_POOL_MB`、`K2_TEX_BUDGET`、`K2_DEC_BUDGET_US`、`K2_MEMLOG`、`K2_GCLOG`、`K2_RENDER_PROF`、`K2_FAULT=short|flush|close|verify|bak|commit`、`K2_NO_RECT_CACHE`、`K2_DUMP_*`。
- PC 与 PSP 行为必须一致：所有差异（窗口/键盘、音频设备）只在平台层；逻辑层不允许 `#ifdef _PSP`。

---

## 4. 存档与稳定性（共用层）

- 单槽整堆快照：`K2PSP1\0` 头 + CRC32 + 原子写 + `.bak`（格式可换，机制照搬）。
- **所有落盘写档走 `k2_atomic_write()`**：同目录 `tmp` 写完 `fflush/fclose` 检查 + 回读逐字节比对；原档校验通过才轮转 `.bak`；`rename(tmp,path)` 提交，失败 `rename(bak,path)` 回滚并补 `.bak`；坏主档不得覆盖好 `.bak`；原档存在但不可读 → 返回 -7，什么都不动。
- PC 故障注入：`K2_FAULT=short|flush|close|verify|bak|commit`。
- 读档后必须恢复音频状态（`k2_audio_platform_resync(vm)`）。
- 待机恢复：电源回调只置状态，主循环冻结媒体、丢旧按键、重置时间基准、重连资源（`resume_at=MS` 测试键）。
- Unity 存档迁移：`PlayerPrefs`/JSON 的键值表 → 自有键值表；旧存档兼容按需做。

---

## 5. 阶段 3 验收门

- [ ] PC 能跑 60 s 主线剧情（标题 → 序章 → 选项 → 存读档）
- [ ] 四流 trace 能输出；截图正常
- [ ] 存档原子写 + 故障注入测试通过
- [ ] 逻辑规格 `docs/logic.md` 与实现逐条对得上（或差异已记入 `交接文档` §8）
- [ ] 引擎层零 `#ifdef _PSP`（平台差异全在平台后端）
