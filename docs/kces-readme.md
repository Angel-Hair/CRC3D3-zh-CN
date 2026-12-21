# CRC3D3 角色编辑器 简体中文补丁

《カスタムロマンスシティ3D3》附带的角色编辑器 **CR EditSystem（KCES2）** 的简体中文补丁。

## 适配版本

| 项 | 版本 |
|---|---|
| 编辑器 | 版本号：13605（1.4.0 更新后的） |
| BepInEx | 5.4.23.6（发行包已内置，无需另装） |

## 安装

解压到**编辑器目录**（与 `CR EditSystem.exe` 同级，通常叫 `kcesplg_crc3d3`），如提示覆盖确认即可。

注意：本包会更新 BepInEx 核心，并用随包的 `BepInEx/config/BepInEx.cfg` 覆盖原配置（预置项已开启），**所以如果你之前对 BepInEx 全局设置有过修改会被重置**。

装完应是这样：

```
CR EditSystem.exe
winhttp.dll
doorstop_config.ini
.doorstop_version
BepInEx/
├─ core/
├─ config/
│  └─ BepInEx.cfg
└─ plugins/
   └─ Crc3d3KcesZh/
      ├─ Crc3d3KcesZh.dll
      ├─ build-info.json
      └─ translations/zh-CN/*.jsonl
```

补丁会把「简体中文」加进编辑器的语言列表。启动后角色编辑器应该会自动识别系统语音并应用。

> 编辑器本来就带简体中文语言列（官方已填几百条），只是被游戏内的可选语言白名单挡住了，补丁把这个白名单放开。

## 常见问题

**从游戏内打开角色编辑器是日文，但单独启动是中文**

游戏进程会把 Unity Doorstop 的 `DOORSTOP_DISABLE=TRUE` 传给子进程，使从游戏内启动的编辑器
跳过 BepInEx 注入。发行包里的 `doorstop_config.ini` 已预置 `ignore_disable_switch = true`；
如果该值被其它 BepInEx 安装或工具覆盖，请改回 `true` 并重启编辑器。

## 卸载

删除 `BepInEx/plugins/Crc3d3KcesZh/` 即可卸载补丁，编辑器原文件从未被改动。
如果该目录下的 BepInEx 只用于本补丁、没有其它插件，可一并删除 `BepInEx/`、`winhttp.dll`、
`doorstop_config.ini`、`.doorstop_version`。
