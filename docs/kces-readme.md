# CRC3D3 角色编辑器 简体中文补丁

《カスタムロマンスシティ3D3》附带的角色编辑器 **CR EditSystem（KCES2）** 的简体中文补丁。

## 适配版本

| 项 | 版本 |
|---|---|
| 编辑器 | 1.4.0 更新后的 `CR EditSystem.exe`（版本号 13605） |
| BepInEx | 5.4.x（Mono x64） |

## 安装

**第一步：装 BepInEx 5**

下载 `BepInEx_win_x64_5.4.x`，解压到**编辑器目录**（与 `CR EditSystem.exe` 同级），启动一次编辑器，确认出现 `BepInEx` 文件夹。

**第二步：放入本补丁**

把发行包解压到任意位置，在解压出来的目录里打开 PowerShell：

```
.\install.ps1 -KcesDir "你的编辑器目录"
```

编辑器目录就是含 `CR EditSystem.exe` 的那一层，通常叫 `kcesplg_crc3d3`。省略 `-KcesDir` 时会自动在当前目录和上一级查找。

装完应是这样：

```
CR EditSystem.exe
BepInEx/
└─ plugins/
   └─ Crc3d3KcesZh/
      ├─ Crc3d3KcesZh.dll
      ├─ build-info.json
      └─ translations/zh-CN/*.jsonl
```

## 切到中文

补丁会把「简体中文」加进编辑器的语言列表。启动后进 **配置 → 系统语言**，选「简体中文」即可。只想装一次的话，可以在 `BepInEx/config/crc3d3.kces.zh.cfg` 里把 `Language/ForceOnStartup` 改成 `true`，之后每次启动自动切换。

> 编辑器本来就带简体中文语言列（官方已填几百条），只是被游戏内的可选语言白名单挡住了。补丁把这个白名单放开，用官方那一列，不覆盖日语原文——想切回日语随时可以切。

## 确认是否生效

看 `BepInEx/LogOutput.log`，出现这几行说明成功：

```
[Info   :CRC3D3 KCES Chinese Patch] font active: ...
[Info   :CRC3D3 KCES Chinese Patch] language: 中文选项已打开
[Info   :CRC3D3 KCES Chinese Patch] TMP/UGUI hooks installed: N
[Info   :CRC3D3 KCES Chinese Patch] driver: 驱动点 2 个
```

`font active` 决定中文是否显示方框，`中文选项已打开` 决定能否选到简体中文。

## 卸载

删除 `BepInEx/plugins/Crc3d3KcesZh/` 即可。编辑器原文件从未被改动。
