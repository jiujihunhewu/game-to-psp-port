# 13 · KimiKiss 案例档案（可直接翻阅的参考实现）

> 本案例走的是**路线 A（PS2 自制字节码 VM 兼容重写）**，覆盖阶段 0–9 全流程；Unity 路线（B）的逆向与逻辑重建见 `02-reverse-assets.md` §3 与 `04-engine.md` §2.2。

---

## 1. 路径

| 项 | 路径 |
|---|---|
| 工程根 | `E:/PS2Port/KimiKissPSP` |
| PC 参考工程（只读基线） | `E:/PS2Port/KimiKissPC`（`pc/play.py` Python 参考引擎、`tools/` 提取工具、`docs/ref/` 总结） |
| 原游戏数据 | `E:/PS2Port/KimiKiss` |
| 构建工具链 | `E:/PS2Port/tools/pspdev`、`E:/PS2Port/tools/msys64`、`E:/PS2Port/tools/pspbuild.sh`、`E:/PS2Port/tools/ziglang/zig.exe` |
| PPSSPP | `E:/模拟器/PPSSPP/ppsspp 1.15.3/PPSSPPWindows64.exe` |
| PSV（Adrenaline 记忆棒） | `F:/pspemu/PSP/GAME/KimiKiss/` |
| 工具库 | `E:/移植工具库/`（`PSP移植AI复用工具`、`PSP移植统一约定.md`、`PSP稳定性回归`、`psp-video`、各游戏复用工具） |

## 2. 代码地图（`psp/src/`）

| 文件 | 职责 |
|---|---|
| `pspmain.c` | PSP 入口：读 `psp.ini` → 找 assets → 建 VM/渲染器/音频 → 主循环（`sceCtrl` 或 padfile → 50 ms 切片调度 → 脏帧渲染 → present）；diag/prof/shots/待机恢复 |
| `k2main.c` | PC 控制台驱动 `k2test.exe`（trace / 截图 / 存读档 / `--keyboard`） |
| `k2vm.c` | 字节码 VM（386 类 / 5075 方法 / 78 opcode / 显式帧栈 / 异常 / GC） |
| `k2builtins.c` | Array / String / Integer / Float / Vector / Dictionary / Iterator / System |
| `k2sched.c` | KThread / sleep 最小堆 / 虚拟时钟 / `on_time` |
| `k2native.c` | 13 类 108 原语（含 `MemoryCard` 落盘、`sprite_spin` 等） |
| `k2assets.c` | `script.bin` / 字形页 / 图 / 音频表 / 口型表加载（`setvbuf 64 KB`） |
| `k2charmap.c` | cp932 → Unicode 表（工具生成） |
| `k2audio.c` | 脚本可见音频状态机 + 事件轨迹 + 口型（PC/PSP 共用，不发声） |
| `k2pspaudio.c` | PSP 音频后端：输出(0x18)/解码(0x1C)/读盘(0x1C) 三线程、ring、`sceMp3` 循环、SE 混音、`pcmdump` |
| `k2render.c` | 480×272 软件渲染：640×448 等比缩放（有效区 389×272，`xoff=46`）、预乘 alpha、整数双线性、`RectCache`/`ParsonCache`/bg/bgx/bgf、连续池、`rot_blit` 定点仿射、`tex.pack` loader、`diag`/`prof` |
| `k2axis.S` | PSP 手写 allegrex 轴向预乘双线性内核（与 C `axis_row_pm` bit-exact） |
| `k2save.c` | 单槽整堆快照 `save.bin`（`K2PSP1\0` + CRC32 + `k2_atomic_write` + `.bak`） |
| `k2input.c` | `sceCtrlPeekBufferPositive` + 时间戳去重 + 摇杆折算；PC Win32 键盘后端 |
| `k2menu.c` | SELECT 存读档界面（开发 harness，`menu=1` 才启用，默认关） |
| `psp/tools/fixup_imports.py` | PSP ELF 导入表重建 |
| `psp/Makefile` | pspdev 构建；`NO_FIXUP_IMPORTS=1`、`-lpspuser`、`-lc` 最前 |

## 3. 工具（`tools/psp/`）

`build_script_bin.py` / `verify_script_bin.py` / `build_glyph_atlas.py` / `build_images.py` / `build_audio.py` / `build_voice.py` / `build_charmap_bin.py` / `check_assets.py` / `make_raw.py`（raw + `--pack` + `burst_order`）/ `make_icons.py` / `make_pbp.py` / `make_zip.py` / `compare_trace.py` / `compare_frames.py` / `route_check.py` / `route_matrix.py` / `deploy_ppsspp.py` / `patch_script_scroll.py` / `make_bg_raw.py`。

## 4. 关键数字（2026-12-31 最终版）

| 项 | 值 |
|---|---|
| 交付 EBOOT | `693,216 B` md5 `c1d0258f6aaf5224ddeb402e93ad6dab`（psp / memstick / PSV 一致） |
| `tex.pack` | `1,227,465,976 B` md5 `a3937de7872ed8a52f1392c9f8d4a1e9`（2138 entries，K2P2） |
| `tex.idx` | `42,768 B` md5 `3b0be25cbae6b2d8128850bb53aa0d6d` |
| `k2test.exe` | `589,824 B` md5 `a4251803a18e7b165f9dbcc562e8cd35` |
| `KimiKissPSP_memstick.zip` | `1,754,150,640 B`（39,468 文件 / 1667.1 MB，STORED）md5 `570af0f68965bec6756079a3b532d5da` |
| 四流回归（60 s） | gfx 531/531、talk 13/13、text 15/15、audio 276/276 → `RESULT: MATCH` |
| 真机内存（68 s / 110 s） | arena 39.10 / 40.47 MB；avail 6.04 / 5.78 MB（min 4.80）；pool free 5.75 / 4.16 MB；oom=0 trims=0 gcs=0 |
| 纹理加载（raw 前→后） | bg 145→56 ms；graph2 150–190→93 ms；graph0 21→7 ms |
| 突发加载 | 25 张 654 KB 169 ms（25 次 read）→ 合并 1 次读段 |
| 旋转背景 | 285–290 ms/帧 → 定点内核（`render_max_us` 541,739 待复测） |
| 真机 I/O | stdio 1 KB 1.22 MB/s → 64 KB 10 MB/s → 裸 I/O 14 MB/s；open 5–22 ms；read ~6 ms + 10 MB/s；memcpy 88 MB/s |

## 5. 文档索引（`E:/PS2Port/KimiKissPSP/`）

- `README.md`：范围、五条裁剪、当前状态、已知差异。
- `PSP移植工作文档.md`：架构、模块映射、资产管线规格、里程碑、验收。
- `交接文档.md`：**§5 代码地图、§7 踩过的坑（84 条）、§6.1–§6.37 每轮根因/验证/md5**；新工程出问题先在这里 grep 症状关键词。
- `总结文档_2026-12-31.md`：内存专题（真机内存地图 / 预算与回收 / 演进踩坑 / 日志读法 / 余量）+ 加载/渲染优化 + 验证 + 清理 + 交付。
- `docs/图片离线预转评估_2026-12-31.md`、`docs/类层次梳理.md`、`docs/ref/`（PC 版总结）。
- `build/backup/20261231_psv/diag_psv_*.err`：真机日志样本（`diag_psv_win_2210.err` 110 s、`diag_psv_rot_2242.err` 68 s、`diag_psv_probe*.err`）。

## 6. 踩坑速查（84 条浓缩，按主题）

- **脚本/VM**：字段槽号看 `type`；`jmp_w/jmp_false_w` 偏移相对指令起始；`sub` 是 `a-b`；`send argc` 必须等于 arity；selector 按序号存档（不能加新 selector）；`auto.log` ≠ 可回放 pad；pad 带 `seq`。
- **渲染**：预乘 alpha 过滤；源矩形钳制；半透明 quad 不用 floor/ceil；`RectCache` 只淘汰未用；`ParsonCache` 平移无关 + 裁剪位；`*_last == frame_no` 帧保护；`k2axis.S` 与 C bit-exact；`bgfull` 整像素量化属正常；任意角/背景旋转走定点 `rot_blit`；`K2_DEBUG_*` 在 PSP 不可用。
- **内存**：自适应堆；20 MB 连续池；`tex_budget` 按池算；`need_pool` / `pool_room_ok`；失败判据；GC 含 payload；异常线程回收；`k2_psp_heap_avail` 别每帧调；`heapsize` 要绕开 stdio 提前读；低内存每 16 帧检查。
- **音频**：三线程 + 优先级阶梯；ring；预卷 3 帧 + mdb 中和；`retries` 复位；真机 EOF 码；SE 64 位相位；`towrite<=0` 非 EOF；`pcmdump` 离线看波形。
- **平台/构建**：只用 `-lpspuser`；不要 `sceDmac`/`sceNetInet`；`PSP_DISABLE_NEWLIB_SOCKET_SUPPORT`；`fixup_imports.py`；`-lc` 最前；`sceCtrlPeekBufferPositive` + 时间戳去重；PPSSPP ≠ 真机。
- **存档**：`k2_atomic_write` 全套；`MemoryCard.status` 缓存；读档后音频 resync。
- **流程**：改代码先备份；共用代码必跑四流；回归前删 `build/saves`；路线串行；三处 md5 一致；用户未要求不重打 zip；文档记 `§6.N`。
