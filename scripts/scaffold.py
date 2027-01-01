#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Scaffold a new visual-novel / ADV -> PSP port project (source: PS2/PC/Unity/other).

Creates the directory layout, psp/Makefile (from the skill template),
psp/tools/fixup_imports.py, build/memstick/PSP/GAME/<name>/psp.ini,
README.txt, README.md / 交接文档.md skeletons and docs/{recon,logic,dead_ends}.md
(existing files are kept).

Usage:
  python scaffold.py --dir E:/PS2Port/NewGamePSP --name NewGame --title "NewGame PSP"
"""
import argparse
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
TPL = os.path.join(SKILL, "assets", "templates")

README_MD = """# {title}

《{name}》→ PSP（PSP-2000/3000，64 MB；PSV Adrenaline 可跑）移植工程。

> 引擎/路线：待填（阶段 0 定：A 兼容 VM / B 资源抽取+逻辑重建 / C 转格式）。

- 工作文档：`PSP移植工作文档.md`（方案、裁剪、模块映射、资产管线、里程碑、验收）
- 交接文档：`交接文档.md`（现状、交付物、构建/运行/回归、踩坑、待办）

## 五条裁剪（开工前定，不中途改）

1. 砍非主线：
2. 音频全部离线转码：
3. 画面布局（如 640×448 等比缩放 + 左右黑边）：
4. 目标机型/内存：
5. 存档方案：

## 目录

| 路径 | 说明 |
|---|---|
| `psp/src/`、`psp/include/` | 共享 C 引擎（PC + PSP） |
| `psp/Makefile`、`psp/EBOOT.PBP` | pspdev 构建入口与产物 |
| `psp/tools/fixup_imports.py` | `-lpspuser` 构建的导入表重建 |
| `tools/psp/` | 资产编译与校验脚本 |
| `docs/recon.md` | 侦察发现 + 任务清单（长程工作文件，每 2–3 次工具调用写回） |
| `docs/logic.md` | 逻辑规格（C#/VM 读出来的规则，C 引擎照此实现） |
| `docs/dead_ends.md` | 死胡同记录（同一问题 10 次工具调用无进展就写一条） |
| `build/psp_assets/` | 资产产物 |
| `build/golden/` | Python 参考轨迹 / 黄金基准 |
| `build/routes/` | 路线回归产物 |
| `build/backup/YYYYMMDD_HHMM/` | 改代码前的备份 |
| `build/memstick/PSP/GAME/{name}/` | 可直接拷进记忆棒的部署目录 |

## 构建与运行

```bash
# PC 版
E:/PS2Port/tools/ziglang/zig.exe cc -O2 -std=c11 -Ipsp/include psp/src/*.c -lm -o build/k2test.exe
# PSP 版
/e/PS2Port/tools/msys64/usr/bin/bash.exe -lc /e/PS2Port/tools/pspbuild.sh   # -> psp/EBOOT.PBP
# 部署 / 回归 / 冒烟见 交接文档.md 与 skill game-to-psp-port
```

## 当前状态

- [ ] 阶段 0 侦察与裁剪（`docs/recon.md` 开头）
- [ ] 阶段 1 逆向资源（`docs/logic.md` 同步写）
- [ ] 阶段 2 资产管线
- [ ] 阶段 3 共享 C 引擎（PC）
- [ ] 阶段 4 编译（PC + PSP）
- [ ] 阶段 5 PSP 平台后端
- [ ] 阶段 6 内存（连续池）
- [ ] 阶段 7 性能（加载 / 渲染 / 音频）
- [ ] 阶段 8 验证与真机
- [ ] 阶段 9 交付
"""

RECON_MD = """# 侦察记录（recon）

> 每 2–3 次工具调用就把发现写回这里；`## Next Tasks` 是跨会话任务清单。

## 已确认事实

- 引擎/版本：
- 资源目录与格式：
- 逻辑载体（VM 字节码 / C# / 脚本 / 配置）：

## Findings

（按日期追加：发现 / 证据 / 结论）

## Next Tasks

- [ ] 阶段 0：识别引擎与资源格式
- [ ] 阶段 0：定五条裁剪（写进 README）
- [ ] 阶段 1：抽取图 / 音频 / 文本 / 配置
"""

LOGIC_MD = """# 逻辑规格（logic）

> 从 C# 反编译 / VM 反汇编读出来的规则，C 引擎照此实现；每条注明证据来源。

## 1. 入口与流程
## 2. 文本与选项
## 3. 立绘差分与位置
## 4. 背景与转场
## 5. 音频（BGM / SE / 语音）
## 6. 存档 / 设置字段
## 7. 变量与条件
## 8. 输入映射
"""

DEAD_ENDS_MD = """# 死胡同记录（dead_ends）

> 同一问题 10 次工具调用无进展就写一条；同一任务跨 3 个会话无进展 → 任务分解错了，整体换路。

| 日期/轮次 | 任务 | 试过什么 | 为什么失败 | 更好的方向 |
|---|---|---|---|---|
"""

HANDOFF_MD = """# {title} — 交接文档

> 日期：{date} 创建。每轮修复在 §6 追加 `### 6.N`（根因 / 改动 / 验证 / 交付 md5），顶部加摘要。

## 0. 一句话现状

（待填）

## 1. 交付物在哪

| 东西 | 位置 |
|---|---|
| memstick 部署目录 | `build/memstick/PSP/GAME/{name}/` |
| PSP 可执行体 | `psp/EBOOT.PBP`（md5 待填） |
| zip | `build/memstick.zip`（未重打） |
| PC 控制台引擎 | `build/k2test.exe` |

## 2. 怎么运行 / 3. 怎么构建 / 4. 回归与验证

（待填：PC 编译、PSP 编译、四流回归、PPSSPP 冒烟、真机部署、psp.ini 键）

## 5. 代码地图（`psp/src/`）

（待填）

## 6. 已验证结论与每轮修复

### 6.1 PC 回归基线

（待填）

## 7. 踩过的坑（不要重复踩）

（待填；通用坑先查 skill `game-to-psp-port` 的 `references/`）

## 8. 未完成 / 待办

（待填）

## 9. 用户约定 / 偏好

- 简体中文交流；不改键位；菜单默认关；改代码前备份到 `build/backup/YYYYMMDD_HHMM/`；
- 共用代码改动必跑 PC 四流回归 `RESULT: MATCH`；用户未要求不重打 zip。

## 10. 交接检查清单

- [ ] PPSSPP 冒烟通过（0 load failed / oom=0）
- [ ] 真机启动不报 8002013C
- [ ] 真机 diag：oom=0 / trims 正常 / 无 load failed
- [ ] 三处 EBOOT md5 一致
"""

MEMSTICK_README = """{title}

安装：把 {name} 文件夹放到记忆棒的 PSP/GAME/ 下
      真机：ms0:/PSP/GAME/{name}/
      PSV Adrenaline：ux0:pspemu/PSP/GAME/{name}/（F:/pspemu/PSP/GAME/{name}/）
运行环境：PSP 6.60/6.61 + CFW/HEN（未签名 EBOOT）

目录：
  EBOOT.PBP      程序本体
  assets/        资产包
  psp.ini        配置（可选，删除则用默认值）
  README.txt     本文件

psp.ini 常用键：render sync trace prof menu load diag probe heapsize（见 skill game-to-psp-port）
"""


def write_if_missing(path, text):
    if os.path.exists(path):
        print("keep  :", path)
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    print("wrote :", path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True, help="new project directory")
    ap.add_argument("--name", default=None, help="folder name under PSP/GAME (default: dir basename)")
    ap.add_argument("--title", default=None, help="EBOOT title / doc title")
    ap.add_argument("--python", default="python", help="python interpreter used by Makefile")
    a = ap.parse_args()

    root = os.path.abspath(a.dir)
    name = a.name or os.path.basename(root)
    title = a.title or (name + " PSP")
    date = time.strftime("%Y-%m-%d")

    dirs = [
        "docs", "psp/include", "psp/src", "psp/tools", "tools/psp",
        "build/backup", "build/golden", "build/routes", "build/tmp", "build/psp_assets",
        "build/memstick/PSP/GAME/" + name,
    ]
    for d in dirs:
        os.makedirs(os.path.join(root, d), exist_ok=True)
    print("dirs  :", root)

    # Makefile
    mk_src = os.path.join(TPL, "Makefile.psp")
    mk = open(mk_src, encoding="utf-8").read()
    mk = mk.replace("__TARGET__", name.lower() + "psp").replace("__TITLE__", title)
    mk = mk.replace("__PYTHON__", a.python)
    mk_dst = os.path.join(root, "psp", "Makefile")
    if not os.path.exists(mk_dst):
        with open(mk_dst, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(mk)
        print("wrote :", mk_dst)
    else:
        print("keep  :", mk_dst)

    # fixup_imports.py
    fi_src = os.path.join(HERE, "fixup_imports.py")
    fi_dst = os.path.join(root, "psp", "tools", "fixup_imports.py")
    if not os.path.exists(fi_dst):
        shutil.copy2(fi_src, fi_dst)
        print("copied:", fi_dst)
    else:
        print("keep  :", fi_dst)

    # memstick psp.ini + README.txt
    mem_dir = os.path.join(root, "build", "memstick", "PSP", "GAME", name)
    write_if_missing(os.path.join(mem_dir, "psp.ini"),
                     open(os.path.join(TPL, "psp.ini"), encoding="utf-8").read())
    write_if_missing(os.path.join(mem_dir, "README.txt"),
                     MEMSTICK_README.format(name=name, title=title))

    # project docs
    write_if_missing(os.path.join(root, "README.md"),
                     README_MD.format(name=name, title=title))
    write_if_missing(os.path.join(root, "交接文档.md"),
                     HANDOFF_MD.format(name=name, title=title, date=date))
    write_if_missing(os.path.join(root, "docs", "recon.md"), RECON_MD)
    write_if_missing(os.path.join(root, "docs", "logic.md"), LOGIC_MD)
    write_if_missing(os.path.join(root, "docs", "dead_ends.md"), DEAD_ENDS_MD)

    print("""
next steps:
  1. copy the read-only PC baseline (pc/, tools/, assets/, docs/) into the project
  2. fill docs/recon.md (engine, formats, tasks) and README.md 五条裁剪
  3. read skill game-to-psp-port references/00-roadmap.md and follow phases 0-9
  4. backup before every code change: build/backup/YYYYMMDD_HHMM/
""")
    return 0


if __name__ == "__main__":
    sys.exit(main())
