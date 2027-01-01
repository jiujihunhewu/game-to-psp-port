# 08 · 加载优化与软件渲染（PSP 性能热点）

---

## 1. 资产管线（离线编译）

### 1.1 产物与工具
| 产物 | 生成 | 说明 |
|---|---|---|
| `script.bin` | `build_script_bin.py`（`verify_script_bin.py` 往返校验） | 类 / 方法 / 字节码 / 字面量 / 字符串池；字段槽号看 `type` 不看数组下标 |
| `glyph_*.bin` + `glyph_index.bin` | `build_glyph_atlas.py` | A8 字形页（KimiKiss：512×512，15×17 格放大到 24×28） |
| `bg/*.jpg`、`graph0/`、`graph2/`、`*_map.bin` | `build_images.py` | bg 预缩 389×272；graph0 小图/UI；graph2 立绘图集 |
| `bgm/*.mp3`、`bgm_map.bin`、`se/*.wav` | `build_audio.py` | `bgm_map` 带 `loop_start_ms/loop_end_ms`；另有 `bgm_loop.bin` 表驱动循环 |
| `voice/*.mp3`、`voice_map.bin`、`env/*.bin` | `build_voice.py` | 口型表按需读 |
| `psp/src/k2charmap.c` | `build_charmap_bin.py` | cp932 → Unicode |
| `manifest.txt` | `check_assets.py [--trace]` | 缺文件/体积/交叉引用 |

### 1.2 图片离线预转（raw RGBA + 12 B 尾标）
- 真机 `probe` 实测：瓶颈是 CPU 解码，不是读盘（bg 389×272 JPG ~145 ms，其中 ~140 ms 解码；graph2 512×512 PNG ~166 ms = 92 ms 解码 + 17 ms 预乘；graph0 小图 ~21 ms/张）。
- 离线 `make_raw.py` 把图解成 RGBA（非 bg 图在这里按 `div255` 预乘并打标），文件布局：
  ```
  offset 0          w*h*4 B RGBA8888（已预乘时 flag 置位）
  offset len-12     "K2BG" u16 w u16 h u32 flags   (flags bit0 = 已预乘)
  ```
- loader `tex_raw_load()` 先查 raw，缺文件/尾标坏回退原 jpg/png。
- 效果：bg 145→56 ms、graph2 150–190→93 ms、graph0 21→7 ms。

### 1.3 `tex.pack` + `tex.idx`（K2P2）
- `make_raw.py --pack` 把三类 raw 拼成单个 `tex.pack`（KimiKiss：2138 entries / 1.227 GB）。
- `tex.idx` = `"K2P2"` + u32 count + count × 20 B `(u32 kind, u32 id, u32 off, u32 size, u32 run)`，按 `(kind,id)` 排序。
- `run` = 该 blob 到所在突发 run 末尾的字节数（非 graph0 = size）。
- **突发重排 `burst_order()`**：扫真机日志 `texload k= id= … t=`，按 tick 间隔 ≤15 ms 分突发，把同突发首次出现的 graph0 id 相邻放置（KimiKiss：66 run / 218 id；典型 25 张 654 KB、20 张 819 KB、21 张 526 KB 各落一个 run）。
- loader：`tex_pack_init()` 读 `tex.idx`（magic 不对/缺失 → 回退逐文件 raw）；`tex_pack_find()` 二分；blob ≤1 MB 走读前瞻窗口，>1 MB（512×512 图集）走 `rawio pack` 直接 `lseek+read` 进池；无索引回退 `rawio file`。

### 1.4 读前瞻窗口
- 1 MB 池内缓冲（`K2_WIN_BYTES`）；`pool_alloc` 失败逐级降 512/256/128 KB（`K2_WIN_MIN`）。
- 命中：`pool_alloc+memcpy`（`rawio win … hit=1`）；未命中：`lseek(poff)` 一次读 `max(psz, run)`（上限 `g_wcap` 与文件剩余），填满后命中（`hit=0 fill=… fill_us=… copy=…`）。
- 日志：`[render] rawio win k= id= size= hit= fill= fill_us= copy=`。

### 1.5 真机 I/O 模型（做加载优化前先记住这些数）
| 项 | 真机 |
|---|---|
| stdio 默认 1 KB 缓冲读 1 MB | 819 ms（1.22 MB/s） |
| `setvbuf 64 KB` 读 1 MB | 100–125 ms（~10 MB/s） |
| 裸 `open/lseek/read`（64 KB 块） | 70–77 ms（~14 MB/s） |
| `open`（空文件） | 2.4 ms；单次 open 5–22 ms；`lseek`/`close` 0.6 ms |
| `read` 固定开销 | ~6 ms + 字节/10 MB/s（423 KB ≈ 50–60 ms） |
| `memcpy` 1 MB | 88 MB/s（PPSSPP 267 MB/s） |
| 单 fd `seek+read` 1 MB | 74 ms ≈ 逐文件读（打包收益来自少 open + 少 read 固定开销） |

### 1.5b 另一组 PSP-3000 / 3008 实测（psp-developer / PSPBench）与规则

> 与上表量级一致（open 15–22 ms、顺序读 ~14–16 MiB/s），结论按区间用，不按单点。

| 项 | 实测（PSP-3000 / 3008 @333，ARK 固件） |
|---|---|
| `sceIoOpen`（命中/未命中/`sceIoGetstat`/`fopen`） | 15–18 ms/次；`fopen` 只比 `sceIoOpen` 多 0.07–0.09 ms；空目录层级每多一层 +0.5–1.6 ms；`sceIoOpenAsync` 0.12 ms 返回但不会更早完成 |
| 顺序读（64–256 KB/次，64 字节对齐缓冲） | 16.2 MiB/s（333）；64 KB 已到 96% 平台；每次请求固定 +0.15–0.18 ms；缓冲地址奇数对齐会慢 6× |
| 随机小读 | 1–4 KB：1.5–2.6 ms；16 KB：2.8–3.7 ms（seek 主导）；`sceIoLseek` 本身 ~6 µs |
| 写入 | 13 MiB/s（256 KB–1 MB 块）；约每写 20 MB 会有一次 0.3 s 停顿 → 攒在 RAM、少写、别在测量/流式读时写 |
| 打开文件上限 | 已有日志/stdio 时再开约 9 个就到 `0x80020320`（`MFILE`）；`fopen` 变成 `errno 0`；PPSSPP 给 60 个 |
| 异步读 | `sceIoReadAsync` 只有把优先级提到高于计算线程（`sceIoChangeAsyncPriority(fd, 0x10)`）才会真正重叠（默认 0% 重叠，提到 0x10 后 ~104%） |
| stdio 大缓冲 + `fseek` | 256 KB `setvbuf` 后随机 `fread` 4 KB 比直接 `sceIoRead` 慢 6.8–8.9×；4 KB 或无缓冲与直接读相同 |
| 记忆棒缓存（ARK `mscache`） | 是权衡不是加速：16K 让 512 B–4 KB 小顺序读快 ~2.8×，但每次 open +3 ms、随机读 +69%；32 KB 以上无影响。**不要依赖它** |

**规则**（VN 加载路径照做）：
1. **一个归档一个打开句柄**（`tex.pack` 就是为此），用定位读；绝不“一个功能一个文件”。
2. **同时打开 ≤ 8 个文件**，小的 LRU 表；任何非“不存在”的 open 失败 → 关掉最久未用句柄重试；日志也走同样的恢复。
3. 读请求 64–256 KB、目标缓冲 64 字节对齐；小 blob 按加载顺序聚簇（突发重排）。
4. 报「每次请求多少 ms」而不是只报 MB/s；随机 blob 用 `sceIoLseek + sceIoRead`（绕过 stdio 缓冲），不要大 `setvbuf` 后到处 `fseek`。
5. 写入缓冲在 RAM；日志/存档 `open(append)→write→close`（FAT 在 close 记大小）。
6. 读卡放独立线程（优先级略高于主线程）或 `sceIoReadAsync` + 提高 async 优先级；主线程不等 I/O。

### 1.6 加载优化顺序（KimiKiss 实际走的四步）
1. `setvbuf(f, NULL, _IOFBF, 65536)`（1.2 → 10 MB/s）。
2. 裸 I/O：`open → lseek END → pool_alloc → 分块 read → close`。
3. raw 预转（§1.2）。
4. `tex.pack` + 突发重排 + 读前瞻窗口（§1.3/1.4）；`tex_budget_us` 每帧解码预算 20 ms → 250 ms（否则一次突发被拆成多帧“一张一张加载”）。
5. `prof=1` 自身开销：stderr 用 16 KB `_IOFBF` 缓冲，每 3 s diag 块后 `fflush`，退出 `fflush`（无缓冲每行 10–18 ms）。

---

## 2. 软件渲染器

### 2.1 输出布局
- 480×272 软件 framebuffer；源 640×448 等比缩放 `s=272/448`，有效区 389×272 居中（`xoff=46`），左右黑边；不做 16:9 重排。
- present 前 `sceKernelDcacheWritebackRange`；无 GE 路径（`sceGu|sceGe|sceDmac` 出现 0 次）。

### 2.2 混合与采样（必须遵守）
- **统一预乘 alpha 存储**：framebuffer、离屏缓存、`tex_sample` 输出都是预乘值；`pm_over_opaque` / `pm_over_any` 整数 source-over。
- 双线性：8 位权重和 = 256 的整数加权；`div255` 精确（`(x + 1 + (x>>8)) >> 8`，x≤65534 精确）。
- **按预乘 alpha 过滤**：透明 texel 是 `(0,0,0,0)`，直通 alpha 插值会把 0 混进边缘 → 黑硬边（眉毛/睫毛黑条）。
- **源矩形钳制**：逐 quad 缩放时双线性采样钳在 `[u0, u0+uw-1] × [v0, v0+vh-1]`（texel 中心），不能混入 atlas 邻块；覆盖范围用目标矩形完整绘制，**不能**按源范围裁剪丢像素（相邻 quad 同时丢同一列/行 → 露底成缝）。
- 半透明 quad 相邻边：只有 `opaque && alpha>=0.9995` 才 floor/ceil 取覆盖；其余 `floor(x+0.5)` 四舍五入且至少 1 px（否则共享边界双重混合亮线）。
- 纹理类型：graph0/graph2 贴图加载时预乘（`premul=1`）；BG 与全不透明贴图 straight/opaque（`premul=0`）。**新贴图类型/采样路径必须二选一处理 `premul`，不得再乘一次 alpha。**

### 2.3 缓存
| 缓存 | 内容 | 要点 |
|---|---|---|
| 纹理缓存 | 32 槽 / 8 MB 预算（自适应） | 淘汰跳过本帧在用（`last_frame == frame_no`）；预算淘汰同理 |
| `RectCache` | 缩放精灵缓存，96 槽 / 3 MB | 键含 `tkind/tid`；构建前 `memset`；只淘汰本帧未用 |
| `ParsonCache` | 立绘整帧合成结果，4 槽 | 平移无关（key 去 `bx/by`，命中按整数偏移 blit）；与裁剪位冲突时必须重建；失败不缓存 |
| `bg` 层 | 3 槽 | 背景层缓存 |
| `bgx` / `bgfull` | 背景中间层 / 整屏层 | 整屏层做行移位 + 重算新增行（`|dk|≤16`），偏移 ≤0.5 px 属正常 |
| 帧保护 | `*_last == frame_no` | 任何会被 `tex_get` 重入路径用到的缓冲都要加 |

### 2.4 定点仿射旋转（PSP 无 FPU 的典型修法）
旧实现：任意角 `draw_bg` / `draw_rect` 兜底循环逐像素浮点旋转 + 浮点 `tex_sample` → 真机 ~285–290 ms/帧（3–8 fps，`render_max_us=541739`）。
修法：一次浮点初始化 + 16.16 定点 DDA + 整数双线性行内核：
- 系数（`u(x,y)=A*x+B*y+C`，`v=Ap*x+Bp*y+Cp`）：
  ```
  fx=(flipx?-1:1)/dw, fy=(flipy?-1:1)/dh
  kx=invs*(0.5-xoff)-cx, ky=invs*0.5-cy
  A = uw*fx*cs*invs;  B = -uw*fx*sn*invs
  C = u0-0.5 + uw*(0.5 + fx*(cs*kx - sn*ky))
  Ap= vh*fy*sn*invs;  Bp= vh*fy*cs*invs
  Cp= v0-0.5 + vh*(0.5 + fy*(sn*kx + cs*ky))
  ```
- 有效域 `u∈[u0-0.5, u0+uw-0.5)`、`v∈[v0-0.5, v0+vh-0.5)`；采样夹紧 `[u0, u0+uw-1]` 再夹 `[0, tw-1]`。
- 行内核 `rot_row_opaque / rot_row_pm / rot_row_opaque_tint / rot_row_pm_tint`（8 位权重和=256、预乘、R/B 16-bit lane 打包乘法）；`span_clip()` 按行裁出 `lo ≤ s+d*i < hi`；`rot_blit()` 逐行 `u_row += duy`。
- 背景（`t->opaque`）：`dw=640*|sx|, dh=448*|sy|, flipx=sx<0, flipy=sy<0`，x 裁到虚拟屏；非不透明 BG 保留旧浮点（直通 alpha）。
- 注意：`rot_row_opaque_tint` 在 `sa<255` 时必须先把 RGB 乘 `sa/255` 再交给 `pm_over_opaque`（否则偏亮 `1/alpha`）。
- 验证：把内核逐行抽出 + 旧浮点循环做参考实现，独立 C 测试对比（6 组变换含负缩放/flip/非 1 光照/alpha 0.55–0.9/源子矩形，半透明与不透明纹理）：mean 0.45–0.76 LSB、max 3、覆盖差 ≤2 px；背景版 mean 0.52–0.69、max 3、覆盖差 ≤1 px。

### 2.5 渲染诊断
- `prof=1` 退出打 `[render-prof] / [render-prof2] / [render-prof3] / [render-prof6]`：
  `bg=… parson=… font=… sprite=… clear=… total=… rows= px=`；
  `gen=…calls/…px bgaxis=… bgfloat=… texloads=…/…us evicts=… texpeak=… pcbuild=… pchit=… rcbuild=… rchit=… bgxfbuild=… bgxfblit=…`；
  `rect=… gen=… bgaxis=…(build/blit) bgfloat=…/…`。
- 改渲染后：先跑 PC 四流回归（轨迹不受渲染影响），再跑独立像素对比测试，最后 PPSSPP 截图与 PC 帧对比（`compare_frames.py`）。
- 注意 `K2_DEBUG_*` 在 PSP 上不可用（`getenv` 恒 NULL）；热路径不要反复 `getenv`，用一次性缓存。
