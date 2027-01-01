# 11 · 阶段 8b：真机排错（diag 循环与症状表）

> 真机数据只来自用户回传的 `diag.err`。PPSSPP 正常 ≠ 真机正常。
> 每轮固定：备份 → 改 → PC 编译 → PSP 编译 → 四流回归 MATCH → PPSSPP 冒烟 → 同步 memstick → 拷设备 → 请用户复测并回传 `diag.err` → `diag_report.py` 汇总 → 定位 → 交接文档记 `### 6.N`。

---

## 1. 诊断循环（逐步）

1. 备份旧 EBOOT 到 `build/backup/YYYYMMDD_HHMM/`。
2. 拷新 `EBOOT.PBP`（assets 有变才拷 assets）到设备 `F:/pspemu/PSP/GAME/<Game>/`；`psp.ini` 复测期用 `render=1 sync=1 menu=0 trace=0 prof=1 load=0 diag=1`。
3. 请用户复测并回传 `diag.err`；拉回存 `build/backup/YYYYMMDD_psv/diag_psv_<tag>.err`。
4. 汇总：
   ```bash
   py <skill>/scripts/diag_report.py build/backup/YYYYMMDD_psv/diag_psv_<tag>.err
   py <skill>/scripts/diag_report.py <log> --json          # 机读
   py <skill>/scripts/diag_report.py <log> --top 8         # 慢帧最多列 8 条
   ```
5. 按 §2 顺序定位；改完回第 1 步。
6. 每次修复在 `交接文档.md` 追加 `### 6.N`：根因 / 改动 / 验证（PC 回归 + PPSSPP + 独立测试）/ 交付 md5 / 待复测点。
7. 用户确认后再清理（raw 目录、旧 EBOOT、过期 zip，见 `12-delivery.md`）。

---

## 2. 排查顺序（固定 8 步）

1. `[psp] boot … free= heap_kb=` —— 分区余量 / 堆大小是否符合自适应预期
2. `[render] pool total=…` —— 连续池是否切出（20 MB 量级）
3. `[psp] mem` 末行 —— `minavail / trims / gcs / oom / pool(free,max)`
4. `load failed`、`[render] trim|emergency gc` 行
5. `[psp] perf` —— `render_avg_us / render_max_us / run_avg_us / present_avg_us`
6. `[render-prof*]` —— 分项（`rect gen bgaxis bgfloat texloads evicts pcbuild pchit rcbuild rchit`）
7. `[audio] stats` 与 `[audio] t` —— `mix_max_us late wake_max_us bio_wait_us decerr shift1`
8. `rawio win|pack|file` 与 `texload … us`

优化优先级：先正确性（显示/崩溃/丢图）→ 再内存 → 再音频 → 再渲染热点 → 再加载/旋转。**每一步都用 diag 数字验证，不凭感觉。**

---

## 3. 症状 → 根因速查

| 症状 | 先看 | 根因 / 修法 | 详见 |
|---|---|---|---|
| 启动即 `8002013C` | 导入库集合 | `*ForKernel`/`sceDmac`/`sceNetInet` 混入；`PSP_DISABLE_NEWLIB_SOCKET_SUPPORT()`；`fixup_imports` | `05-build.md` §2 |
| `malloc` 失败 / `arena=0` / `fstat` 返回 `0x8002013A` | 导入表 | 官方 `psp-fixup-imports` 写坏 `.lib.stub` → `NO_FIXUP_IMPORTS=1` + 自写脚本 | `05-build.md` §2.4 |
| 立绘/背景消失、`oom` 增长 | `mem` 行 `oom / pool free / max` | 碎片或判据错（只判 free / 只判 max）；解码失败误当 OOM 连坐淘汰 | `07-memory.md` §3–4 |
| 越玩越卡、`avail` 持续降 | `minavail / trims / gcs / vmheap` | 线程/对象未回收（`error != 0` 的 DONE 线程也要释放）；GC 统计漏 payload | `07-memory.md` §4 |
| 电流声 / 爆音 | `[audio] stats` `late / mix_max_us / bio_wait` | 混音线程做了 I/O 或解码；优先级阶梯错；ring 欠载 | `09-audio.md` §3 |
| 语音截断 / 播一半停 | `v1eof / v1t / retries / desync` | 真机 EOF 码未处理；单声道 `pcm_ch` 判断；`retries` 未复位 | `09-audio.md` §2 |
| BGM 循环有噪点 | `loops / shift1 / shift2 / vpre` | 预卷不足 + `main_data_begin` 未中和 | `09-audio.md` §2 |
| 旋转背景 / CG 卡成幻灯片 | `[render-prof3] bgfloat / bgaxis` | 浮点逐像素 `tex_sample` → 定点 `rot_blit` | `08-render-loading.md` §3 |
| 进地图/按钮卡一下 | `rawio win fill_us / texload` | 逐文件读 + CPU 解码 → raw 预转 + `tex.pack` 突发重排 + 读前瞻窗口 | `08-render-loading.md` §1 |
| 画面错位/黑边不对 | 布局参数 | 有效区/xoff 算错；源矩形未钳制 | `08-render-loading.md` §2 |
| 待机恢复后无声/按键乱 | `resume_at` 日志 | 电源回调未冻结媒体/未重置时间基准/未 resync 音频 | `06-psp-backend.md` §5 |
| 存档损坏/丢档 | 写档路径 | 非原子写；坏主档覆盖好 `.bak` | `04-engine.md` §4 |
| 读档后错位/崩 | selector 表 | 新增 selector 名/字面量；旧存档按序号恢复 | `04-engine.md` §2.1 |

---

## 4. 诊断键（`psp.ini`，交付默认全 0）

`diag=1`、`prof=1`、`trace=1`、`probe=N`（启动只读计时探针：读 1 MiB + 单张 PNG read/dec/premul）、`heapsize=<MB>`（模拟小堆）、`texbudget=`、`max_ms=`、`shots=ms:path.ppm`、`padfile=`、`load=1`、`iofail=N`、`voicetest=N`、`resume_at=MS`、`pcmdump=N`、`bgmtest=N`。
交付版不要留测试注入键。

---

## 5. 日志字段（`diag=1` 会打的行）

- `[psp] boot root=… appdir=… free=5721088 heap_kb=46080`
- `[render] pool total=20971520 used=0 free=20971504 maxfree=20971504`
- `[psp] mem t=… arena= used= free= avail= minavail= trims= gcs= objs= threads= gfx= vmheap= tex=used/budget(n) rc= pc= bg= bgx= bgf= fb= texloads= evicts= oom= pool=used/total(free=,max=)`（字段含义见 `07-memory.md` §5）
- `[psp] perf t=… frames=… render_avg_us= render_max_us= run_avg_us= present_avg_us= iters=`
- `[render-prof3] rect=… gen=… solid=… bgaxis=… bgfloat=… font=… tex=…`
- `[render] rawio win k= id= size= hit= fill= fill_us= copy=`
- `[audio] stats chunks= bgm_frames= loops= restarts= decerr= storm= shift1= shift2= voice_frames= se= … pump_max_us= fill_max_us= … bio_reads= bio_eof= desync= … mix_max_us= late=`
- `[audio] t mix_max_us= late= wake_max_us= … work_avg= outerr=`

---

## 6. 真机环境差异

- 真 PSP：`ms0:/PSP/GAME/<Game>/`，6.60/6.61 + CFW/HEN（未签名 EBOOT）。
- PSV Adrenaline：`ux0:pspemu/PSP/GAME/<Game>/`（PC 上 `F:/pspemu/PSP/GAME/<Game>/`），用户分区 ~50.5 MB。
- PSP-1000（32 MB）未验证前不要声称支持；内存预算按 64 MB 机型设计时要在 README 写明。

---

## 7. 仪器化与 A/B（psp-developer 的测量纪律）

1. **模拟器只回答 yes/no，真机给数字**：PPSSPP 能验证「能不能启动/渲染/出现这行日志」；毫秒、MB、次数只在设备上测。某特性在 PPSSPP 记录数百次激活、真机每次运行都是 0——这就是为什么不能拿模拟器数字做交付结论。
2. **先建仪器再修**：每个失败方式要有不同的状态码/日志字段（「读到 0」在 0 也可能表示「代码没跑」时不算测量）。修之前故意破坏被测对象，确认仪表会变红。
3. **日志本身要算成本**：`fflush/fprintf/sceIoWrite` 别进每帧路径（曾有引擎 340 s 运行中日志占 42 s，单次写 1.58 s）；主循环缓冲、后台线程提交、重复行限流；只对启动/里程碑/崩溃/退出立即写。
4. **日志可追溯**：每个 build 新 build 号（XMB 标题、日志头、屏幕都显示）；日志头写 build/机型/固件/时钟；每次运行写序号 + 时间 + 电量；归档文件名带 build 号；分析脚本只按 `key=value` 解析，不按行位置。
5. **A/B 要在同一次运行里交错**：control / control-again 或交错变体 + 置信区间；故障率 10–30% 时每组 1–3 次运行区分不了任何东西。
6. **修复记录格式**：`交接文档.md` 的 `### 6.N` 写「根因 / 改动 / 验证（PC 回归 + PPSSPP + 独立测试）/ 交付 md5 / 待复测点」。

---

## 8. 真机复测请求模板（发给用户的编号清单）

```text
build=<NNNN>，EBOOT md5=<...>，拷到 F:/pspemu/PSP/GAME/<Game>/EBOOT.PBP（psp.ini 已附：prof=1 diag=1）
1. 启动游戏，进标题画面（约 5 s）。
2. 新游戏 → 推进到第一段对话/第一张背景切换（约 30 s）。
3. 打开存档菜单存一次，退回标题，再读档（约 10 s）。
4. 不要动记忆棒里的其它文件夹；不要中途拔卡。
5. 退出游戏后，把 diag.err 发回（路径：F:/pspemu/PSP/GAME/<Game>/diag.err）。
6. 肉眼标准：标题不黑屏、背景/立绘正常显示、有 BGM、无电流声、存档读档后回到同一画面。
```

- 一次只让用户改一个变量（一个 EBOOT 或一组 assets），否则 diag 无法归因。
- 收到 `diag.err` 后：`diag_report.py` 汇总 → 按 §2 顺序定位 → 记 `### 6.N`。
