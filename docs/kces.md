# 角色编辑器汉化

> 编辑器是独立程序，产物、安装包、排障都和本体分开。文本链路见 [`architecture.md`](architecture.md)，
> 本体那份的流程见 [`workflow.md`](workflow.md)。

## 1. 它和本体是什么关系

《CRC 3D 3》附带的角色编辑器（CR EditSystem，KISS 内部代号 KCES2）是**另一个 Unity 程序**，
装在自己的目录（通常叫 `kcesplg_crc3d3`）里，也可以完全脱离游戏目录单独安装。

| 维度 | 本体 CRC 3D 3 | 角色编辑器 |
|---|---|---|
| 进程 | 独立 | 独立 |
| Unity / 后端 | 2022.3 / Mono | 相同 |
| 文字渲染 | TextMeshPro | **UGUI Text + legacy Font** |
| 本地化 | 自研剧本 + 硬编码 | **I2 Localization**（`language.aba`） |
| 资源形态 | `data.unity3d` | 经典 `resources.assets` / `level*` |
| 剧情对白 | `script.arc` 七万条 | 只有姿势标签，无对白 |
| 画在图里的界面文字 | 477 张 | 基本没有 |

三条差异决定了产物必须分开：字体机制不同、多一层 I2、资源入口不同。
两边唯一共享的是**译文表与术语表**——同一件衣服在两个程序里译法必须一致。

## 2. 语言：用官方简中列，不涂日文列

`language.aba` 里 I2 定义了四种语言，**简体中文列一直存在**，官方还填了几百条：

```
Japanese / English / Chinese (Simplified) / Chinese (Traditional)
```

挡住它的是一处硬编码：游戏用 `Product.supportedSystemLanguageCode` 决定可选语言，
这个列表只有 `ja` 和 `en`。配置界面的语言下拉照它填充，设置语言时也照它校验，
于是中文语言码会被改回 `ja`。

补丁只做两件事：让那个列表多一项 `zh-CN`，让下拉框能显示「简体中文」。

**为什么不沿用旧的「把中文写进日语列」**：那是绕过白名单的权宜做法，代价是丢掉日文原文，
而且每次游戏更新语言表都要重打包 385 KB 的游戏文件。改用官方简中列之后，游戏文件一个字节都不动，
想切回日语随时能切。

### 未翻译的条目会显示什么

I2 的缺译策略是 `Fallback`，回退顺序是：同语系（`zh-TW`）→ 其余语言（`ja` → `en`）。
所以没译到的条目**显示原文日文**，不会空白、不会露出词条键名。这也是可以放心把译文做成增量的原因。

## 3. 运行时结构

一个插件（`Crc3d3KcesZh.dll`），四个子系统，共用一个配置文件 `crc3d3.kces.zh.cfg`：

| 子系统 | 作用 | 关闭的后果 |
|---|---|---|
| 字体 | 把界面字体换成系统里的中文动态字体 | 简体字显示成方框 |
| 文本 | 按日文原文查译文表并替换 | 界面保持日文 |
| 语言 | 打开简体中文选项 | 语言列表里没有中文 |
| 驱动 | 启动与切场景后补扫、定期落盘统计 | 后半程界面不再刷新 |

**字体为什么不能用本体那套**：本体是 TextMeshPro，靠注入一个自带图集的 donor 字体挂到回落表；
编辑器的 legacy Font 没有回落表机制，字形只来自字体自身，所以只能整个换成一个「日文优先、
中文兜底」的系统字体栈。代价是观感与原版不同——原版用的商用日文字体，用户机器上不会装着它，
无法复现。

**驱动点为什么不建 GameObject**：本体那边 BepInEx 挂的插件对象会被切场景销毁，所以补扫要挂到
游戏自己的每帧方法上，还要补建宿主对象。编辑器这份干脆不建任何对象，只挂 Harmony 与静态事件，
界面重刷不依赖任何会被销毁的实例。

## 4. 文案从哪来

六个来源，前五个离线可拿，第六个只能实机跑：

| 来源 | 内容 |
|---|---|
| I2 语言表 | 分类、按钮、说明、服饰名称与描述（量最大） |
| UI 组件序列化的日文 | 弹窗标题、提示、下拉框选项 |
| 组件引用的缺词条标签 | 页签/配置项：组件按 Term 取文案，但该词条不在语言表里，I2 回落显示键尾日文 |
| 程序集字面量 | 配置界面的错误提示等硬编码文案 |
| 部件菜单 `.menuassets` | 下拉列表与底部条显示的部件名、说明栏文本（见下节） |
| 运行期 dump | 上面五处都没有的运行时拼接文本（标签名带快捷键后缀等） |

```
python tools\l10n.py kces collect --dump <编辑器目录>/BepInEx/plugins/Crc3d3KcesZh/dump/untranslated.txt
python tools\l10n.py kces sync   --dump <同一个文件>   # 本体已有的译法直接搬过来
python tools\l10n.py kces pair --raw <译好的纯文本>     # 剩下真正要新翻的
python tools\l10n.py kces parts  [--jsonl gaps.jsonl]  # 只看部件名/说明这一类
```

**判"已入库"只看随包发走的 `kces_*.jsonl`。** 本体译文里有同一句不算数——两个包各自独立分发，
编辑器包里没有就是没有。早期按全量译文判断，结果一批界面标签在编辑器里永远是日文。

**语言表里所有带日文的词条都要收，不能只收"没填中文"的。** 日文模式下 I2 一律回日文原文，
官方填过中文的词条（`ブラ`→胸罩）同样会露出日文；这类词条的官方中文可以直接当译文用，
`kces sync` 会优先取它，不必重翻。

`kces sync` 把本体已有译法按需复制一份到 `kces_shared.jsonl`。两个程序语境不同的词登记在
`translations/kces_overrides.tsv`，sync 时优先采用——例如 `なし` 在本体里是水果"梨"，
在编辑器里是"无"。

### 缺词条的页签（I2 回落）

有一部分标签不是从语言表取值的：组件上存的是 **Term 键**，而这个键在 `language.aba` 里
并不存在。本作的 Term 命名是 `路径/名字_日文`，缺词条时界面显示键尾那段日文：

```
SceneEditCategory/EditCategory/HeadSub_頭カスタム   →  显示「頭カスタム」
System/SystemConfig/スクリーンモード                 →  显示「スクリーンモード」
```

实测 214 个被引用的 Term 键里有 144 个不在语言表，可倒推出 114 条显示串；其中 102 条
与已有译文重名，真正的新条目只有 12 条（`頭カスタム`、`顔タイプ`、`警告画面` 等），
落在 `translations/zh-CN/kces_ui_terms.jsonl`。

这条来源的实现是 `_term_fallbacks()`：扫 `.assets` 里所有 `*Term` 字段，缺词条的按键尾
倒推显示串。**回落规则是推断出来的**（实机对照：分类页签显示的正是键尾），若某天 KISS
改了回落方式，表现为「这类标签又变回日文」，用 dump 补即可。

### 部件名：`.menuassets`（离线可全量提取）

服饰名有两个来源，现在两个都能离线拿：

| 来源 | 覆盖 | 说明 |
|---|---|---|
| I2 词条 `{分类}/{部件ID}_\|name` | 大部分 | 语言表里本来就有，随语言表一起导出 |
| 各 `.aba` 里的 `.menuassets` | 剩余全部 | 下拉列表与底部条的唯一来源，`kces parts` 全量导出 |

**格式**：`.menuassets` 是 MessagePack-CSharp 的 **LZ4BlockArray + indexed array**：

```
LZ4BlockArray = fixarray(N+1)[ ext8(type=98, 各块解压字节数), bin, … ]   # 单块是 ext99，未压缩则直接是普通数组
解压串联后   = [ fileName, [Menu, …] ]
Menu         = indexed array，宽度 21/22/26/27/28/30/31/32，槽位不随宽度位移
               [4] itemName（显示名） [6] infoText（说明） [13] categoryText（分类枚举名）
```

实现见 `tools/l10n_lib/menuassets.py`，槽位语义与线格式依据 MeidoSerialization 的
`service/KCES/menuassets.go` 与 `serialization/KCES/msgpack/msgpack.go`。

**这里踩过一次的坑**：把 TextAsset 的 `m_Script` 当 str 再 `encode('utf-8', 'replace')`，
LZ4 块里所有非 UTF-8 字节都会被替换成 `?`，文件头 `9a c7 1b 62` 变成 `3f 3f 1b 62`，
于是整份数据看起来像"明文与二进制混排、切不出条目"，一度误判成"只能实机 dump"。
正确做法是 `encode('utf-8', 'surrogateescape')` 原样往返（`menuassets.normalize_bytes()`）。

**实测规模**（293 个 `.aba`，其中只有 13 个真的带菜单）：3,689 个 Menu、1,953 个部件名、
1,093 条说明文本，**已全部入库**（`translations/zh-CN/kces_parts_*.jsonl`）。规模按
`categoryText` 分组（`null_mpn` 颜色/素体、`set_mywear`、`skirt`、`underwear` 等十几组），
翻译时先用一份词根表统一术语——见 `translations/GLOSSARY.md` §5.1。

**译文按日文原文匹配，不按词条键匹配。** 原因是运行期拿到的是「已翻译成某种语言之后的字符串」，
词条键在那一刻已经不在手里了。代价是同一句日文对应多个不同译法时无法区分（实测没有出现）。

需要逐条精确回填的场合（例如将来真出现同文异义），`kces export` / `kces build` / `kces verify`
这条路仍然可用：它直接改写 `language.aba` 的一列，能按词条键精确指定译法。

工具只需要编辑器目录，与游戏目录无关：

```
python tools\l10n.py doctor                # 自检会分别报告游戏目录与编辑器目录
```

目录解析顺序是 `--kces` → 环境变量 `CRC3D3_KCES_DIR` → 仓库根 `.kcespath` →
`<游戏目录>/kcesplg_crc3d3` → 同级扫描，标记文件是 `CR EditSystem.exe`。

## 5. 排障

| 现象 | 看什么 |
|---|---|
| 中文全是方框 | 日志有没有 `font active`；`Font/NameStack` 里的字体系统里装没装 |
| 语言列表里没有「简体中文」 | 日志有没有 `中文选项已打开`；没有说明补丁点没找到，多半是游戏版本变了 |
| 能选中文但界面仍是日文 | 先看 `dump/untranslated.txt` 有没有那条文本；没有说明钩子没跑 |
| 后半程界面不再刷新 | 日志的 `driver: 驱动点 N 个`，N 为 0 说明两个驱动点都没装上 |
| 字体风格与原版差很多 | 属预期，见 §3；可在配置里改字体栈 |

运行期计数写在 `dump/stats.json`，字段含义与本体那份一致。

## 6. 游戏更新后要做什么

编辑器与本体由同一个升级程序分发，但两者改动节奏不同：1.4.0 的编辑器部分只有一个外观 DLC，
语言表与程序集都没动，翻译量是 0。

升级后按顺序确认：

```
python tools\l10n.py kces collect       # 语言表或 UI 有变动会直接体现为待译条目
build\build.ps1                         # 补丁点改名会体现在编译或运行日志里
```

要确认的补丁点：`Product.supportedSystemLanguageCode`、`ConfigUIManager.LanguageCodeToLanguageName`、
`GameMain.Update`、`UnityEngine.UI.Text.OnEnable` / `set_text`。

**语言表被整体替换过就要重跑 `kces import`**：它按词条键把旧译文折成日文原文，语言表一变，
折出来的结果就跟着变。
