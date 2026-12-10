# CRC3D3 简体中文汉化

《カスタムロマンスシティ3D3 / Custom Romance City 3D3》的简体中文补丁。

## 适配版本

| 项 | 版本 | 相关 |
|---|---|---|
| 游戏 | CRC3D3（1.3.7） | [游戏更新补丁地址](https://crc3d3.jp/update/) |
| BepInEx | 5.4.23.2 起（更新的 5.4.x 均可） | [BepInEx Releases](https://github.com/BepInEx/BepInEx/releases) |

## 汉化覆盖范围

| 层 | 状态 | 说明 |
|---|---|---|
| 剧情对白 | 完成 | 去重 70,333 条，可显示文本已全部汉化（另剩 279 条玩法菜单装饰分隔行未译） |
| 系统消息 | 完成 | 右下角弹窗（任务/约会完成/相册解锁/食谱获得/教程条目）164 条，0.3 起新增 |
| 界面文本 | 完成 | 预制体静态文字与程序集硬编码文案已覆盖 |
| 界面贴图 | **进行中** | 烘焙在贴图里的文字：477 张目标中 196 张已嵌字并运行时替换，107 张等投稿，174 张英文/LOGO 无需处理 |
| 数据表文案 | 完成 | 商品名、地点、事件、SNS 正文、约会路线等 4,571 条 |
| 角色编辑器 | **尚在开发中** | 语言表 6,867 条中译了 4,175 条，剩余为服饰长说明 |

## 界面贴图（进行中，仍需嵌字）

游戏里有相当一部分界面文案**画在贴图里**，不走文本系统——按钮、页签、小标题这些，只能改图。插件 0.4 起支持运行时替换：把同名 PNG 放进 `BepInEx/plugins/Crc3d3ChineseFont/textures/`，游戏里对应的 Image 就会换成它。

目前还差 **107 张**（romsys / shop / status / start / shot / sns 几类）。要帮忙嵌字的话：

- 用 `textures/ui-textures.zip` 里的原图（1.3.1）当底稿，**尺寸以 `textures/ui-textures-manifest.tsv` 为准**——1.3.7 改过一批 sprite 的尺寸，照旧 `list.tsv` 拉伸会变形
- 保留 alpha 与原有的描边/发光/渐变；文件名用清单里的名字
- 改好的图打包提 Issue，或 PR 到本仓库；`textures/ui-textures-status.tsv` 里能看到每张的状态

维护侧的命令：

```
python tools\l10n.py textures check --src <交付目录>    # 校验尺寸 / 命名 / 缺哪些
python tools\l10n.py textures build --src <交付目录>    # 生成 textures/ui-textures-zh.zip
python tools\l10n.py textures report                    # 覆盖率与发货包一致性（CI 也跑）
```

## 安装

**第一步：装 BepInEx 5**

从 [BepInEx Releases](https://github.com/BepInEx/BepInEx/releases) 下载 `BepInEx_win_x64_5.4.x`，
解压到游戏根目录（与 `CRC 3D 3.exe` 同级）。启动游戏一次，确认根目录出现 `BepInEx` 文件夹。

**第二步：放入本补丁**

把发行包解压到游戏根目录合并。完成后应是这样：

```
CRC 3D 3.exe
BepInEx/
└─ plugins/
   └─ Crc3d3ChineseFont/
      ├─ Crc3d3ChineseFont.dll
      ├─ crc3d3.charset.txt
      ├─ build-info.json
      ├─ translations/zh-CN/*.jsonl
      └─ textures/*.png
```

**第三步：必要配置（必须）**

把 `BepInEx/config/BepInEx.cfg` 里的 `HideManagerGameObject` 改成 `true`

以下两种方式任选其一：

- **自动**：在游戏根目录打开 PowerShell，运行 `.\install.ps1`
  （它会检测游戏目录、设置该项、并复制插件与译文。右键"使用 PowerShell 运行"可能被执行策略拦截，建议在 PowerShell 窗口里执行）
- **手动**：打开 `BepInEx/config/BepInEx.cfg`，找到 `[Chainloader]` 段下的
  `HideManagerGameObject`，改为 `HideManagerGameObject = true`


## 确认是否生效

看 `BepInEx/LogOutput.log`，出现这几行说明成功：

```
[Info   :CRC3D3 Chinese Font Patch] font patch active (ReadFontAssetDefinition).
[Info   :CRC3D3 Chinese Text Replace] catalog 76026 keys / 164 files ...
[Info   :CRC3D3 Chinese Text Replace] TMP hooks installed: 19
[Info   :CRC3D3 Chinese Text Replace] KAG hook installed: KagScript.GetText
[Info   :CRC3D3 Chinese Text Replace] periodic driver installed: 2 point(s)
[Info   :CRC3D3 Chinese UI Sprites] sprite patch active: 196 file(s) in textures
[Info   :CRC3D3 Chinese UI Sprites] sprite preload done: 179 file(s), 7.5 MB, 87 ms
[Info   :CRC3D3 Chinese UI Sprites] sprite hooks installed: 4
```

`font patch active` 决定中文是否出方框，`KAG hook installed` 决定剧情是否变中文，
`sprite patch active` 决定画在贴图里的界面文字是否变成中文。

## 卸载

删除 `BepInEx/plugins/Crc3d3ChineseFont/` 即可，游戏原始文件未被改动。

## 常见问题

**中文仍显示方框**
字体补丁没生效。确认 DLL 在 `plugins` 下，日志里有 `font patch active` 与 `prewarm missing=0`。

**界面是中文，但某一类界面一直是日文**
先确认 `BepInEx/config/BepInEx.cfg` 里 `HideManagerGameObject = true`。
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

**角色编辑器没有完全汉化**
角色编辑器汉化仍在开发中

## 目录说明

| 目录 | 内容 |
|---|---|
| `src/` | 插件源码（分层：Plugin / Core / Fonts / Hooks / Sprites） |
| `translations/` | 译文与术语表 |
| `tools/` | 统一 CLI（`l10n.py`）与 IL 查看器 |
| `textures/` | 界面贴图：协作母版、1.3.7 清单、状态表、发货包 |
| `docs/` | 技术文档 |
| `dist/` | 安装脚本与编译产物（DLL 入库，CI 无游戏编不了） |
| `build/` | 构建与打包脚本 |
| `game/` | 可选：游戏放在这里可被自动找到 |

## 自行构建

需要 .NET SDK 9、Python 3.10+。

```
build\build.ps1                                          # 自动查找游戏目录
build\build.ps1 -GameDir "D:\games\crc3d3"               # 指定
build\build.ps1 -GameDir "D:\games\crc3d3" -SaveGameDir  # 指定并记住（写仓库根 .gamepath）
build\build.ps1 -Pack                                    # 额外生成 crc3d3-zh-<version>.zip
```

- 游戏路径查找顺序：`-GameDir` → 环境变量 `CRC3D3_GAME_DIR` → 仓库根 `.gamepath` → `game\` → 同级目录。
- `python tools\l10n.py doctor` 可随时自检游戏目录与依赖。
- 产物在 `dist/`，可直接覆盖到游戏根目录测试。改了 `src/` 必须重新构建并提交 `dist/` 里的 DLL。
- 构建会调用 `textures deploy`，把 `textures/ui-textures-zh.zip` 解到 `dist/` 的插件目录；换一批嵌字图后重跑即可。
- 中间产物占用变大时用 `build\clean.ps1` 清理（默认只清发行暂存，`-Gen` 连提取结果一起删）。

## 参与

译文、术语、文档都欢迎。请先读 `CONTRIBUTING.md`，尤其是术语裁决规则——不加约定的译文会被退回。

## 许可

代码与文档以 MIT 发布，详见 `LICENSE`。游戏本体及相关资源的权利归 KISS 所有。

仓库内的游戏资源只有 `textures/` 下两组界面贴图：`ui-textures.zip`（1.3.1 原图，嵌字母版）与
`ui-textures-zh.zip`（已嵌字的替换图）。它们不走文本系统，只能改图，放在这里仅用于汉化协作，
请勿用于其它用途或单独再分发。除此之外不含任何游戏文件。
第三方组件声明见 `THIRD-PARTY-NOTICES.md`。
