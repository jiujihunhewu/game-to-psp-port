# 10 · 验证与回归（四流 / 帧对比 / 独立内核 / PPSSPP 冒烟）

---

## 1. PC 四流回归（每次改共用代码必跑）

```bash
# 60 s 路线（pyref ~300 s + C ~16 s）
py tools/psp/route_check.py --name t60 --skip-auto
# 期望结尾：gfx 531/531  talk 13/13  text 15/15  audio 276/276  RESULT: MATCH
```

- 回归前**删 `build/saves`**（空卡 `status=6` 才与黄金一致；有存档会走 memcard 有数据分支，uid/时序偏移 → 大量 DIFF 属正常）。
- 路线重放要**串行**（共用 `build/saves`）。
- 直接跑 C 版（调试用）：
  ```bash
  ./build/k2test.exe build/psp_assets 60000 --pad-file=build/pad60_c.txt \
    --trace-gfx --trace-audio --trace-talk --trace-text > build/tmp/r60.out 2> build/tmp/r60.err
  py build/cmp_trace.py build/golden/rc60.out build/tmp/r60.out
  ```
- 流对比规则（`compare_trace.py`）：
  - gfx：stdout `[t] Class.idx ...`，去掉 ` @ ` 之后调用栈、忽略 `ParsonPicture uid=`、数字统一 3 位小数；
  - talk：`[t] talk uid=.. cnum=.. mouth=..`；
  - text：`[t] <dialogue>`（C 需 `--trace-text`）；
  - audio：stderr `[t] audio <event> ..`（跳过 C 的 `[dbg]` 行）。
- `route_check.py` 步骤（产物在 `build/routes/<name>/`）：`auto`（`pc/play.py` 自动机，`K2_DEBUG_UI=1`）→ `pads`（`pad_py.txt` / `pad_c.txt`）→ `pyref`（`K2_OPEN_LOOP=1`）→ `c`（`k2test`）→ `cmp`（`compare.txt`）。`--skip-auto` 复用 `auto.log`；`--skip-ref` 复用 `py.log/py.err`。
- 注意：`auto.log` 是自动机实时按键日志，导出的 pad 回放可能走不同分支（不是回放可达性证据）；`apply_pad` 同一毫秒可多次调用，pad 必须带 `seq`。

---

## 2. 帧对比与独立内核测试

- `compare_frames.py`：`build/frames/py_<T>.png` vs `c_<T>.ppm` → 每帧 MAE + 左右蒙太奇。KimiKiss 基线 5 个时间点 MAE 0.00–7.20（差异集中在字体栅格与缩放重采样）。
- 帧对比要固定输入：用无 padfile 的 `--shot=8000..40000` 重生成对比；混用 padfile 会进不同场景产生假差异。
- 改渲染内核时做**独立像素对比**：把内核函数 + 旧浮点参考循环抽到一个独立 `.c` 文件（`rottest_t.c` / `bgtest.c` 模式），6 组变换（含负缩放、flip、非 1 光照、alpha、源子矩形），分别用半透明/不透明纹理跑，统计共有像素 mean / max / 覆盖差。验收：mean < 1 LSB、max ≤ 3、覆盖差 ≤ 2 px。
- `k2axis.S` 与 C 版必须 bit-exact（舍入常量、饱和、直存分支一致）；改一个必须改另一个，并跑 PC 帧对比 + PPSSPP 实跑。

---

## 3. PPSSPP 冒烟

```bash
bash build/tmp/pprun2.sh 35 psp/EBOOT.PBP render=1 sync=1 menu=0 trace=0 prof=1 load=0 diag=1
```
`pprun2.sh` 做的事：拷 `EBOOT.PBP` 到 PPSSPP 游戏目录 → 删旧 `trace.*/diag.err/k2boot.txt` → 写 `psp.ini` → `timeout <s> ./PPSSPPWindows64.exe --graphics=software memstick/PSP/GAME/<Game>/EBOOT.PBP` → tail 日志。

检查：
- `diag.err` 末行 `[psp] perf` 的 `render_avg_us / render_max_us`；
- `grep -c "rawio file"` / `grep -c "load failed"` 应为 0；`oom=0`；
- `[render] pool total=…` 已切出；`[audio] stats` 合理；
- 游戏目录 `assets` 用 NTFS Junction 指向 `build/psp_assets`（不要整目录复制，半拷贝会黑屏）；部署用 `deploy_ppsspp.py`。
- 注意：PPSSPP `render=1 load=1` 可能停在 `[audio] init ok`（KimiKiss 已知，非引擎问题；`render=0 load=1` 正常）——做读档验证前先确认。
- PPSSPP 游戏目录：`E:/模拟器/PPSSPP/ppsspp 1.15.3/memstick/PSP/GAME/KimiKiss/`；其 `assets` 是指向 `build/psp_assets` 的 Junction。

---

## 4. 真机诊断与交付

真机 diag 循环、排查顺序、症状表见 `11-device-debug.md`；交付清单、zip、README、md5、清理见 `12-delivery.md`。
