# 参与开发

## 环境准备

需要 .NET SDK 9、Python 3.10+；编译时需要本机游戏目录内有 BepInEx 5。

```powershell
pip install -r tools\requirements.txt      # UnityPy、lz4、fontTools、TypeTreeGeneratorAPI
```

## 游戏路径设置

可以直接把游戏放到 `game/` 下，也可以让脚本按
`-GameDir` → `CRC3D3_GAME_DIR` → 仓库根 `.gamepath` → `game\` → 同级目录 的顺序自动查找。
最省事的做法是建一次 `.gamepath`（`build\build.ps1 -GameDir "D:\games\crc3d3" -SaveGameDir`），
之后所有命令都不用带路径；随时用 `python tools\l10n.py doctor` 自检。

角色编辑器是另一个程序，路径单独记在 `.kcespath`（`-KcesDir ... -SaveKcesDir`），
默认会试 `<游戏目录>\kcesplg_crc3d3`。它不放进 `game\` 也能正常构建。

产物在 `dist/`（本体）与 `dist/kces/`（编辑器），可直接覆盖到各自目录测试。

## 文档编写约束

文档的编写/修改注意三个点：

1. 不冗余（不必要的、不经常遇到的、后面遇不到的等等内容不要写）；
2. 文章结构清晰；
3. 可读性（非明确指向代码的问题，不要有太多代码描写）。

## 四类工作

### 一、补译文

**优先走离线，不要靠玩。** 游戏文本有四个来源，全都不用开游戏：

```powershell
python tools\l10n.py csv export        # 数据表：商品/地点/事件/SNS 正文
python tools\l10n.py ui export         # UI 预制体：界面上的静态文字
python tools\l10n.py code strings --missing   # 程序集里的硬编码文案
python tools\l10n.py script extract --only-missing   # 剧本对白 + 右侧弹窗系统消息
```

最后一条同时产出 `sys_` 批次：游戏右下的提示条（自动存档、任务完成、约会完成）
藏在剧本的 `@eval CallSystemMessage('…')` 里，不走任何文本入口，只能从这里拿。

`code strings` 只是候选池，里面混着日志和拼接碎片，先按 `ldstr` 所在的包含类型过滤
（`CRC.UI.*`、`*Menu*`、`*Panel*`、`*Window*`、`AdvSystem.*` 等），通常只剩一两百条。

只有**运行时才拼出来**的少数文本拿不到，靠实机 dump 收集：启动游戏，走到对应界面即可，
未命中的原文会累积到 `dump/untranslated.txt`，用 `l10n.py dump analyze` 清洗成待译清单。

**角色编辑器**的单独产线：

```powershell
python tools\l10n.py kces collect      # 扫描语言表/界面文本/程序集字面量/部件菜单，产出待译清单
python tools\l10n.py kces parts        # 只看部件名与说明文本（.menuassets）
python tools\l10n.py kces pair --raw <译好的纯文本>
```

细节见 [`docs/kces.md`](docs/kces.md)。编辑器词条与本体高度重叠，术语一律以 `GLOSSARY.md` 为准。

翻译产物写进 `translations/zh-CN/*.jsonl`，每行一条：

```
{"original":"閉じる","text":"关闭"}
```

- `original` 与原文逐字一致（换行用真实换行，不要写字面的 `\n`）；
- 保留 `{0}`、`[HF]`、`<color=...>` 这类占位符与标签；
- 同一术语与 `translations/GLOSSARY.md` 一致。

**大批量翻译建议用子代理并行**，经验见 `docs/SUBAGENT-PLAYBOOK.md`。

### 二、收嵌字图

画在贴图里的界面文字走另一条线，细节见 `docs/ui-textures.md`。收到嵌字图后：

```powershell
python tools\l10n.py textures check --src <交付目录>   # 先看尺寸/命名/缺哪些
python tools\l10n.py textures build --src <交付目录>   # 生成发货 zip
python tools\l10n.py textures deploy                   # 解到 dist
```

注意：
- 文件名用清单里的名字；
- **尺寸以 `textures/ui-textures-manifest.tsv` 为准**
  （1.3.1 的 `list.tsv` 可能会过时，别照它拉伸）；
- 与原图逐像素相同的一律视为「未改动」，不入包。

### 三、修插件

两个产物、一个共享层：

| 目录 | 职责 |
|---|---|
| `src/Shared/` | 两个产物共用：译文目录与匹配器、JSONL、归一化、dump、统计、TMP/UGUI 文本钩子、贴图替换 |
| `src/Crc/` | 只属于本体：三个 BepInPlugin（字体/文本/贴图）、KAG 对白、TMP 字体、主循环驱动、宿主 |
| `src/Kces/` | 只属于编辑器：单一插件、legacy 字体替换、语言白名单、驱动 |

共用源码由两个 csproj 各自编进自己的 DLL，不是共享一个程序集——BepInEx 插件要能单独装一个文件就生效。
`src/Shared/` 里的代码不许引用 `src/Crc/` 或 `src/Kces/` 的任何类型，开关统一走 `Services`。

改完跑：

```
dotnet run --project tests\Crc3d3.Tests.csproj -c Release
python -m pytest tests -q
build\build.ps1
```

**注意事项**：

1. `BepInEx.cfg` 的 `HideManagerGameObject` 必须为 `true`
2. 插件 `OnDestroy` 里绝不能调 `UnpatchSelf()`
3. 贴图替换只换纹理、照抄原 Sprite 的 rect/pivot/PPU/border；尺寸对不上宁可不换，不能拉伸
4. 编辑器那份不要建常驻 GameObject，只挂 Harmony 与静态事件

原因与排障见 `docs/architecture.md` 的「两条运行时约束」与 [`docs/kces.md`](docs/kces.md)。

CI 里没有游戏文件，编不了 DLL，所以两个 `dist/` 下的编译产物都**随仓库提交**。
改过 `src/` 必须重新构建并一起提交，`python build/package.py --verify-source` 会分别校验两份源码哈希。

### 四、补文档

`docs/` 下的格式分析、字体机制都来自实际逆向。发现新东西请更新对应文档：

| 文件 | 内容 |
|---|---|
| `architecture.md` | 运行原理：三条链路、钩子、两条运行时约束、失败模式 |
| `formats.md` | `script.arc` / `csv.aba` / `data.unity3d` / `language.aba` 的结构与取舍 |
| `workflow.md` | 文本与贴图两条产线的完整流程 |
| `font.md` | 方框成因与 donor 字体方案 |
| `ui-textures.md` | 界面贴图：清单、校验、运行时替换与性能 |
| `kces.md` | 角色编辑器：与本体差异、语言开关、字体方案、文案产线 |
| `SUBAGENT-PLAYBOOK.md` | 大批量翻译的多级子代理编排经验 |

## 游戏更新后要做什么

官方升级包是**累积**的，装最新一个即可。升级包只替换游戏本体文件，不碰 `BepInEx/`，
所以补丁不用重装，但**译文要按新数据补**：

```powershell
python tools\l10n.py csv export
python tools\l10n.py script extract --only-missing --batch-size 360
python tools\l10n.py ui export
python tools\l10n.py code strings --missing
python tools\l10n.py textures manifest      # 重扫 sprite 名与尺寸
python tools\l10n.py sprites refs --baseline <旧版游戏目录>   # 哪些贴图失去全部引用（弃用）
```

`--only-missing` / `--missing` 会跳过已有译文，只切出增量。

升级后还要确认三件事：

- 钩子点是否还在：`GameMain.Update`、`KagScript.GetText`、
  `AdvSystem.TextAnimation.StartAnimation`、`TMP_Text.set_text`、`Image.OnEnable`、
  `CRC.UI.SNS.SNSUIManager.LineBreakText`。改名了就得改插件。
- 贴图尺寸有没有变：`textures manifest` 重扫后跑 `textures check`，尺寸对不上的图会列出来，需要重新嵌。

**角色编辑器**升级后：

```powershell
python tools\l10n.py kces collect      # 语言表或界面文本有变动会体现为待译条目
```

语言表被整体替换过还要重跑 `kces import`。
编辑器的补丁点见 [`docs/kces.md`](docs/kces.md)。

## 术语规则（重要）

同一个日文词必须始终译成同一个中文词。拿不准时按优先级裁决：

1. 官方英译与官方中文冲突时，**以英译为准确认语义**
2. 官方中文没有冲突但明显机器味时，**以玩家读起来自然为准**
3. 都没有时查 `translations/GLOSSARY.md`；新增术语请同时补进该文件

已被否决的译法不要重新引入。变更已上线的术语需要连带回改同族条目，并在 PR 里说明影响范围。

## 提交前自检

- `python tools\l10n.py verify` 通过
- `python tools\l10n.py terms check` 通过
- `python tools\l10n.py charset check` 通过（新增译文用字已预热）
- `python tools\l10n.py textures report` 通过（发货包与清单一致）
- `python build\package.py --verify-bepinex` 通过（内置 BepInEx 原件、预置 cfg 一致）
- `python build\package.py --verify-source` 通过（DLL 与源码一致）
- 未提交任何游戏文件、字体、提取资源（`.gitignore` 已覆盖，但请勿强推）
- 新增术语已写入术语表

## 目录约定

译文按批次分文件（`ui`、`settings`、`gameplay`、`script_*`…），加载时按文件名排序、后加载覆盖先加载。
需要覆盖某条译文时，新建一个排序更靠后的文件即可，不要直接改历史文件。
