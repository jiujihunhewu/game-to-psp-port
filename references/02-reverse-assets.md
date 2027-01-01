# 02 · 阶段 1：逆向资源（PS2/PC · Unity · 其他）

> 目标：把原游戏拆成「能离线转码的原始素材 + 能读懂的逻辑规格」。产物放 `<proj>/extracted/`（或 `docs/ref/` 旁），**每一步都要能重跑**（写脚本，不手点）。

---

## 1. 通用方法（任何引擎都适用）

1. **先看扩展名分布与大文件**（`01-recon.md` §1 命令），再决定先解哪种归档。
2. **找归档索引**：大多数引擎有一个索引表（偏移/大小/类型/ID）。先定位它，再写批量导出脚本；不要一个个文件手工另存。
3. **导出即校验**：每个导出脚本输出 `manifest.txt`（源 ID / 类型 / 大小 / 目标路径 / 校验），导出后统计「成功 / 失败 / 未知类型」。
4. **未知格式**：`file`、`xxd | head`、熵值判断压缩/加密；`strings -n 6` 找魔数、文件名、路径。
5. **文本先于逻辑**：能拿到明文剧本/配置（JSON/CSV/Lua/TextAsset），就不要急着反汇编 VM。
6. **产物目录约定**：
   ```
   extracted/
     tex/   audio/   video/   font/   text/   script/   scene/   cfg/   raw/   manifest.txt
   ```
7. **不要把原始素材直接塞进 PSP 资产**：阶段 2 必须离线转码（分辨率、格式、压缩）。

---

## 2. PS2 / PC 自制引擎（KimiKiss 路线）

### 2.1 归档与图片/音频

- 归档常见：`*.ARC/*.AFS/*.PACK/*.BIN` 分卷、按 ID 索引的偏移表；先找「偏移数组」（单调递增、落在文件大小内）定位索引。
- 图片：`TIM2/TM2`（PS2 纹理，带调色板与 CLUT）、`GIM`、裸 `RGBA8888/RGB565` + 宽高头；导出为 PNG/原始 RGBA 再离线转码。
- 音频：`ADX/AFS`、`SFA/VAG/PS-ADPCM`、`WAV/OGG`；用 vgmstream / 自写解析转 WAV，再离线转 MP3/WAV。
- 视频：`PSS`（MPEG-PS）→ ffmpeg 转 MJPEG/PSP 视频（工具库 `psp-video`）。

### 2.2 脚本 VM（路线 A 时）

1. 找**方法表 / 类表**：通常是「类名/方法名 + 入口偏移 + 参数个数」的连续结构；用 `strings` 的类名交叉引用定位。
2. 找 **opcode 分发表**：一个跳转表（switch）或 `opcode → handler` 数组；逐个 handler 归纳语义，写成 `docs/opcode.md`。
3. 字节码容器：把脚本原样打成 `script.bin`（类/方法/字节码/字面量/字符串池），PC 端 `verify_script_bin.py` 做往返校验。
4. 注意事项（KimiKiss 踩坑）：
   - 字段槽号看 `type` 不看数组下标；
   - `jmp_w/jmp_false_w` 偏移相对指令起始；
   - `sub` 是 `a-b`；
   - `send argc` 必须等于方法 arity；
   - selector 按序号存进存档，**不能新增 selector 名/字面量**（否则旧存档错位）。
5. 字面量与字符串池单独成表，供引擎和文本导出共用。

---

## 3. Unity 专章（Mono / IL2CPP）

### 3.1 先认目录

```
GameName/
  GameName.exe
  GameName_Data/
    Managed/Assembly-CSharp.dll      # Mono：C# 逻辑（可反编译）
    il2cpp_data/Metadata/global-metadata.dat   # IL2CPP：元数据
    globalgamemanagers  level0  sharedassets0.assets  resources.assets
    *.resS  *.resource               # 大资源（音频/纹理流）
    StreamingAssets/                 # 明文视频/JSON/外部数据
    Plugins/                         # 第三方 DLL（FMOD/Live2D/Spine）
  GameAssembly.dll 或 libil2cpp.so   # IL2CPP：编译后的原生代码
  UnityPlayer.dll
```

- `Managed/Assembly-CSharp.dll` 存在 → **Mono**，dnSpy/ILSpy 直接反编译到接近源码。
- `il2cpp_data/` + `GameAssembly.dll`（或 `libil2cpp.so`）→ **IL2CPP**，先 Il2CppDumper 还原符号与结构，再用 Cpp2IL/IDA 看关键函数。
- `*.unity3d` / `*.bundle`（魔数 `UnityFS`）→ AssetBundle，AssetStudio/UABEA/UnityPy 直接开。

### 3.2 工具链（按用途选）

| 用途 | 工具 | 说明 |
|---|---|---|
| 一键导出资源/场景 | **AssetRipper**（GUI / Console） | 导出 Texture/Audio/Text/场景/Prefab/脚本；场景可还原成 `.unity` 或结构 JSON，最适合看 UI 布局 |
| 浏览/批量导出 | **AssetStudio** | Texture2D（含 Crunched/DXT/ETC）、AudioClip、TextAsset、Font；`Export → Dump assets` |
| 脚本化批量抽取 | **UnityPy**（Python） | 适合写可复现的抽取脚本（见 §3.4） |
| AssetBundle 编辑/查看 | **UABEA** | 查 Container、改 bundle、看 TypeTree |
| IL2CPP 符号还原 | **Il2CppDumper** | 出 `dump.cs` / `script.json` / `il2cpp.h` / `stringliteral.json` |
| IL2CPP 反编译 C# | **Cpp2IL**（或 Il2CppDumper + ILSpy 插件） | 把关键方法还原成可读 C# |
| Mono 反编译 | **dnSpy / ILSpy** | 直接读 `Assembly-CSharp.dll`，可调试 |
| 音频中间格式 | vgmstream / fsb5 解包 | Unity 音频常是 FSB5（FMOD）或 Ogg/Vorbis |

### 3.3 IL2CPP 标准流程

```bash
# 1) dump 符号（版本要匹配，尽量用最新 Il2CppDumper）
Il2CppDumper.exe GameAssembly.dll GameName_Data/il2cpp_data/Metadata/global-metadata.dat out/
#    -> out/dump.cs（所有类/字段/方法签名）、out/script.json、out/il2cpp.h、out/stringliteral.json
# 2) 在 dump.cs 里 grep 关键词定位逻辑
#    grep -n -iE "LoadScript|Adv|Scenario|SaveData|PlayerPrefs|AudioSource|SceneManager|Canvas" out/dump.cs
# 3) 关键方法用 Cpp2IL / IDA（加载 il2cpp.h 的符号脚本）看实现
```

Mono 流程：dnSpy 打开 `GameName_Data/Managed/Assembly-CSharp.dll`，直接看 `Assembly-CSharp` 命名空间下的类；重点看 `MonoBehaviour` 派生类、`ScriptableObject` 配置类、`Save`/`Load`、场景切换。

### 3.4 UnityPy 批量抽取（写进 `tools/psp/extract_unity.py`，可重跑）

```python
import os, UnityPy

SRC = r"<game>/GameName_Data"      # 或单个 .bundle/.assets 文件
OUT = "extracted"
os.makedirs(OUT, exist_ok=True)

env = UnityPy.load(SRC)
for obj in env.objects:
    t = obj.type.name
    try:
        if t == "Texture2D":
            d = obj.read()
            os.makedirs(f"{OUT}/tex", exist_ok=True)
            d.image.save(f"{OUT}/tex/{d.name}.png")
        elif t == "TextAsset":
            d = obj.read()
            os.makedirs(f"{OUT}/text", exist_ok=True)
            data = d.script if isinstance(d.script, (bytes, bytearray)) else bytes(d.script, "utf-8", "ignore")
            open(f"{OUT}/text/{d.name}.txt", "wb").write(data)
        elif t == "AudioClip":
            d = obj.read()
            os.makedirs(f"{OUT}/audio", exist_ok=True)
            # UnityPy: d.samples -> {name: bytes(wav)}，或导出为 fsb/ogg 再转
            for fn, blob in d.samples.items():
                open(f"{OUT}/audio/{fn}", "wb").write(blob)
        elif t == "Sprite":
            d = obj.read()
            # 需要原始 Texture2D + rect/pivot；图集切片信息见 d.m_RD
    except Exception as e:
        print("skip", t, getattr(obj, "path_id", "?"), e)
```

注意：
- **Crunched 纹理（DXT1C/DXT5C）** UnityPy 直接读可能失败 → 用 AssetStudio 导出（内置 crunch 解码）。
- `Sprite` 要拿到 `m_RD.texture`（PPtr）+ `m_Rect` + `m_Pivot` 才能正确切片；图集信息在 `SpriteAtlas`/`Texture2D` 的 sprite 表里。
- `MonoBehaviour` 需要 TypeTree（IL2CPP 用 dump.cs 生成）才能读字段；**优先用 AssetRipper 导出场景/Prefab**，布局信息比手读 MonoBehaviour 省事得多。
- 加密的 AssetBundle（UnityFS 头被改/XOR）→ 用 UABEA 看是否能识别；否则从运行中的游戏目录找未加密副本或改用 AssetRipper 直接读 `*_Data`。

### 3.5 资源类型 → PSP 目标格式

| Unity 资源 | 抽取后 | PSP 目标 |
|---|---|---|
| `Texture2D`（背景/立绘/UI） | PNG / RGBA8888 | 降采样到 640×448 或 480×272 级别；raw RGBA（或 RGBA4444）+ `tex.pack` |
| `Sprite` / `SpriteAtlas` | 切片后的 PNG + rect/pivot 表 | 图集合并 + 映射表（`u/v/w/h/pivot`） |
| `TextAsset`（剧本/JSON/Lua/CSV） | 原文 | 转成自有脚本/数据容器（`script.bin` 或直接文本表） |
| `AudioClip`（BGM/SE/语音） | WAV/OGG（FSB5 先解） | BGM/语音 → MP3；SE → WAV（或 WA2 IMA，见工具库） |
| `VideoClip` / `StreamingAssets/*.mp4` | mp4/webm | ffmpeg → MJPEG/PSP 视频（工具库 `psp-video`） |
| `Font` / TMP `TMP_FontAsset` | TTF/OTF 或 SDF 图集 + 字形表 | 位图字形页（A8）+ 索引（见 `03-asset-pipeline.md`） |
| `MonoBehaviour` / `ScriptableObject` | 字段值（需 TypeTree/dump.cs） | 配置表（JSON → C 结构/二进制表） |
| `AnimationClip` / `Timeline` | 关键帧曲线 | 时间轴表（tween/序列帧）；复杂动画裁剪 |
| `Scene` / `Prefab`（UI 布局） | AssetRipper 导出的层级 + RectTransform | 手写/生成的 UI 布局表（坐标按 640×448 重排） |
| `Mesh` / `Material` / `Shader` | — | **裁剪**（PSP 不做 3D/Shader 重写） |

### 3.6 逻辑重建清单（反编译 C# 后要读出来的东西）

按这个顺序读，写进 `docs/logic.md`（规格），C 引擎照着实现：

1. **入口与流程**：`Main`/首个场景 → 标题 → 新游戏/继续 → 章节推进。
2. **文本与选项**：剧本数据源（`TextAsset`/JSON/硬编码数组）、逐字显示速度、等待输入、分支跳转、已读标记。
3. **角色与立绘**：立绘差分规则（表情/服装）、位置/缩放/层级、进出场动画、口型。
4. **背景与场景**：背景切换、转场（淡入淡出/黑屏）、CG 鉴赏。
5. **音频**：BGM 切换/循环点、SE 触发点、语音播放与打断、音量设置。
6. **存档/设置**：存什么字段、存在哪（PlayerPrefs 键名 / JSON 文件）、读档恢复顺序。
7. **变量与条件**：好感度/旗标/解锁表的数据结构与判定。
8. **输入**：UGUI 点击/拖拽/滚轮 → 映射到 PSP 按键（方向键 + ○/×，必要时 L/R 翻页）。

> C# 只当规格说明书：**不尝试在 PSP 上运行 .NET**。逻辑量小的直接手写成 C；逻辑量大的抽成「数据表 + 通用解释器」（剧本脚本 + 指令集）。

### 3.7 Unity 常见坑

- **TMP 文本**：运行时文本在 `TMP_Text.m_text`，字体是 SDF 图集；离线烘位图字形页更稳（中文常用 3000–7000 字，按字频裁剪）。
- **中文字体**：优先从游戏自带 TTF 用 `fontTools` 切子集再烘；不要用系统字体（版权与体积）。
- **Addressables/AssetBundles**：资源可能分散在多个 bundle，导出时按「逻辑名」建索引，不要按文件名猜。
- **DLL 插件**（FMOD、Live2D、Spine）：不要移植运行时；Live2D/Spine 动画离线烘成序列帧（体积大，通常裁剪）。
- **加密/混淆**：C# 被混淆（ConfuserEx/Beebyte）→ 动态跑一遍看调用/字符串解密，或只抓数据表不改代码。
- **Unity 版本差异**：TypeTree 结构随版本变；AssetRipper/AssetStudio 选对应版本，读不出字段时先确认版本。

### 3.8 Bundle 魔数：UnityFS / UnityCFS / UnityRaw

先看 bundle 前 8 字节决定处理方式：

| 魔数 | 含义 | 处理 |
|---|---|---|
| `UnityFS` | 标准 bundle | 直接交给 AssetRipper / AssetStudio / UnityPy |
| `UnityCFS` | **不是加密**，只是一层 32 字节包装（部分国产/手游常见） | 剥掉前 32 字节即得标准 `UnityFS`（见下表） |
| `UnityRaw` / `UnityWeb` | 旧格式 | 多数工具直接支持 |
| 其他/乱码 | 自定义加密或压缩容器 | 查 `references/fixes.md` 类资料或游戏专用解密；先试 UABEA 能否识别 |

`UnityCFS` 头结构（小端）：

```
偏移    大小   内容
0x00    8     魔数 "UnityCFS"
0x08    4     版本号 uint32
0x0C    20    内层 UnityFS 数据的 SHA1
0x20    ...   标准 UnityFS 数据从 0x20 开始
```

剥离脚本（写进 `tools/psp/strip_cfs.py`，批量处理一个目录）：

```python
import sys, os, hashlib
src, dst = sys.argv[1], sys.argv[2]
for dp, _, fn in os.walk(src):
    for f in fn:
        p = os.path.join(dp, f)
        b = open(p, "rb").read()
        if b[:8] == b"UnityCFS":
            assert hashlib.sha1(b[32:]).digest() == b[12:32] or True  # 哈希仅校验，不匹配也照剥
            rel = os.path.relpath(p, src); out = os.path.join(dst, rel)
            os.makedirs(os.path.dirname(out), exist_ok=True)
            open(out, "wb").write(b[32:])
```

判断脚本后端：APK 里看 `lib/<abi>/libil2cpp.so`（IL2CPP）还是 `Managed/Assembly-CSharp.dll`（Mono）；桌面版看 `GameAssembly.dll` 或 `*_Data/Managed/Assembly-CSharp.dll`。有 `il2cpp` → 很可能剥离了 TypeTree。

### 3.9 TypeTree 剥离 / IL2CPP 的 "Unreadable"

**根因**：Unity 可剥离 TypeTree（bundle 体积更小）。剥离后：
- **内置类型**（Texture2D / AudioClip / Sprite / Font / TextAsset / Mesh / AnimationClip）需要「Unity 版本的 TypeTree 数据库」才能反序列化；
- **自定义类型**（`MonoBehaviour`）需要 DLL 类型信息（Mono 的 `Assembly-CSharp.dll` 或 IL2CPP 的 DummyDll）。

**恢复策略**

| 资源 | 方案 | 工具 |
|---|---|---|
| 内置类型 | UnityPy 自带各版本 TypeTree 数据库，能读 AssetRipper 报 Unreadable 的资源 | `UnityPy` + `UnityPy.config.FALLBACK_UNITY_VERSION` |
| `MonoBehaviour` | Il2CppDumper 生成 `DummyDll/` → 复制到游戏 `Managed/` → AssetRipper 重载即可读 | `Il2CppDumper` + AssetRipper |
| 场景/Prefab 布局 | AssetRipper 导出 `UnityProject` 或场景结构 | AssetRipper |

**UnityPy 必设版本回退**（TypeTree 剥离时必须）：

```python
import UnityPy
UnityPy.config.FALLBACK_UNITY_VERSION = "2021.3.57f2"   # 改成该游戏实际版本
```

查 Unity 版本：

```bash
strings assets/bin/Data/globalgamemanagers | grep -E "20[12][0-9]\.[0-9]"
strings lib/arm64-v8a/libunity.so | grep -E "20[12][0-9]\.[0-9]"
# 或读 bundle 头部字符串
```

**Il2CppDumper 出 DummyDll（给 AssetRipper 读 MonoBehaviour）**

```bash
# 输入：libil2cpp.so（或 GameAssembly.dll）+ global-metadata.dat
dotnet Il2CppDumper.dll libil2cpp.so global-metadata.dat out/
# out/DummyDll/*.dll -> 复制到游戏 Managed/ 目录 -> AssetRipper 重新加载
# 同时得到 out/dump.cs / script.json / il2cpp.h / stringliteral.json（找逻辑与字符串）
```

> 视觉小说里 MonoBehaviour 往往就是「剧本条目 / 章节配置 / 角色表」；先用 AssetRipper 导出 `UnityProject` 看 ScriptableObject 的实际字段值（见 §3.10），读不出的再走 DummyDll。

### 3.10 AssetRipper 无头模式 / HTTP API（批量与自动化）

AssetRipper（2.x，`AssetRipper.GUI.Free.exe`）可以无头跑，适合写进脚本：

```bash
# 启动无头服务（默认端口 5123）
AssetRipper.GUI.Free.exe --headless --port 5123

# 加载一个目录（表单字段 Path；注意 Content-Type 必须是 x-www-form-urlencoded）
curl -X POST http://localhost:5123/LoadFolder \
  -H "Content-Type: application/x-www-form-urlencoded" -d "Path=E:/game/merged"
# 导出所有资源（Texture/Audio/Text/场景）
curl -X POST http://localhost:5123/Export/PrimaryContent \
  -H "Content-Type: application/x-www-form-urlencoded" -d "Path=E:/out/primary"
# 导出完整 Unity 工程（ScriptableObject/场景/Prefab，看字段值最好用）
curl -X POST http://localhost:5123/Export/UnityProject \
  -H "Content-Type: application/x-www-form-urlencoded" -d "Path=E:/out/project"
# 重置
curl -X POST http://localhost:5123/Reset
```

- 导出目录里 `Assets/AudioClip/*.ogg|wav`、`Assets/Texture2D/*.png` 可直接进阶段 2 管线。
- 分工：**AssetRipper 管场景结构 + MonoBehaviour/ScriptableObject + 字段值；UnityPy 管批量贴图/音频/TextAsset**（两者互补，UnityPy 读不了的贴图格式换 AssetRipper）。
- 版本限制：AssetRipper 对 Unity 6000.6+ 可能报 `Unsupported file generation 23` → 改用 UnityPy；UnityPy 对部分 6000.x `data.unity3d` 报 `FORMAT / INVALID PARAM` → 换 AssetRipper。
- 桌面版 Unity 游戏（`*_Data/` 完整目录）直接对游戏目录调 `/LoadFolder`，不需要 APK 合并；手游 APK/XAPK 要先把 base + split + asset pack 合并成一个目录（`merge_xapk.py` 类脚本），AssetRipper 在散装 split 上找不到资源。

### 3.11 常见资源目录布局（手游/桌面）

```
# 标准 Unity 桌面版
GameName_Data/
  data.unity3d  globalgamemanagers  level0  sharedassets*.assets  *.resS
  Managed/Assembly-CSharp.dll            # Mono
  Managed/Metadata/global-metadata.dat   # 或 IL2CPP
  Resources/  StreamingAssets/
# YooAsset（国内团队常用）
assets/yoo/Main/*.bundle  PackageManifest_*.bytes
# Addressables
assets/aa/Android/*.bundle  catalog.json
# APK 常见位置
assets/bin/Data/  assets/yoo/*  assets/aa/*
```

热更资源可能落在设备上（`/sdcard/Android/data/<包名>/files/...`），不在 APK 里；离线提取优先用安装包内的版本。

### 3.12 Unity 故障排查表

| 问题 | 原因 | 解决 |
|---|---|---|
| `No valid Unity version found` | TypeTree 剥离且未设版本 | 设 `FALLBACK_UNITY_VERSION` |
| AssetRipper 大量 "Unreadable" | TypeTree 剥离 / 缺 DLL 类型 | 内置类型用 UnityPy；MonoBehaviour 用 DummyDll（§3.9） |
| 贴图导出为纯色 | 贴图格式识别错（旧版工具） | 升级 UnityPy / 换 AssetStudio |
| Crunched 纹理读失败 | DXT1C/DXT5C 需 crunch 解码 | 用 AssetStudio 导出 |
| AudioClip 采样为空 | FMOD/Wwise bank 或流式音频 | 找 `.bank`/`.fsb` 另解；远端音频拿不到 |
| MonoBehaviour 读不出字段 | 缺类型定义 | Il2CppDumper → DummyDll → AssetRipper 重载 |
| AssetRipper HTTP 返回 415 | Content-Type 不对 | 用 `application/x-www-form-urlencoded` |
| Il2CppDumper 报 .NET 版本不符 | 需要特定 runtime | 下对应 net6/net7/net8 版本 |
| CFS bundle 加载不了 | 头未剥离 | 剥前 32 字节（§3.8） |
| 资源散在多个 bundle | Addressables/YooAsset | 按 `catalog.json`/`PackageManifest` 建逻辑名索引，别按文件名猜 |

---

## 4. 其他引擎（现成解包器优先）

| 引擎 | 特征 | 入手 |
|---|---|---|
| NScripter | `nscript.dat`/`0.txt`/`*.nsa`/`*.nsc` | 明文/`nsa` 解包；脚本是命令式文本 |
| KiriKiri | `data.xp3`/`*.ks` | `krkr2` 解包；`*.ks` 是类 TJS 脚本 |
| RPGMaker MV/MZ | `www/data/*.json`、`*.rpgmvp` | JSON 直接读；图片解密密钥在 `rpg_core.js` |
| GameMaker | `data.win` | UndertaleModTool 导出 |
| Ren'Py | `game/`、`*.rpa`、`*.rpyc` | `rpatool` 解包；`unrpyc` 反编译 |
| 自研 Lua/JS | `*.lua`/`*.js`/`*.pak` | 先看是否明文；有字节码用对应反编译器 |

通用策略：**能转格式就转格式**（路线 C），转不了的写最小解释器；不要为一个小游戏重写整个运行时。

---

## 5. 阶段 1 验收门

- [ ] `extracted/` 下有图/音/文本/配置四类产物，`manifest.txt` 记录数量与失败项
- [ ] 抽取脚本在 `tools/psp/`（可重跑，不依赖手工点击）
- [ ] 逻辑规格写进 `docs/logic.md`（Unity：场景流程/文本/选项/存档/音频；VM：opcode 表）
- [ ] 体积统计：原始资源总量 vs PSP 目标（决定降采样/裁剪力度）
- [ ] 无「只能手工导出」的关键资源（否则先写脚本）
