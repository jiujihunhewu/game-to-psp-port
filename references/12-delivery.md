# 12 · 阶段 9：交付（memstick / zip / README / md5 / 清理）

> 交付的唯一标准：**用户把文件夹拷进记忆棒就能玩，且三处 md5 一致**。

---

## 1. memstick 目录（`build/memstick/PSP/GAME/<Game>/`）

```
PSP/GAME/<Game>/
  EBOOT.PBP        程序本体
  assets/          资产包（tex.pack + tex.idx + script.bin + glyph_* + bg/ + bgm/ + voice/ + se/ …）
  psp.ini          交付默认配置
  README.txt       安装说明
  saves/           （运行时生成）
```

- 拷设备时**只拷 EBOOT 与有变化的 assets**，不要整目录重拷（真机 open 慢，用户等不起）。
- `assets/` 与 `build/psp_assets/` 用 Junction/符号链接（PPSSPP 侧），不要整目录复制（半拷贝黑屏）。
- 部署到 PPSSPP 用 `scripts/deploy_ppsspp.py`（小文件复制 + assets Junction）。

---

## 2. `psp.ini` 交付默认

```ini
render=1
sync=1
menu=0
trace=0
prof=0
load=0
diag=1
```

复测期可临时 `prof=1`；交付版不要留 `iofail/voicetest/bgmtest/pcmdump/audiodump/bench/probe` 等测试键（除非 README 写明是诊断用）。

---

## 3. zip 打包

```bash
# 默认 --src=build/memstick -> build/memstick.zip（STORED，保留 PSP/GAME/<Game>/ 前缀）
py <skill>/scripts/make_zip.py --src=build/memstick
py <skill>/scripts/make_zip.py --src=build/memstick --out=build/<Game>_memstick.zip
```

- STORED（资产已压缩，省时间）；`allowZip64=True`。
- zip 内关键文件 md5 抽检（EBOOT、tex.pack、tex.idx、script.bin）。
- **用户未要求不重打**；重打前确认 `build/memstick` 是最新版本（EBOOT md5 一致）。

---

## 4. README.txt（memstick 内）

必须写清：
- 游戏名与标题
- 安装：把 `<Game>` 文件夹放到记忆棒的 `PSP/GAME/` 下；真机 `ms0:/PSP/GAME/<Game>/`；PSV Adrenaline `ux0:pspemu/PSP/GAME/<Game>/`（`F:/pspemu/PSP/GAME/<Game>/`）
- 运行环境：PSP 6.60/6.61 + CFW/HEN（未签名 EBOOT）
- 资产大小（如「约 1.7 GB，tex.pack 约 1.17 GB」）
- 操作说明 / 键位
- 已知问题

---

## 5. 三处 md5 核对

```bash
md5sum psp/EBOOT.PBP build/memstick/PSP/GAME/<Game>/EBOOT.PBP F:/pspemu/PSP/GAME/<Game>/EBOOT.PBP
md5sum psp/ICON0.PNG psp/PIC1.PNG          # 可选
```

- 三处一致才叫交付；把 md5 写进 `交接文档.md` §1 与最新 `### 6.N`。
- 资产 md5（`tex.pack`/`tex.idx`/`script.bin`）一并记录，方便用户核对拷没拷全。

---

## 6. 文档收尾

- `交接文档.md` 顶部加「最新交付」摘要（日期 / EBOOT md5 / 资产 md5 / 已知问题）；§6.N 写清每轮根因/验证/md5；§7 踩坑更新；§8 待办。
- `总结文档_YYYY-MM-DD.md`：按专题汇总（内存 / 加载 / 渲染 / 音频 / 验证 / 清理 / 交付）。
- `README.md`：更新当前状态与「已知差异」。
- 工作日志（`.workbuddy-ai/memory/YYYY-MM-DD.md`）追加本次交付要点。

---

## 7. 清理（用户确认后）

| 项 | 条件 |
|---|---|
| 三处 `*raw` 目录 | 先核对 `tex.idx/tex.pack` md5 一致；删后跑 pack-only 冒烟：0 `rawio file` / 0 `load failed` |
| `build/tmp` 旧 EBOOT / pdb / 调试 exe / 实验目录 | 保留当前 EBOOT 备份与最终日志 |
| 过期 zip | 只留最终版 |
| `build/saves` 残留 | 跑回归前必删 |

---

## 8. 拷贝到记忆棒 / 设备（USB 拷贝会静默丢数据）

> 来源：`psp-developer` 实测（PSP-3000）。USB 大容量存储链路中途断开会静默截断文件，拷贝工具不一定报错：曾出现截断的 EBOOT、以及逐文件“OK”但最终哈希不一致的文件。

1. **先归档再删**：删卡上旧测试版前，先把旧日志拷回 PC（`build/backup/YYYYMMDD_psv/`）。
2. **逐文件拷贝 + 两边哈希**：每个文件拷完比对 md5（EBOOT、tex.idx、script.bin 必查）；失败重试几次；全部拷完再整目录哈希一次。
3. **不要卡对卡大文件拷贝**；不要碰卡上不属于本项目的文件夹（别的项目、CFW 目录、存档）。
4. **安全弹出**；拷贝中断后先在 PC 上检查并修复记忆棒文件系统再复测（损坏的 FAT 会让卡挂载变慢，CFW 可能因此从内部闪存读设置，悄悄关掉 64 MB 内存模式）。
5. 每个测试版一个独立、短标题的文件夹，标题带 build 号；文件夹保持精简（EBOOT、`psp.ini`），资源指向共享目录，减少拷贝量。
6. 拷贝完成后核对设备上的 `EBOOT.PBP` md5 = `build/memstick/.../EBOOT.PBP` = `psp/EBOOT.PBP`（交付三处一致）。

---

## 9. 阶段 9 验收门

- [ ] `build/memstick/PSP/GAME/<Game>/` 内容完整，`psp.ini` 为交付默认
- [ ] EBOOT 三处 md5 一致，资产 md5 记录在案
- [ ] zip（如需）生成且抽检通过；未擅自重打
- [ ] `README.txt` / `交接文档.md` / `README.md` 更新
- [ ] 设备拷贝逐文件哈希通过（无截断）
- [ ] 真机复测通过（用户确认）后清理完成
