# CRC3D3 简体中文汉化

《カスタムロマンスシティ3D3 / Custom Romance City 3D3》及其配套的 KCES2（KissCharacter EditSystem/CR EditSystem）的简体中文补丁。

以下两个包**互不依赖**，可选装：

| 包 | 目标 |
|---|---|
| `crc3d3-zh-<版本>.zip` | 游戏本体 |
| `crc3d3-kces-zh-<版本>.zip` | 角色编辑器 | 

## 适配版本

| 项 | 版本 | 相关 |
|---|---|---|
| 游戏 | CRC3D3（1.4.2） | [游戏更新补丁地址](https://crc3d3.jp/update/) |
| 编辑器 | 版本号：13605（1.4.0 更新后的） | 更新随游戏补丁提供 |
| BepInEx | 5.4.23.6 | 发行包已内置，无需另装 |

## 汉化覆盖范围

| 层 | 状态 | 说明 |
|---|---|---|
| 剧情对白 | 完成 | 去重 71,002 条，可显示文本已全部汉化（另剩 279 条玩法菜单装饰分隔行未译） |
| 系统消息 | 完成 | 右下角弹窗（任务/约会完成/相册解锁/食谱获得/教程条目）164 条，0.3 起新增 |
| 界面文本 | 完成 | 预制体静态文字与程序集硬编码文案已覆盖 |
| 界面贴图 | **进行中** | 烘焙在贴图里的文字：477 张目标中 196 张已嵌字并运行时替换，107 张待嵌字，174 张英文UI/LOGO 无需处理 |
| 数据表文案 | 完成 | 商品名、地点、事件、SNS 正文、约会路线等 4,664 条 |
| 角色编辑器 | 完成 | 语言表词条 + 界面文本 + 硬编码文案 + 部件名/说明文本，去重 8,543 条 |

### 界面贴图（已有嵌字进行中）

游戏里有相当一部分界面文案**画在贴图里**，不走文本系统——按钮、页签、小标题这些，只能改图。

**目前嵌字工作已由 [幻想（@hoshinoyuki012）](https://github.com/hoshinoyuki012) 接手**并进行中，196 张已嵌字，107 张待嵌字或剔除。**部分英文UI/LOGO属于游戏原版体验故未作汉化。**

## 安装

### 游戏本体

解压到游戏根目录（与 `CRC 3D 3.exe` 同级），如提示覆盖确认即可。（0.3.5及更早版本所附的安装脚本不再提供）

注意：本包会更新 BepInEx 核心，并用随包的 `BepInEx/config/BepInEx.cfg` 覆盖原配置（预置项已开启），**所以如果你之前对 BepInEx 全局设置有过修改会被重置**。

装完后应是这样：
```
CRC 3D 3.exe
winhttp.dll
doorstop_config.ini
.doorstop_version
BepInEx/
├─ core/
├─ config/
│  └─ BepInEx.cfg
└─ plugins/
   └─ Crc3d3ChineseFont/
      ├─ Crc3d3ChineseFont.dll
      ├─ crc3d3.charset.txt
      ├─ build-info.json
      ├─ translations/zh-CN/*.jsonl
      └─ textures/*.png
```

### 角色编辑器

编辑器是独立程序，需要单独安装一份。把 `crc3d3-kces-zh-<版本>.zip` 解压到编辑器目录
（与 `CR EditSystem.exe` 同级）并覆盖同名文件即可。包内同样内置 BepInEx 与预置配置。

## 卸载

删除 `BepInEx/plugins/Crc3d3ChineseFont/` 即可卸载补丁，游戏原始文件未被改动。
如果该目录下的 BepInEx 只用于本补丁、没有其它插件，可一并删除 `BepInEx/`、`winhttp.dll`、
`doorstop_config.ini`、`.doorstop_version`。编辑器同理，删除 `BepInEx/plugins/Crc3d3KcesZh/`。

## 常见问题

**中文仍显示方框**
字体补丁没生效。确认 DLL 在 `plugins` 下，日志里有 `font patch active` 与 `prewarm missing=0`。

**界面是中文，但某一类界面一直是日文**
先确认 `BepInEx/config/BepInEx.cfg` 里 `HideManagerGameObject = true`。发行包已经预置该项；
如果被其它 BepInEx 安装或工具改回 `false`，改回 `true` 后重启游戏。
这一项没开时，BepInEx 的管理器对象会被场景销毁，补丁只在标题画面有效。

**剧情仍是日文**
日志里没有 `KAG hook installed`。多半是配置里关了 `TranslateScriptDialogue`，改回 `true` 重启。

**有几句没翻译**
未命中的原文会累积到 `BepInEx/plugins/Crc3d3ChineseFont/dump/untranslated.txt`，
连同 `dump/stats.json` 一起提 Issue 即可。

**界面贴图还是日文**
先看日志有没有 `sprite patch active`。有的话多半是这张图还没人嵌（`textures/ui-textures-status.tsv` 里状态不是 shipped），
或者 `textures/` 目录没跟着 DLL 一起装上。装完后可对照 `sprite-hits` 计数确认。

**打开某些界面会顿一下**
整屏大图的汉化首次显示要解码，大概 10~30 ms。嫌明显可把 `crc3d3.uisprites.cfg` 的
`PreloadMaxPixels` 调大（会多占显存），或把 `Preload` 关掉。

## 目录说明

| 目录 | 内容 |
|---|---|
| `src/Shared/` | 两个产物共用的源码（译文目录、匹配器、dump、统计、文本与贴图钩子） |
| `src/Crc/` | 只属于本体的部分（KAG 对白、TMP 字体、主循环驱动） |
| `src/Kces/` | 只属于角色编辑器的部分（legacy 字体、语言开关、I2 相关） |
| `translations/` | 译文与术语表（`kces_*.jsonl` 是编辑器那批） |
| `tools/` | 统一 CLI（`l10n.py`）与 IL 查看器 |
| `textures/` | 界面贴图：协作母版、当前版本清单、状态表、发货包 |
| `docs/` | 技术文档 |
| `dist/` | 本体的编译产物；`dist/kces/` 是编辑器的 |
| `vendor/bepinex/` | 内置到发行包的 BepInEx 官方原件与预置 cfg |
| `build/` | 构建与打包脚本 |
| `game/` | 可选：游戏放在这里可被自动找到 |

## 自行构建

需要 .NET SDK 9、Python 3.10+。两个产物各有一个 csproj，共用 `src/Shared/`。

```
build\build.ps1                                          # 自动查找游戏与编辑器目录
build\build.ps1 -GameDir "D:\games\crc3d3" -SaveGameDir  # 指定并记住游戏目录（写 .gamepath）
build\build.ps1 -KcesDir "D:\kces\kcesplg_crc3d3" -SaveKcesDir   # 同上，编辑器目录（写 .kcespath）
build\build.ps1 -OnlyCrc                                 # 只编本体
build\build.ps1 -Pack                                    # 额外生成两个 zip
```

- 目录查找顺序：`-GameDir`/`-KcesDir` → 环境变量 → 仓库根 `.gamepath`/`.kcespath` → 默认位置 → 同级目录。
  编辑器目录默认试 `<游戏目录>\kcesplg_crc3d3`，找不到就跳过编辑器产物。
- `python tools\l10n.py doctor` 可随时自检两个目录与依赖。
- 产物在 `dist/`（本体）与 `dist/kces/`（编辑器），可直接覆盖到各自目录测试。
  改了 `src/` 必须重新构建并提交两个 DLL。
- 构建会调用 `textures deploy`，把 `textures/ui-textures-zh.zip` 解到 `dist/` 的插件目录；换一批嵌字图后重跑即可。
- 发行包由 `build\package.py` 自动装入 `vendor/bepinex/` 的 BepInEx 运行时与预置 cfg，并做哈希与内容自检；
  只有重新编译 DLL 时才需要本机游戏目录里的 BepInEx 5 程序集作为编译引用。
- 中间产物占用变大时用 `build\clean.ps1` 清理（默认只清发行暂存，`-Gen` 连提取结果一起删）。

## 参与

译文、术语、文档都欢迎。请先读 `CONTRIBUTING.md`，尤其是术语裁决规则——不加约定的译文会被退回。

## 贡献者

- [幻想（@hoshinoyuki012）](https://github.com/hoshinoyuki012)：界面贴图嵌字

## 许可

代码与文档以 MIT 发布，详见 `LICENSE`。游戏本体及相关资源的权利归 KISS 所有。
发行包内置第三方运行时 BepInEx（含 UnityDoorstop 等），其许可声明与全文见 `THIRD-PARTY-NOTICES.md`。

仓库内的游戏资源只有 `textures/` 下两组界面贴图：`ui-textures.zip`（1.3.1 原图，嵌字母版）与
`ui-textures-zh.zip`（已嵌字的替换图）。它们不走文本系统，只能改图，放在这里仅用于汉化协作，
请勿用于其它用途或单独再分发。除此之外不含任何游戏文件。
第三方组件声明见 `THIRD-PARTY-NOTICES.md`。
