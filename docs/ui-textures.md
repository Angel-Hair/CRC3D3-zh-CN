# 界面贴图汉化

> 适用于 0.3.5 起的 `SpritePlugin`。文本链路见 `docs/architecture.md`，贴图清单与交付见下文。

## 1. 现状

游戏里有一部分界面文案画在 PNG 里，不走文本系统，只能换图。

| 项 | 数量 |
|---|---|
| 真实目标（去重后） | 477 |
| 已嵌字并随补丁发布 | 196 |
| 待嵌字 | 107（romsys / start / shop / status / shot / sns） |
| 英文或 LOGO，无需处理 | 174 |

补丁按 sprite 名替换，文件名即 sprite 名。剩余图到货后走一遍 `textures build` 即可，不需要改代码。

## 2. 资源

| 路径 | 内容 |
|---|---|
| `textures/ui-textures.zip` | 1.3.1 导出的 500 张原图，嵌字母版 |
| `textures/ui-textures-manifest.tsv` | 1.3.7 的 sprite 名与尺寸（477 行），尺寸基准 |
| `textures/ui-textures-status.tsv` | 每张的状态：shipped / unchanged / pending |
| `textures/ui-textures-zh.zip` | 实际发布的嵌字图（当前 196 张） |
| `dist/.../Crc3d3ChineseFont/textures/` | 构建时从发货包解出，随发行包分发 |

`.gitignore` 忽略 `dist/**/textures/`：196 张 PNG 只以 zip 形式入库，构建时再展开。

**尺寸基准是 manifest，不是 zip 里的 `list.tsv`**。1.3.7 改过 30 张图的 sprite 矩形
（内容没缩放，加了透明内边距），照旧清单拉伸会把字压扁。

## 3. 工具

```
python tools/l10n.py textures manifest               # 扫描游戏资源，重生成 manifest
python tools/l10n.py textures check --src <目录>      # 校验交付：尺寸、命名、缺哪些
python tools/l10n.py textures build --src <目录>      # 生成发货 zip 与状态表
python tools/l10n.py textures deploy                 # 发货 zip -> dist
python tools/l10n.py textures report                 # 覆盖率与一致性（CI 跑这个）
```

判定规则：

- 文件名先做归一化：空格→下划线、`gacha_*`↔`capsuletoy_*`、去掉结尾 `_数字`
- 尺寸必须与 manifest 一致，不一致拒绝打包并列出
- 与 1.3.1 原图逐像素相同 → 记为 unchanged，不入包（既没收益，又可能覆盖 1.3.7 改过的同尺寸美术）
- 其余进 shipped

## 4. 运行时行为

**只换像素，不动几何**：新 Sprite 的 rect / pivot / pixelsPerUnit / border 全部照抄原 Sprite，
纹理尺寸与 sprite 矩形不一致时跳过并告警。因此 RectTransform、九宫格、等比缩放都不受影响。

钩子（Harmony ID `crc3d3.uisprites`）：

| 位置 | 覆盖场景 |
|---|---|
| `Image.OnEnable` | 预制体实例化（主路径，不走 setter） |
| `Image.set_sprite` | 代码赋值 |
| `Image.set_overrideSprite` | 按钮高亮/按下态 |
| `Image.OnDidApplyAnimationProperties` | Animation 改 sprite |

默认**不做**周期全量扫描：实测扫一次 40 ms 以上，而 `Image.OnEnable` 已覆盖预制体。
`crc3d3.uisprites.cfg` 的 `SweepInterval` 默认 0，只作排障开关。

**预加载**：启动时只解码最长边 ≤512 的小图（默认 179 张 / 7.5 MB / 8 MB 上限），
整屏大图按需加载。预加载是同步的，发生在插件 `Awake`；实测单张最大 2.8 ms，
整体在启动阶段几十毫秒，换掉后续每次开界面的解码停顿。

失败的图（解码失败、尺寸不符）只告警一次，保持原图，不影响其它功能。

## 5. 排障

| 现象 | 看什么 |
|---|---|
| 贴图仍日文 | 日志有无 `sprite patch active`；`ui-textures-status.tsv` 里该图是否 shipped |
| 贴图位置/大小不对 | 日志的 `sprite size mismatch`；对照 manifest 重嵌 |
| 某界面首次打开卡顿 | 整屏大图解码，属一次性；可调 `PreloadMaxPixels` |
| 不知道游戏里 sprite 叫什么 | 打开 `Debug/DumpSpriteNames`，跑一遍后看 `dump/sprite-names.txt` |

`dump/stats.json` 里与贴图相关的字段：`spriteFiles`、`spriteHits`、`spriteMisses`（未命中，
含非目标 sprite）、`spriteSizeSkips`、`spriteBytes`、`spritePreloaded`、`spriteLoadMsMax`、`spriteSweepMsMax`。

## 6. 游戏更新后

1. `textures manifest` 重扫；
2. 看 `textures status` 相关报告里尺寸变化的图，需要重新嵌；
3. `textures check --src <已有交付目录>`，尺寸不符会列出来；
4. 重跑 `textures build` 与 `build\build.ps1 -Pack`。

sprite 改名或新增时，manifest 会跟着变；插件侧的别名规则只兜 `gacha→capsuletoy` 与 `_数字` 后缀，
其余情况以 manifest 为准。
