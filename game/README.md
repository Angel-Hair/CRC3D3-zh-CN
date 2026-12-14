# 把游戏放在这里（可选）

本目录**不包含游戏文件**。游戏放在这里能被自动找到，但**不是必须的**——
`tools/` 和 `build/` 会按下面的顺序解析游戏目录：

1. `--game DIR` / `build\build.ps1 -GameDir DIR`
2. 环境变量 `CRC3D3_GAME_DIR`
3. 仓库根 `.gamepath`（一行绝对路径，不入库）
4. `<repo>/game`（本目录，且要真的有 `CRC 3D 3.exe`）
5. 仓库同级目录里含 `CRC 3D 3.exe` 的那个

最省事的做法（游戏放在任意位置都行）：

```powershell
build\build.ps1 -GameDir "D:\games\crc3d3" -SaveGameDir   # 写入 .gamepath
python tools\l10n.py doctor                               # 自检
```

## 如果确实要复制进来

把游戏根目录里这几样复制进来即可：

```
game/
├─ CRC 3D 3.exe
├─ CRC 3D 3_Data/          （至少要 Managed/ 才能编译）
├─ BepInEx/                （编译所需的 BepInEx 5，含 core/；发行包已内置）
├─ kcesplg_crc3d3          （游戏指向的角色编辑器）
└─ ...
```

体积大的资源（`GameData/voice.arc`、`bg.aba`、`motion.aba`）**编译时用不到，可以不复制**。
只有需要完整跑一次游戏做验证时才需要全套。

## 最小集

只编译插件的话，`CRC 3D 3_Data/Managed/` 和 `BepInEx/core/` 就够（约 100 MB），
`build\build.ps1` 能直接出 DLL。要装进游戏实测，再准备完整目录，构建后把 `dist/` 覆盖过去。

## 注意

本目录下的所有内容都被 `.gitignore` 排除（除了这个说明），
**不会进入 git 仓库**，也不会随 Issue/PR 提交。请放心放置。
