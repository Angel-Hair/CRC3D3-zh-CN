# 翻译流程

核心原则：**能离线拿到的就不要靠玩**。本作的文本有四个来源，四个都能离线解出；
只有运行时才拼出来的少数文本需要实机收集（见第三节）。

## 一、四个离线来源

| 来源 | 命令 | 内容 |
|---|---|---|
| 数据表 | `python tools\l10n.py csv export` | 商品名、地点、事件、SNS 正文、约会路线等 |
| UI 预制体 | `python tools\l10n.py ui export` | 界面上的静态文字（页签、按钮、说明） |
| 程序集字面量 | `python tools\l10n.py code strings --missing` | 代码里硬编码的菜单、确认框、提示 |
| 剧本系统消息 | `python tools\l10n.py script extract` | 右侧弹窗（`@eval CallSystemMessage('…')`） |

前三个见下文；第四个是 2026-12 补的，单独说明。

命令都不需要游戏路径：脚本按 `--game` → 环境变量 `CRC3D3_GAME_DIR` → 仓库根 `.gamepath` →
`game\` → 同级目录 的顺序解析。先跑 `python tools\l10n.py doctor` 确认环境。

### 剧本系统消息（右侧弹窗）

游戏右下的提示条（自动存档、任务完成、约会完成、相册解锁）不走任何文本入口，
它藏在 `script.arc` 的 `@eval` 表达式里：

```
@eval exp="CallSystemMessage('オートセーブしました。\nコンフィグからタイトルに戻る事ができます。\n…')"
```

`script extract` 早先会把整行 `@` 开头的内容当代码跳过，于是这一整类从来没被提取过
（实测 411 处调用 / 去重 165 条）。现在它单独产出 `sys_` 批次与 `script_system.jsonl`，
参数里的 `\n` 会还原成真实换行——因为游戏里就是三行。
配对后的译文落在 `translations/zh-CN/script_system_*.jsonl`（刻意用 `script_` 前缀，
这样 `terms check` 默认就会查它）。

注意批次的 TSV 是行式格式，条目内的换行会转义成 `\n`；`script pair` 会自动还原，
不需要手工加 `--unescape`。

同一批提取还会把 `@ChoicesSet` 里的装饰分隔行（`-----标题-----`、`〓〓标题〓〓`）单独归类到
`script_separators.jsonl`。它们**会真的显示**成玩法菜单的分隔条，只是内容多为内部代号，
所以不混进对白缺口统计；真要约时间翻，可以用 `l10n.py script batches` 单独切批。

三者都会自动对比现有译文表，只列出缺口，所以更新游戏后重复执行即可得到增量。

**数据表**输出到 `build/gen/csv/`，`csv_pending.tsv` 是待译清单，报告里有逐表统计。
格式与"分块 LZ4 必须拼接"这个坑见 `docs/formats.md`。随机姓名库会被自动排除。

**UI 预制体**输出到 `build/gen/ui3d_text.jsonl`，附带每条文本所在的 GameObject 名，便于判断用途。
这一步依赖 `TypeTreeGeneratorAPI`（`tools/requirements.txt` 已含）：发行版剥掉了
MonoBehaviour 的类型树，必须用游戏自带的 Managed 程序集反向重建，否则一个字都读不出来。

**程序集字面量**只是候选池，里面混着日志、调试串、拼接碎片。先按所在类型过滤
（`CRC.UI.*`、`*Menu*`、`*Panel*`、`*Window*`、`AdvSystem.*` 等），通常从一两千条缩到一两百条。
`build/gen/code_context.tsv` 提供"字面量 ← 类型/方法"的映射。

## 二、界面贴图（不是文本）

画在贴图里的文字走另一条产线，命令都在 `textures` 下：

```
python tools\l10n.py textures manifest                  # 扫游戏资源，生成当前版本清单
python tools\l10n.py textures check --src <交付目录>     # 校验尺寸/命名，列出未交付
python tools\l10n.py textures build --src <交付目录>     # 生成 textures/ui-textures-zh.zip
python tools\l10n.py textures deploy                    # 解到 dist（构建时会自动跑）
```

- 母版是 `textures/ui-textures.zip`（1.3.1 原图），**尺寸基准是 manifest**，不是里面的 `list.tsv`
- 与原图逐像素相同的一律判为「未改动」，不入包；尺寸不符的拒绝打包
- 状态写在 `textures/ui-textures-status.tsv`：shipped / unchanged / pending
- 运行时替换机制、性能与排障见 `docs/ui-textures.md`

## 三、运行时收集（只用于离线拿不到的）

少数文本是运行时拼出来的，离线源里没有。补丁会把所有没命中的原文写进
`dump/untranslated.txt`；启动游戏、走到对应界面即可，**每个面板点开一次就够**——
补丁会分帧增量补扫场上的激活文本（每帧最多 128 个，默认每 10 秒一轮，文本没变的对象直接跳过），
面板关掉了也还在内存里，之后一直会被扫到。

清洗成待译清单：

```
python tools\l10n.py dump analyze <dump文件路径>
```

脚本会依次剔除占位符与调试串、玩家输入的名字（带零宽字符）、打字机中间帧、
以及已进入译文表的条目。

`dump/miss-sites.txt` 记录每条未命中文本是由哪个游戏方法交进来的，用于判断是哪个界面漏了。

## 四、翻译与配对

译文写进 `translations/zh-CN/*.jsonl`，每行一条 `{"original":...,"text":...}`。
按批次分文件（`ui`、`gameplay`、`script_*`、`csv_*`…），加载时按文件名排序、后加载覆盖先加载。

大批量翻译走「写纯译文 → 脚本配对」：把待译项切成一批几百行的 TSV，译者只写目标语言的纯文本
（一行对一行），再由脚本与原文配对并校验。这样译者不必碰 JSON，错行也能被发现。

```
python tools\l10n.py script batches --from <jsonl> --prefix m --size 350   # 切批
python tools\l10n.py script pair <批次号> --raw <译文.txt> --out <输出.jsonl> --unescape
```

`pair` 会检查行数、空行、残留假名、占位符一致性，以及**结构标点失配率**
（行数对得上但整段错位的情况，只靠行数查不出来）。任何一项不过都不会生成 JSONL。

三条硬性要求：

- `original` 与原文逐字一致，**换行必须是真实换行**（dump 里的 `\n` 是转义写法，抄进去要还原）
- 保留占位符（`{0}`、`[HF]`）与富文本标签（`<color=...>`）
- 同一术语与 `translations/GLOSSARY.md` 一致

含 `[HF]` 的行按普通行翻译、占位符原样保留即可，游戏会在显示前替换成人名。

## 五、校验与发布

```
python tools\l10n.py verify          # JSON/重复/假名/占位符/换行
python tools\l10n.py terms check     # 严格术语一致性
python tools\l10n.py charset check   # 新增用字是否已被字体预热覆盖
python tools\l10n.py textures report # 贴图发货包与清单一致
```

通过后：

```
build\build.ps1 -Pack               # 编译 + 部署贴图 + 写 build-info + 打包
```

`charset gen` 会在 `charset check` 报缺字时重新生成预热字符集。

大批量翻译建议用子代理并行，编排经验与质量闸门见 `docs/SUBAGENT-PLAYBOOK.md`。

## 六、角色编辑器

编辑器是**独立程序**，产物、安装包、排障都和本体分开，完整说明见 [`kces.md`](kces.md)。这里只列产线位置。

它不需要开游戏，五步走完：

```
python tools\l10n.py kces import    # 把旧的 Term→中文 表折成 日文→中文（语言表变动后重跑）
python tools\l10n.py kces collect --dump <dump 路径>   # 扫五源、去重、跳过已译
python tools\l10n.py kces sync      --dump <dump 路径>   # 本体已有的译法直接搬，不必重译
python tools\l10n.py kces pair --raw <译好的纯文本>
python tools\l10n.py kces parts     # 只看部件名/说明文本（.menuassets）这一类
```

译文落在 `translations/zh-CN/kces_*.jsonl`，与本体共用 `verify` / `terms check` / `charset check`。
判"已入库"只看 `kces_*.jsonl`——编辑器包单独分发，本体译文里有同一句不算数。

工具只需要编辑器目录，与游戏目录无关：`--kces` → `CRC3D3_KCES_DIR` → `.kcespath` →
`<游戏目录>\kcesplg_crc3d3` → 同级扫描。

**不要用旧做法**：往 `language.aba` 的日语列里写中文（`kces build`）会丢掉日文原文、
每次游戏更新都要重打包游戏文件。那条路只在需要按词条键精确指定译法时才用。

**部件名与说明文本**不走语言表，存在各 `.aba` 里的 `.menuassets`（LZ4BlockArray + MessagePack）。
`kces parts` 离线全量导出，缺口语义见 `kces.md` 第 4 节。

**术语裁决**：编辑器词条与本体高度重叠（服饰、部位、人物称谓），一律以 `translations/GLOSSARY.md` 为准；
官方简中列有已知错译（`腕` 标成"手腕"、`お尻` 标成"臀围"），语义存疑时对照官方英文列。
