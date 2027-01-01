# 05 · 阶段 4：编译（PC 版 + PSP 版）

> 两个目标、两条命令：PC 版用 `zig cc`（或 gcc/clang）产出 `build/k2test.exe`；PSP 版用 pspdev 产出 `psp/EBOOT.PBP`。
> 模板在 `assets/templates/Makefile.psp`，`scaffold.py` 会按新工程名填好。

---

## 1. 工具链（本机实际路径，新机器按需安装）

| 项 | KimiKiss 环境 |
|---|---|
| pspdev | `E:/PS2Port/tools/pspdev`（psp-gcc 15.2.0） |
| MSYS2 | `E:/PS2Port/tools/msys64`（`etc/fstab` 把 `/pspdev` 映射到 `E:/PS2Port/tools/pspdev`） |
| 构建入口 | `/e/PS2Port/tools/msys64/usr/bin/bash.exe -lc /e/PS2Port/tools/pspbuild.sh`（= `export PATH=/pspdev/bin:$PATH; cd <proj>/psp; make`） |
| 产物 | `psp/EBOOT.PBP`（PARAM.SFO + ICON0 + PIC1 + DATA.PSP） |
| PC 编译器 | `E:/PS2Port/tools/ziglang/zig.exe cc -O2 -std=c11` |
| Python（构建脚本用） | msys 里可用的 python（Makefile 的 `PYTHON=`，需能跑 `fixup_imports.py`） |

没有 pspdev 时：装 PSPDEV（pspdev 的 msys2 包或官方 release，含 `psp-gcc`/`psp-fixup-imports`/`pack-pbp`），确认 `$PSPDEV` 指向安装目录；PC 端任何 C11 编译器都行（zig cc 免装）。

---

## 2. 导入库与 8002013C（真机/Adrenaline 第一杀手）

**症状**：PSV Adrenaline / 真机启动即报 `8002013C = SCE_KERNEL_ERROR_LIBRARY_NOTFOUND`；PPSSPP 完全正常。

### 2.1 规则
1. 用户态 EBOOT 只链接 `-lpspuser`；**绝不导入 `*ForKernel` 系库**（Adrenaline v8.1.0 拒绝）。
2. **不要 `sceDmacMemcpy` / `-lpspdmac`**：真机用户态解析不到；大块拷贝用 4× 展开 32 位循环即可。
3. **不要 `sceNetInet`**：PSV Adrenaline v8.1.0 固件（`ux0:data/PSPEMUCFW/flash0/kd/`）没有 `pspnet*.prx`。
   - 新版 pspsdk 的 `libcglue.a` `_close.o` 会拉进 socket 桩 → `pspmain.c` 加 `PSP_DISABLE_NEWLIB_SOCKET_SUPPORT();`（`pspmoduleinfo.h`）即可去掉。
4. 已验证可用：`sceMp3 / sceAudio / sceCtrl / sceDisplay / scePower / sceRtc / sceUtility` 与 newlib 自带用户库。
5. 需要新的系统能力时，先查 `libpspuser.a` 里有没有对应导出，而不是加 `-lpspkernel`。

### 2.2 排查姿势（不要盲猜库）
1. 解析 EBOOT/ELF 的 `.lib.stub` 列出导入库（`readelf -S` / 脚本），确认当前库集合**不多于最后一次真机跑通那版**。
2. 对照设备 `ux0:data/PSPEMUCFW/flash0/kd/` 模块是否存在。
3. 已确认库没多 → 转环境（CFW/Adrenaline 版本、固件目录、是否被改），用**最小探针 EBOOT 二分**（只留基础库 → 再加媒体库）。
4. 判断 EBOOT 是否真被执行：只看设备上有没有 `diag.err` / `k2boot.txt`。

### 2.3 其他链接坑
- `PSP_HEAP_SIZE_KB(N)` 申请失败后 libcglue `_sbrk` 永远 -1；改用**自带 `_sbrk`**（见 `07-memory.md` §2）。
- `-lc` 位置错 → 未定义符号或运行异常（`-lc` 必须最前）。

### 2.4 `fixup_imports.py`（pspsdk 官方工具不可信）
`psp-fixup-imports` 假设每个库的 stub 在 `.sceStub.text` 连续；`-lpspuser` 下 `libpspuser.a` 的 stub 被链接器分两批拉入，`IoFileMgrForUser/ThreadManForUser/...` 被拆成两段，官方工具警告 `stubs out of order` 后仍按连续写表 → 加载器把 NID 解析到错误函数。
**误导性症状**：看起来像 newlib 堆坏了（`malloc` 失败、`arena=0`、`fstat/ftell` 返回 `0x8002013A`）。
**修法**：`NO_FIXUP_IMPORTS=1`，链接后用 `psp/tools/fixup_imports.py <elf>` 原地重建（分组重排 + 改 j/jal 与数据指针 + 重写 `.rodata.sceNid` / `.lib.stub`）。脚本对 `-lpspkernel` 构建与官方工具输出逐字节一致，可作回归。

---

## 3. Makefile 要点

模板：`assets/templates/Makefile.psp`（`scaffold.py` 已填 `TARGET`/`TITLE`/`PYTHON`）。

- `OBJS = $(patsubst src/%.c,src/%.o,$(wildcard src/*.c)) $(patsubst src/%.S,src/%.o,$(wildcard src/*.S))` —— 自动收源文件。
- `LIBS = -lc -lpspmp3 -lpspaudio -lpspctrl -lpspdisplay -lpsppower -lpsprtc -lpspuser -lm` —— **`-lc` 必须在最前**（psp-gcc 15 链接顺序）。
- **不要 `-lpspkernel`**（见 §2）。
- `NO_FIXUP_IMPORTS = 1` + `$(PYTHON) tools/fixup_imports.py $@`（见 §2.4）。
- `CFLAGS` 常用：`-O2 -G0 -Wall -Wno-unused-function -Wno-unused-variable -D_PSP_FW_VERSION=600 -Iinclude -I.`
- 可选：`-mno-explicit-relocs` 之类一般不需要；不要开 `-ffast-math`（定点代码依赖确定性）。

---

## 4. 两条构建命令

```bash
# PC 版（zig cc）
E:/PS2Port/tools/ziglang/zig.exe cc -O2 -std=c11 -Ipsp/include psp/src/*.c -lm -o build/k2test.exe

# PSP 版（pspdev，经 msys 环境）
/e/PS2Port/tools/msys64/usr/bin/bash.exe -lc /e/PS2Port/tools/pspbuild.sh   # -> psp/EBOOT.PBP
```

- PC 编译**零警告**（`-Wall`），PSP 编译同样；警告当错误看。
- 每次改完代码顺序：`备份 → PC 编译 → PSP 编译 → 四流回归 MATCH → PPSSPP 冒烟 → 同步 memstick`。
- 新增源文件不用改 Makefile（wildcard）；新增库要同步改 `LIBS` 并跑一次真机（见铁律 8）。
- 构建产物与 md5 记进 `交接文档.md` §1 / §6.N。

---

## 5. 编译 / 链接 / 启动期陷阱（psp-developer 实测 + KimiKiss 补充）

> 来源：`SandstoneDev/psp-developer`（PSP-3000 / 3008 实测）与 KimiKiss 真机经验。只保留视觉小说移植会撞到的条目；GE/3D/Media Engine 相关见 `14-external-refs.md`。

| 陷阱 | 现象 | 处理 |
|---|---|---|
| GCC 删掉空探测 `malloc(n); if (p) free(p);` | “还有空间吗”的检查永远返回 yes | 用 `volatile` 指针实际写/读一次该块 |
| `PSP_HEAP_SIZE_MAX()` / `PSP_HEAP_SIZE_KB(-1)` | stdio 挂起、线程栈/open 失败 `0x80020190` | 用自带 `_sbrk` 自适应堆（`07-memory.md` §2）；或 `PSP_HEAP_SIZE_KB(-4096)` + `PSP_HEAP_THRESHOLD_SIZE_KB(4096)` |
| `PSP_HEAP_SIZE_KB(N)` 申请失败 | libcglue `_sbrk` 永远返回 -1（`arena=0`） | 同上，别依赖宏申请固定堆 |
| ARK 下无当前工作目录 | 相对路径报 `0x8002032C`（`NOCWD`） | 启动时 `sceIoChdir(<argv[0] 所在目录>)`，或一律用绝对路径 `ms0:/PSP/GAME/<Game>/...` |
| 64 MB 模式只是“请求” | `PSP_LARGE_MEMORY=1` 只写 PARAM.SFO 的 `MEMSIZE`；CFW 启动时决定；卡挂载慢曾让机器回退到小内存 | 启动读 `sceKernelTotalFreeMemSize()`，按实际余量建池/给日志，不足时降级而不是崩 |
| 热路径里的 `double` | 每次运算一次软浮点库调用（`__adddf3/__muldf3/__divdf3`） | 用 `float` 或定点；`-Wdouble-promotion`；`psp-objdump -d x.elf \| grep -E "__adddf3\|__muldf3\|__divdf3"` 自查 |
| 新线程的 FPU trap 默认开着、FPU 寄存器是 signaling NaN（FCR31=0x00000E00） | 内联汇编读未初始化 FPU 寄存器会 trap，PPSSPP 不 trap | 用前先写寄存器；VN 主线用定点/软浮点，不碰 VFPU |
| 线程栈来自用户分区，不在你的堆里 | 日志显示堆还有几 MB，建线程却失败 `0x80020190` | 提前预留栈（主线程 + 音频 3 线程 32 KB 等）；创建失败要计数并降级 |
| 时钟读数不可信 | `scePowerGetCpuClockFrequency` 在 ARK “443” 下仍报 333（实际 ~454） | 每个日志头带 build 号 + 用 timed CPU loop 标定；性能对比只信同一标定 |
| 退出后关机/挂起 | 退出顺序不对（先退 kernel 再停音频等） | 固定顺序：停音频与媒体 → 释放资源 → 打日志 → `sceKernelExitGame`，每步先写日志（见 `06-psp-backend.md` §7） |
| 超频 | 自己写时钟寄存器会导致关机 | 只用 CFW 文档化的调用，且放在 `main()` 第一行；设计按 333 MHz |
| 每个日志行没有 build 号 | 分不清哪次运行、哪次构建 | 构建号进 XMB 标题、日志头、屏幕；归档文件名带 build 号 |

**构建前自检（对应 `psp-developer` 的 `doctor.py` 思路）**：确认 `psp-gcc`/`make`/`pack-pbp`/`python` 在 PATH，PPSSPP 与 ffmpeg 可用；缺什么先报给用户，不要静默下载。

---

## 6. 阶段 4 验收门

- [ ] PC 版编译通过、零警告、能跑 60 s
- [ ] PSP 版编译通过、生成 `psp/EBOOT.PBP`（`pack-pbp` 成功）
- [ ] `readelf` 确认 `.lib.stub` 只含用户库（无 `*ForKernel`/`sceDmac`/`sceNetInet`）
- [ ] PPSSPP 冒烟能进标题/序章，0 `load failed`
- [ ] `fixup_imports.py` 在构建流程里自动执行（`make` 后直接可用）
- [ ] 启动日志头含 build 号；相对路径已改成绝对路径或已 `sceIoChdir`
