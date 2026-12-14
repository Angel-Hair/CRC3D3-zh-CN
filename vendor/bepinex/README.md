# 内置 BepInEx

发行包内置的 BepInEx 运行时原件。`build/package.py` 会校验这里的哈希与文件清单，
再把运行时白名单文件与预置配置放进两个发行包。

- 上游：<https://github.com/BepInEx/BepInEx/releases/tag/v5.4.23.6>（`BepInEx_win_x64_5.4.23.6.zip`）
- 官方原件 SHA256：`6c57a714a892efb4e9e1fef63d608a3391f30ec984031c465404e4ee381a0755`
- 预置配置 `BepInEx.cfg`：由 5.4.23.6 首次运行生成完整默认值，仅把 `[Chainloader] HideManagerGameObject` 改为 `true`
- 许可声明与全文：仓库根 `THIRD-PARTY-NOTICES.md`

升级 BepInEx 时：

1. 新建 `vendor/bepinex/<新版本>/`，放官方 win_x64 zip；
2. 用新版本首次运行生成默认 `BepInEx.cfg`，只把 `HideManagerGameObject` 改为 `true`，存进同目录；
3. 更新 `build/package.py` 的 `BEPINEX`（版本、路径、SHA256、文件清单）；
4. 同步更新 `THIRD-PARTY-NOTICES.md` 的版本与许可声明（重点核对 Doorstop 是否仍为 LGPL-2.1）；
5. 跑 `python build/package.py --verify-bepinex`、测试并重新打包。
