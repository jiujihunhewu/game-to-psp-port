# 06 · 阶段 5：PSP 平台后端（入口 / 渲染 / 输入 / 存档 / PPSSPP 差异）

> 到这一步 PC 版已经能跑。本阶段只写「平台层」：`pspmain.c` + 平台后端文件；逻辑层不动（改动要跑四流回归）。

---

## 1. 入口与主循环（`pspmain.c` 模板）

```
读 psp.ini（裸 I/O，先于 stdio：heapsize 要早读）
→ 定位 assets 目录（ms0:/PSP/GAME/<Game>/assets）
→ 建 VM / 渲染器（建池）/ 音频后端
→ 主循环：
    sceCtrlPeekBufferPositive（或 padfile 回放）→ 输入抽象
    → 50 ms 切片调度（虚拟时钟）
    → 脏帧渲染（软件写 framebuffer）
    → present（sceKernelDcacheWritebackRange + sceDisplayWaitVblank）
    → 每 3 s 打 [psp] mem / [psp] perf（diag=1 / prof=1）
→ 退出：打 prof、flush 日志
```

- `getenv` 恒 NULL：真机诊断只走 `psp.ini` 的 `diag=1 / trace=1 / prof=1 / probe=N`。
- `psp.ini` 键（KimiKiss 版，新工程可增减）：`render sync trace prof menu load max_ms padfile shots bench diag probe heapsize texbudget pcmdump audiodump bgmtest iofail voicetest resume_at fastrender`。
- 解析器要容忍缺失键（用默认值）与 `#`/`;` 注释；交付默认：`render=1 sync=1 menu=0 trace=0 prof=0 load=0 diag=1`。

---

## 2. 渲染后端

- 480×272 软件写 framebuffer（16/32 位）→ present 前 `sceKernelDcacheWritebackRange`；KimiKiss 无 GE 路径。
- 布局：原版设计分辨率 → 目标显示区（KimiKiss：640×448 等比缩放到 480×272，有效区 389×272，`xoff=46`，左右黑边）。
- 细节（预乘 alpha、源矩形钳制、半透明 quad 四舍五入、缓存、定点仿射）见 `08-render-loading.md` §2–3。
- 首帧前把所有资源/池就位；渲染器创建时一次性从堆切出连续池（见 `07-memory.md` §3）。

---

## 3. 音频后端

- `k2pspaudio.c`：sceAudio 44.1 kHz 立体声 1024 帧输出 + sceMp3 解码 BGM/语音 + WAV SE 混音；三线程结构、循环、预卷、电流声排查见 `09-audio.md`。
- 音频状态机在共用层 `k2audio.c`（不发声），平台层只负责把状态变成声音；读档/待机恢复后 `k2_audio_platform_resync()`。

---

## 4. 输入

- PSP 后端必须用 `sceCtrlPeekBufferPositive(pads, 16)`（`ReadBufferPositive(mode=1)` 在 PPSSPP 无 vblank 时会死锁）。
- peek 返回最近 16 个样本（≈267 ms），旧样本会重复报边沿 → **只处理 `(int32_t)(ts - last_ts) > 0` 的样本**（`SceCtrlData.TimeStamp` 为 µs 递增）；无时间戳时退回只取最新样本。
- 摇杆折算方向：仅当十字+面键全未按、单轴倾斜 ≥80 时按主轴单向折算**一个**方向位（旧代码无条件 OR 导致 DOWN+LEFT 同时出现、菜单乱跳）。
- 真实输入 `k2_input_poll()` 每轮主循环 poll 一次；`tick_cb` 只在 `--pad-file` 回放时推进脚本按键（否则同帧重复锁存边沿，丢短按/重复触发）。
- `pad_view_valid=0` 让输入变化即时生效（不等下一帧 16.7 ms）。
- 键位约定：用户明确「不改键位」时保持现状（KimiKiss：方向/摇杆移动、○ 确认/推进、× 取消/返回、□/START 菜单、SELECT 保留）。Unity 游戏默认：方向/摇杆选、○ 确认、× 取消/返回、△ 隐藏 UI、START 菜单、SELECT 保留。

---

## 5. 存档与稳定性（平台层）

- 落盘路径：`<appdir>/saves/`（`ms0:/PSP/GAME/<Game>/saves/`）；存档格式与原子写机制见 `04-engine.md` §4。
- 游戏内 `MemoryCard` 不是 stub：`MemoryCard.status` 必须进程内缓存（脚本每 tick 调 2–3 次，不能每次 `fopen`）。
- 读档后必须 `k2_audio_platform_resync(vm)` 恢复 BGM/语音。
- 待机恢复（`resume_at=MS` 测试键）：电源回调只置状态，主循环冻结媒体、丢旧按键、重置时间基准、重连资源；`sceCtrlPeekBufferPositive` 时间戳在恢复后重新基准。

---

## 6. PPSSPP vs 真机（必须记住的差异）

| 项 | PPSSPP 1.15.3 | 真机 / Adrenaline |
|---|---|---|
| 导入库 | 全部 HLE，缺库测不出 | 缺库直接 8002013C |
| `sceMp3Decode` 速度 | 快（~270 µs/块） | ~1 ms/帧（混音线程里解码必欠载） |
| 单声道 MP3 解码输出 | 立体声 4608 B/帧 | 2304 B/帧（`if (ret > 2304) pcm_ch = 2;`） |
| MP3 EOF | 返回 0 或一直零填充 | 返回 `0x80671401` / `0x80671402`（用采样计数兜底） |
| 总内存 | 32 MB 分区 | ~50.5 MB 用户分区（45 MB 堆） |
| `sceKernelTotalFreeMemSize` | 常量（不可作预算依据） | 堆分区外空闲 |
| ms0 读速 | ~8 MB/s | ~14 MB/s（裸 I/O）；open 5–22 ms，read 固定 ~6 ms |
| 内存压力 | 默认大堆，测不出碎片/trim bug | 低内存才会触发 |
| `sceMp3ReserveMp3Handle` | 最多 2 个句柄（取最小空闲） | 内核分配 |
| 键盘/手柄 | 可能有按键冲突（`controls.ini`） | 物理两路不冲突 |

**结论**：任何新导入库、新线程、新缓存、新缓冲、新解码路径，都要真机启动一次；PPSSPP 通过只能当「语法/冒烟通过」。

---

## 7. PSP 硬件/OS 事实速查（视觉小说用得到的）

> 只列 2D 视觉小说/ADV 会碰到的。GE/GU 硬件 3D、VFPU、Media Engine、超频、PSPLink 等见 `14-external-refs.md`（不在本手册主线）。

- CPU：MIPS Allegrex 333 MHz，**无 FPU**（浮点全是 libgcc 软调用）；VFPU 存在但 VN 不用。
- 内存：用户分区 ~50.5 MB（PSV Adrenaline）/ 64 MB 机型；PSP-1000 32 MB 需更紧的预算。ARK 下 `scePowerGetCpuClockFrequency` 不可信（可能实跑 ~454 MHz），性能数字以 timed-loop 标定为准。
- 栈：线程栈 KB 级（音频线程 32 KB）；主线程栈按 pspdev 默认；**线程栈从用户分区扣，不从 newlib 堆扣**。
- 屏幕：480×272；软件写 16/32 位 framebuffer 后 `sceKernelDcacheWritebackRange` 再 present。
- 音频块：`sceAudioOutputBlocking` 1024 帧 = 23.22 ms/块；内核每 64 样本 DMA 从游戏内存取，返回后 **~1.5–3 ms** 内必须交下一块。
- 线程优先级数值越小越高：`混音 0x18 > 解码/读盘 0x1C > 主线程 0x20`（KimiKiss 实测阶梯）；严格优先级调度下低优先级加载线程会饿死，等待数据时要临时提优先级。
- 记忆棒：`open` 15–22 ms/次（命中与未命中一样贵；KimiKiss 5–22 ms，PSP-3000/3008 15–18 ms）；顺序读 ~14–16 MiB/s；随机 1–4 KB 读 1.5–2.6 ms；**同时打开文件约 8 个**，超了报 `0x80020320`（`MFILE`），`fopen` 会变成 `errno 0`；写入 ~13 MiB/s（大块），FAT 在 **close 时才记文件大小**。
- `sceIoOpen/sceIoRead` 是裸 I/O，可在 `_sbrk` 之前使用（读 `psp.ini` 的 `heapsize`）。
- **不要 `sceKernelAllocPartitionMemory(5, ...)`**（连探测都不行）：之后所有 `sceUtility` 对话框会挂在 INIT。volatile 4 MB 只能 `sceKernelVolatileMemTryLock`，睡眠后内容丢失，对话框/睡眠前必须释放。
- 线程创建：用默认属性即可；触碰 VFPU 的线程需要 `PSP_THREAD_ATTR_VFPU`（VN 不需要）。
- 日志/崩溃：只 flush 不 close 的日志在崩溃后是 0 字节；每次提交 `open(append) → write → close`，主循环里缓冲、由后台线程提交；每行带 build 号。
- 退出顺序（固定）：**停音频与媒体 → 释放缓冲/关闭文件 → 打最后一行日志并 close → `sceKernelExitGame`**，每步先写日志（退出后关机 = 顺序错，内核挂起）。

---

## 8. 阶段 5 验收门

- [ ] PPSSPP 冒烟：进标题/序章，0 `load failed`，`oom=0`
- [ ] `psp.ini` 交付默认值正确（`menu=0`、`trace=0`、`prof=0`）
- [ ] 输入（真实 + padfile）、存档（写/读/坏档回滚）、待机恢复在 PPSSPP 通过
- [ ] `readelf` 导入表只含用户库
- [ ] 启动路径全是绝对路径或已 `sceIoChdir`；打开文件数 ≤ 8 且失败有重试
- [ ] 退出顺序正确（停音频 → 关文件 → 日志 close → `sceKernelExitGame`）
- [ ] 真机首次启动成功（用户回传 `diag.err` 有 `[psp] boot` 行）
