# 把游戏放在这里

本目录**不包含游戏文件**，需要自己提供。

## 需要放什么

把游戏根目录里这几样复制进来即可：

```
game/
├─ CRC 3D 3.exe
├─ CRC 3D 3_Data/          （至少要 Managed/ 才能编译）
├─ BepInEx/                （已装好的 BepInEx 5，含 core/）
├─ kcesplg_crc3d3          （游戏指向的角色编辑器）
└─ ...
```

体积大的资源（`GameData/voice.arc`、`bg.aba`、`motion.aba`）**编译时用不到，可以不复制**。
只有需要完整跑一次游戏做验证时才需要全套。

## 三种用法

**1. 只编译插件（最小）**

只需要 `CRC 3D 3_Data/Managed/` 和 `BepInEx/core/`，约 100 MB。`build/build.ps1` 就能出 DLL。

**2. 顺便装到游戏里测试**

需要完整的游戏目录。构建后把 `dist/` 覆盖到游戏根目录。

**3. 完全不复制**

用参数直接指向已有的游戏安装：

```
build\build.ps1 -GameDir "D:\games\crc3d3"
```

这条命令不需要本目录存在任何游戏文件，是最省事的做法。

## 注意

本目录下的所有内容都被 `.gitignore` 排除（除了这个说明），
**不会进入 git 仓库**，也不会随 Issue/PR 提交。请放心放置。
