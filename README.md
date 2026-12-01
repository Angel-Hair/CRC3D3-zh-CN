# CRC 3D 3 简体中文汉化

《カスタムロマンスシティ3D3 / Custom Romance City 3D3》的简体中文补丁。
以 BepInEx 插件形式运行，**不修改游戏任何原始文件**，删掉即还原。

## 适配版本

| 项 | 版本 |
|---|---|
| 游戏 | CRC 3D 3（1.2.2） |
| BepInEx | 5.4.23.2 起（更新的 5.4.x 均可） |
| 本补丁 | 0.2.0 |

官方升级包是累积的，装最新一个即可。游戏更新后若出现功能异常，请先确认版本再提 Issue。

## 覆盖范围

| 层 | 状态 | 说明 |
|---|---|---|
| 字体（方框） | 已完成 | 注入游戏内嵌 Noto Sans CJK JP，预烘焙 4,892 字，`missing=0` |
| 剧情对白 | 已完成 | 6 万余条；打字机逐字显示也是中文，含 `[HF]` 的行由游戏填入人名 |
| 界面文本 | 已完成 | 按钮、菜单、设置、提示、弹窗 |
| 数据表文案 | 已完成 | 商品名、地点、事件、SNS 正文、约会路线等 4,458 条 |
| 角色编辑器 | 部分 | 语言表 6,867 条中译了 4,175 条，剩余为服饰长说明；编辑器需单独安装插件 |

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
      └─ translations/zh-CN/*.jsonl
```

包内的 `install.ps1` 会自动完成这一步，并顺手打开 BepInEx 的 `HideManagerGameObject`
（**这个开关必须开**，否则界面只在标题画面是中文，原因见 `docs/architecture.md`）。

**第三步：启动游戏**

首次运行会在 `BepInEx/config/` 生成配置，默认即可用。
不想汉化剧情时，把 `crc3d3.zhtranslate.cfg` 的 `TranslateScriptDialogue` 改为 `false`。

## 确认是否生效

看 `BepInEx/LogOutput.log`，出现这几行说明成功：

```
[Info   :CRC3D3 Chinese Font Patch] font patch active (ReadFontAssetDefinition).
[Info   :CRC3D3 Chinese Text Replace] catalog 68614 keys / 133 files ...
[Info   :CRC3D3 Chinese Text Replace] TMP hooks installed: 19
[Info   :CRC3D3 Chinese Text Replace] KAG hook installed: KagScript.GetText
[Info   :CRC3D3 Chinese Text Replace] periodic driver installed: 2 point(s)
```

`font patch active` 决定中文是否出方框，`KAG hook installed` 决定剧情是否变中文。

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

**角色编辑器没有完全汉化**
编辑器是独立进程，需要在其目录下另装一份 BepInEx 与插件，见 `docs/workflow.md`。

## 目录说明

| 目录 | 内容 |
|---|---|
| `src/` | 插件源码（分层：Plugin / Core / Fonts / Hooks） |
| `translations/` | 译文与术语表 |
| `tools/` | 统一 CLI（`l10n.py`）与 IL 查看器 |
| `docs/` | 技术文档 |
| `dist/` | 安装脚本与编译产物（DLL 入库，CI 无游戏编不了） |
| `build/` | 构建与打包脚本 |
| `game/` | 游戏本体放置位置，**不入库** |

## 自行构建

需要 .NET SDK 9、Python 3.10+。把游戏放到 `game/`（或用参数指定路径）：

```
build\build.ps1 -GameDir "D:\games\crc3d3"
build\build.ps1 -Pack          # 额外生成 crc3d3-zh-0.2.0.zip
```

产物在 `dist/`，可直接覆盖到游戏根目录测试。改了 `src/` 必须重新构建并提交 `dist/` 里的 DLL，
否则 `python build/package.py --verify-source` 会报错。

## 参与

译文、术语、文档都欢迎。请先读 `CONTRIBUTING.md`，尤其是术语裁决规则——不加约定的译文会被退回。

## 许可

代码与文档以 MIT 发布，详见 `LICENSE`。游戏本体及相关资源的权利归 KISS 所有，
本仓库不包含任何游戏文件。第三方组件声明见 `THIRD-PARTY-NOTICES.md`。
