# 07 · 内存与连续池（PSP 最容易翻车的地方）

> 来源：KimiKissPSP `总结文档_2026-12-31.md` §2（真机 PSV Adrenaline 实测，两份 diag：68 s / 110 s）。
> 所有数字是 KimiKiss 的量级参考，新工程按自己的资产/缓存重算，但**机制照搬**。

---

## 1. 真机内存地图（PSV Adrenaline，用户分区 ≈ 50.5 MB）

```
用户分区 ≈ 50.5 MB
├─ 堆外保留 5.46 MB（线程栈 ~84 KB、sceMp3 句柄、loader/libc）
└─ newlib 堆 45 MB（_sbrk 自适应；mallinfo.arena 峰值 40.47 MB，稳态 39.10 MB）
   ├─ 渲染池 20 MB（k2_pool_init：渲染器创建时、任何缓存/纹理之前一次性切出连续块）
   │  ├─ 纹理缓存 tex      预算 8 MB   实测 7.46–7.95 MB（30–90 张）
   │  ├─ RectCache rc      预算 3 MB   实测 1.23–3.00 MB（96 槽）
   │  ├─ ParsonCache pc    4 槽        实测 1.99 MB
   │  ├─ bg 缓存 bg        3 槽        实测 1.49 MB
   │  ├─ bgx 背景中间层    实测 0.40–0.58 MB
   │  ├─ bgf 全屏层        实测 0.50 MB
   │  ├─ fb 帧缓冲 480×272 实测 0.50 MB
   │  ├─ 读前瞻窗口        ≤ 1.00 MB（失败逐级 512/256/128 KB）
   │  └─ stb 解码临时缓冲  （PNG 解码 idata/expanded/out，同一池）
   └─ newlib 小对象 ~19 MB：VM 堆 5.26 MB（55k 对象、39–42 线程、~80–130 gfx 记录）、
      资产表/脚本、音频缓冲、IO 缓冲等
```

启动阶段 `[psp] mem … arena= used=`（KimiKiss）：boot 3 KB → assets 8.46 MB → vminit 15.39 MB → renderer 35.94 MB → 稳态 39.10 MB（68 s）/ 40.47 MB（110 s）。

---

## 2. 自适应堆 `_sbrk`

- 不要写死 40 MB：真机分区 50.5 MB 时 11 MB 闲置在堆外，堆内峰值 39.7 MB 顶满就“爆”。
- `want = floor((sceKernelTotalFreeMemSize() − 5 MB) / 1 MB)`，**上限 46 MB**，失败回退旧表 `40/32/28/24/20`。
- 堆外 reserve 约 5.5 MB（线程栈 + sceMp3 + loader/libc），别留太小。
- `heapsize=<MB>`（`psp.ini`）调试键优先；**必须在 newlib stdio 之前用裸 `sceIoOpen/sceIoRead` 读**（`_sbrk` 早于 `parse_ini()`，newlib 的 `fopen` 自己会 malloc）。
- 诊断：`[psp] boot … free= heap_kb=`。

---

## 3. 连续池 `k2_pool_*`（解决碎片的核心）

**为什么需要**：newlib 堆被 5 万小对象切成碎片，`avail` 还有 9–15 MB 时最大连续块已 <1 MB，而 stb 解 512×512 PNG 要同时持有 3 个 ~1 MB 缓冲 → `load failed (out of memory)` ×12、`oom=159`。**扩容堆解决不了碎片**。

设计：
- 渲染器创建时一次性从堆切出连续块：PSP `want = clamp(avail − 6 MB, 12 MB, 20 MB)`（向下取整 MB，失败 −2 MB 重试到 12 MB）；PC 固定 20 MB（`K2_POOL_MB=4..64` 可模拟小池）。
- 块头 **16 B**：`K2PBlk{ uint32_t size, prev, free, pad; }` —— 用 `uint32_t` 而非 `size_t`/`int`（64 位下会变 24 B 导致块间错位）。
- 地址有序空闲链表，首次适配 + 分裂 + 前后物理块合并；未初始化时回退 malloc/free。
- 所有 ≥64 KB 的大缓冲都走池：`STBI_MALLOC/REALLOC/FREE`、纹理 rgba、RectCache、ParsonCache、bg/bgx/bgf/fb、读前瞻窗口。
- 日志：`[render] pool total=… used=0 free=… maxfree=…`。

---

## 4. 预算、判据与回收

| 机制 | 规则 | 实测 |
|---|---|---|
| 纹理预算 `tex_budget` | `clamp(pool_total − 9 MB, 4 MB, 8 MB)`（20 MB 池 → 8 MB；留 9 MB 给 parson/bg/rect + 解码临时）；PC 固定 8 MB；`K2_TEX_BUDGET` / `texbudget` 可覆盖 | 8,388,608 B，峰值 99.9% 用满 |
| 加载判据 `need_pool` | `need0*2 + fsz*2 + 256 KB`（输出 + stb 两份临时 + 余量）；`pool_free < need_pool` → 先 `r_trim_caches`，再按 LRU 淘汰本帧未用纹理 | — |
| `pool_room_ok(total, big1, big2)` | `pool_free ≥ total` 且（最大块 ≥ big1 且次大块 ≥ big2，或单块 ≥ big1+big2+64） | 只判 `pool_free` 或只判 `max_free` 都会误判 |
| 解码失败判据 | 只有 `pool_room_ok` 仍成立时才是真坏图（负缓存 300 帧）；否则淘汰/清缓存/短重试（失败负缓存 4 帧，终败 8 帧） | 旧代码失败连淘汰 9 张 → `oom=159` 抖动 |
| RectCache | 96 槽 / 3 MB；只淘汰本帧未用条目（`last_frame != frame_no`，**不是 `tick`**） | 别把 3 MB 降到 1.5 MB（9-slice 退回 direct） |
| 读前瞻窗口 | 1 MB 池内缓冲（`K2_WIN_BYTES`），失败逐级 512/256/128 KB | 突发时 `pool free` 临时降 ~1 MB |
| 低内存检查（每 16 帧） | `avail < 3 MB` 或 `pool_free < 3.5 MB` → `r_trim_caches` 补到 4/3.5 MB；`avail < 1.5 MB` → 紧急 `k2_gc` | 真机 trims=0 gcs=0（从未触发） |
| trim 顺序 | `bgfull → bgxf → rc → pc → bg_cache` | — |
| 帧保护 | trim 不能释放“本帧持有指针”的缓冲：`ParsonCache` 用 `pc->buf != r->fb`；`bgfull/bgxf` 用 `*_last == frame_no`；`tex_get` 用 `RTex.last_frame == frame_no` | 漏一个就 UAF / 真机 C1-2858-3 |
| 线程回收 | `maybe_prune` 阈值 48 / `2w+16`；**`error != 0` 的 DONE 线程也要释放** | 否则异常线程的栈/对象图永久钉死 |
| GC 统计 | `heap_bytes` 必须含 payload（字符串 2×len、数组/对象 8×len）；阈值 `live + 1.25 MB` | 旧 `live` 只算对象头 → 阈值虚高 |
| 缓存条目数 | 纹理 32 槽 / 8 MB（下限 3 MB）；`k2_psp_heap_avail()` 每帧调用不便宜，只在每 16 帧和真正加载/淘汰时查 | 每帧调多 ~0.8 ms/帧 |

**不要回退的配置**：固定 40 MB 堆、8 MB 池预留（导致池只剩 15 MB 抖动）、用 `sceKernelTotalFreeMemSize()` 估算纹理预算、把解码失败当 OOM 连坐淘汰、每帧重试失败纹理。

---

## 5. 日志字段速查（`diag=1`）

`[psp] mem t=… arena= used= free= avail= minavail= trims= gcs= objs= threads= gfx= vmheap= tex=used/budget(n) rc= pc= bg= bgx= bgf= fb= texloads= evicts= oom= pool=used/total(free=,max=)`

| 字段 | 含义 |
|---|---|
| `arena / used / free` | newlib `mallinfo`：sbrk 区 / 已分配 / 空闲总和 |
| `avail / minavail` | `k2_psp_heap_avail()` = sbrk 未用尾部 + `fordblks`；`minavail` 是历史最低（OOM 风险看它） |
| `trims / gcs` | 低内存 `r_trim_caches` 次数 / 紧急 `k2_gc` 次数 |
| `objs / threads / gfx` | VM 对象数 / 线程数 / 当前帧 gfx 记录数 |
| `vmheap` | VM 堆字节数（场景切换会涨落，不是单调泄漏） |
| `tex=used/budget(n)` | 纹理缓存占用 / 预算 / 张数 |
| `rc / pc / bg / bgx / bgf / fb` | 各缓存与帧缓冲占用 |
| `texloads / evicts` | 累计加载 / 淘汰（evicts 接近 texloads = 抖动） |
| `oom` | 池空间不足导致失败累计（正常恒 0） |
| `pool=used/total(free=,max=)` | 池已用/总量、空闲总量、**最大连续空闲块**（`max < need_pool` 即使 free 够也会失败） |

其他行：`[psp] boot … free= heap_kb=`、`[render] pool total=…`、`[render] init free= avail= tex_budget= pool=`、`[render-prof6] mem tex= rc= pc= bg= fb=`、`[render] load failed (pool|decode: …)`、`[render] trim|emergency gc`。

---

## 6. 余量评估与压测

- KimiKiss 稳态：`avail` 6.04 MB（68 s）/ 5.78 MB（110 s），历史最低 4.80 MB；池 free 4.16–5.75 MB、最大连续块 1.10–3.63 MB；`oom=0 / trims=0 / gcs=0 / 0 load failed`。
- 最坏单次需求 ~3 MB（512×512 RGBA 1 MB + stb 临时 ~2 MB）。
- PC 模拟小内存：`K2_POOL_MB=12/15` 跑 60 s 回归或长跑；`K2_MEMLOG=1 K2_GCLOG=1`；`K2_TEX_BUDGET=`；`K2_DEC_BUDGET_US=`。
- 真机排查顺序：`[psp] boot free/heap_kb` → `[render] pool total` → `[psp] mem` 末行 `minavail/trims/gcs/oom/pool(free,max)` → `load failed` / `trim` / `emergency gc`。
