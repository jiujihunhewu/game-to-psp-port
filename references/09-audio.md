# 09 · 音频后端（电流声 / 语音截断 / BGM 循环）

> KimiKiss 的音频 bug 占真机反馈一半以上。核心原因几乎都是：**混音/输出线程被 I/O 或解码阻塞，导致硬件欠载**；PSP 的 `sceAudioOutputBlocking` 只保存指针，内核每 64 样本 DMA 直接读游戏内存，单缓冲槽，返回后 **~1.5–3 ms** 内必须交下一块（1024 帧块 = 23.22 ms 预算）。

---

## 1. 正确结构（最终版）

线程与优先级（数值越小越高）：

| 线程 | 优先级 | 职责 |
|---|---|---|
| 输出 `k2audio` | 0x18 | 只做 RAM 拷贝 + 限幅 + `sceAudioOutputBlocking`；**绝不做 I/O、解码、malloc** |
| 解码 `k2adec` | 0x1C | `sceMp3Decode` + 命令处理 + `bgm_try_open` |
| 读盘 `k2bgmio` | 0x1C | 只读 memstick 进 64–128 KB ring（`s_bio`） |
| 主线程 | 0x20 | VM、输入、渲染 |

要点：
- BGM 用**预取线程 + ring**（KimiKiss 128 KB ≈ 8 s；64 KB 也跑过，128 KB 更抗抖动），音频/解码线程只 `memcpy`。
- `bgm_start` 只登记 pending，由解码线程 `mix_chunk` 的 `bgm_try_open` 延后打开。
- 语音由主线程 `voice_preload` 整份读进内存（≤90 KB/条）经 `s_vq[8]` 队列交给解码线程（内存模式）；取不到才回退文件 I/O。缓冲释放经 `s_vtrash[8]` 交主线程 free。
- 流之间用 SPSC 无锁环 + 流代际 `gen/gen_mark`；**音频线程里不能用 newlib stdio/malloc/free**（多线程共用 reent）。
- 读线程优先级阶梯：`混音 0x18 > 解码/读盘 0x1C > 主线程 0x20`。读线程高于混音会抢占混音；等于主线程会被主线程 PNG 解码长跑饿死（实测单次 `sceIoRead` 3.0 s，ring 抽干，混音死等 0.9–2.5 s）。
- 空 ring 时 `mp3_fill_ring` 返回 -2，本块输出静音（`mp3_pump` 立刻 break），**绝不 `sceKernelDelayThread` 死等**；循环重启遇空顺延。

---

## 2. 格式与解码细节

- 输出：44.1 kHz 立体声，1024 帧/块（`sceAudio`）。
- BGM / 语音：`sceMp3`（AVCODEC + MP3 模块）；SE：22.05 kHz 单声道 WAV 预加载 PCM，线性插值到 44.1 kHz 混音。
- BGM 循环点：`bgm_map.bin` 的 `loop_start_ms/loop_end_ms` → `scan_mp3` 顺序 8 KB 块读扫帧得字节区间（**不要逐 4 字节 lseek+read**，几十万次系统调用会卡死音频线程）。
- **EOF 判据**：打开时 `count_mp3_samples()` 数总采样，解码累计 `dec_samples >= total_samples` 即 EOF。PPSSPP 文件尾会返回零填充缓冲（4608 B）而非 0；真机 EOF 返回 `0x80671401/0x80671402`；`ret>9216` 也按结束处理。`ret<=0` 只作兜底。
- **单声道 MP3**：PPSSPP 解成 4608 B 立体声、真机 2304 B；`if (ret > 2304) pcm_ch = 2;`（`pcm_ch` 与 `sceMp3GetMp3ChannelNum` 分开）。
- **循环回卷预卷**：CBR 128k 的 loop 起始帧 `main_data_begin` 常非 0（最多 511 B，回退 1–2 帧），直接截断重开会缺 bit reservoir → 第一帧噪声。做法：`scan_mp3` 输出 `pre_byte/pre_frames`（3 帧）；`mp3_open_ex` 用 `count_from=loop_s` 只数 loop 区段采样、`skip_frames=pref` 丢预热帧；**预卷帧 mdb 中和**按“流相对偏移 + 逐次填充”做（真机 `towrite` 很小 0x1A40→0xD20…、`srcpos` 是绝对文件偏移），每次填充检查 `pre_off[k]` 是否落在 `[rel, rel+n)`。
- `mp3_pump` 的 `retries` 成功解码后必须清零（否则累计 8 次瞬时错误后语音被标 eof 截断）。
- `mp3_restart_loop` 失败是暂态：连续 `loop_fail>=8` 才 eof；循环轨 eof 后 `bgm_start` 重播兜底最多 3 次；`ret>9216` 记 `0x14200000` + `decerr` 后落回循环处理。
- 限幅器：瞬时压低、斜坡恢复；不能从旧增益向低处斜坡（块首硬削波）。
- `sceMp3GetInfoToAddStreamData` 的 `towrite<=0` 是解码器双半区缓冲满，不是 EOF，别置 `fill_eof`。
- SE 混音相位：`long long pos`（64 位 16.16）+ `step = (rate<<16)/SR`。**32 位会溢出**：>1.486 s 的 SE `pos` 过 2^31 变负 → `idx` 负 → 越界读堆内存 → 刺耳噪声。40 个 SE 中 30/31/32/47/48/51.wav（1.49–2.86 s）会触发。

---

## 3. 症状 → 根因（KimiKiss 真机踩坑表）

| 症状 | 根因 | 修法 |
|---|---|---|
| 所有声音都有电流声/嗡嗡声 | 混音/输出线程内做 `sceMp3Decode`（4 帧 ~5–6 ms/块 > 1.5–3 ms 预算）→ 几乎每块欠载 | 拆输出(0x18)/解码(0x1C)/读盘(0x1C) 三线程，输出只拷贝+限幅 |
| 偶发电流声 | 音频线程做 memstick I/O 阻塞（open/read 几十 ms） | 读盘独立线程 + ring；语音主线程预载 |
| 长 SE 噪声 | SE 32 位定点相位溢出越界读 | 64 位 `pos` + 按采样率 `step` |
| 语音只播 1 s / 截断 | `retries` 不复位；BGM 循环重启瞬时错误累计 | 成功清零；暂态重试；`loop_fail>=8` 才 eof |
| 语音播 40 帧就停（PPSSPP） | 早期误判为句柄覆盖；实际是 retries + 瞬时错误 | 同上；PPSSPP 1.15.3 句柄取最小空闲，可同时测 |
| BGM 循环处第一帧噪点/爆音 | loop 帧 `main_data_begin` 回卷缺 reservoir | 预卷 3 帧 + `skip_frames` + 逐次填充 mdb 中和 |
| 循环 BGM 只播一遍 | 真机 libmp3 EOF 码 `0x80671401/02` 未识别；`ret>9216` 立即 eof；`restarts>3` 即 eof | 识别 EOF 码、`ret>9216` 落回循环、`loop_fail>=8`、eof 后重播兜底 3 次 |
| 序章→睡醒黑屏 C1-2858-3 | `r_trim_caches` 释放了正在重建的 `ParsonCache` 缓冲 | `pc->buf != r->fb` + 提前写 `last_frame`（见 `07-memory.md`） |
| 启动瞬间 0–1 次 `bio_wait` | 正常（首个 ring 填充） | — |

---

## 4. 诊断

`psp.ini`：`diag=1`（`[audio] t`/`[audio] stats` 写 `diag.err`）、`pcmdump=N`（抓最近 N 块 PCM 到 `k2pcm.bin` 离线看波形）、`audiodump`、`bgmtest=N`（强制循环曲目）、`iofail=N`（前 N 次音频 open 失败）、`voicetest=N`（循环开关语音）、`resume_at=MS`（待机恢复路径）。

`[audio] stats` 关键字段：
`chunks bgm_frames loops restarts decerr storm shift1 shift2 voice_frames se dbgn vstarts vcloses vempty pump_max_us fill_max_us v1a v1eof v1t v1d v1sk bio_reads bio_read_max_us bio_waits bio_wait_max_us bio_eof ...`（末尾还有 `des…` / `loop_fail` / `replay` 等，视版本）。
`[audio] t` 关键字段：`mix_max_us / late / wake_max_us / vpre_fail / fill_max_us / decerr / shift1 / work_avg / wgt1 / wgt2 / outerr`。

判据（KimiKiss 真机健康值）：`mix_max_us` < ~1.5–3 ms 量级（旧版 5–6 ms 必欠载）、`late=0`、`outerr=0`、`wake_max_us` 小、`bio_waits` 仅启动 0–1 次、`bio_wait_us=0`、`fill_max_us=0`、`decerr=0`、`shift1=0`、`vpre_fail=0`。

真机 PCM 离线分析口径（`k2pcm.bin`）：先查削波 / 静音间隙 / 重复块（欠载特征）/ 噪声底（>8 kHz）；再把残差与参考解码对齐（残差若 L/R 高相关且集中在语音带 = 叠加语音，不是噪声）。**PPSSPP 解码快，复现不出真机欠载——“PPSSPP 音频正常”不能作为真机判据。**
