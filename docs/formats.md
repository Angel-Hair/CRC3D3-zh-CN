# 容器格式笔记

KISS 这套引擎的容器都是自有格式，下面是本作上实测确认的结构。
写这些是为了后来者不必重新逆向一遍，也说明了**为什么有的文本能离线拿、有的不能**。

## `script.arc` —— 剧本归档

`GameData/script.arc`，签名 `warc`。头部 28 字节固定，随后是连续条目，每条 16 字节头加一段 zlib 数据。

**归档内没有文件名表**，文件名到条目的映射在别处，因此按文件名回填不可行。
剧本内容是 UTF-8 带 BOM 的 KAG 文本，可读，标签形如 `@talk`、`@hitret`。

### `@eval` 里的 JS 表达式

剧本里有 10,904 行 `@eval`，其中 **411 处调用 `CallSystemMessage('…')`**——
就是右下角那条提示弹窗（自动存档、任务完成、约会完成、相册解锁）。

```text
@eval exp="CallSystemMessage('オートセーブしました。\nコンフィグからタイトルに戻る事ができます。\n…')"
```

要点：

- 参数**全部是纯单引号字面量**（411/411 验过），没有拼接、没有双引号
- `\n` 是 JS 转义，展示时是真实换行（截图里就是三行）
- 这类文本不走 `m_text`、不在 `#US`、不在 csv 表、也不在那 500 张贴图里，
  只能从这个位置离线拿
- 运行时链路正常：`CRC.UI.SystemMessagesManager.ShowSystemMessage` → TMP，
  所以钩子看得见，缺的只是译文

同一批 `@eval` 里还有 `GetRandomScenarioName(['*射精_B01_a', …])` 这类调用，
参数是剧本段标签，**不显示、无需翻译**。

其余标签（`@if`/`@elsif`/`@jump`/`@call`/`@TexMulAdd` 等）引号里的内容同样是控制参数，
不是文案。

> 结论：剧本适合运行时替换，不建议重打包此归档。提取与切批见 `docs/workflow.md`。

## `csv.aba` —— 数据表

`GameData/assets/csv.aba` 里是 86 个 TextAsset（1.3.1 实测），两套体系：

| 扩展名 | 个数 | 内容 |
|---|---|---|
| `.neimp` | 72 | 数据表本体，MessagePack |
| `.nei` | 10 | 加密 CSV，内容是 ID 列表，**没有文本**，与翻译无关 |
| `.json` | 4 | 少量配置，无文本 |

`.neimp` 外层有两种写法：

```
A. 未压缩：  [0, [1000, {id: [字段...]}, ...], ...]
B. 压缩：    [ext('b', [块1字节数, 块2字节数, ...]), <lz4 块>, <lz4 块>, ...]
```

B 的关键：**`ext.data` 是一串 MessagePack int，等于各块解压后的字节数；
各块解压后必须按顺序拼接，拼出来才是一份完整 MessagePack 文档。**

这一条以前没试出来，所以有过"逐块单独解 / 按 bin 切开"的做法，结果只能是残片
（逐块单独解会报 `incomplete input`）——那正是旧文档写"离线不可靠"的原因。

> 结论（2026-12 修订）：**数据表可以完全离线提取**，实现见 `tools/l10n_lib/csvtables.py`。
> 旧结论作废，不要再据此放弃离线提取。仍有一张解不出：`ecard_data.neimp`（87 B，无文本）。

## `data.unity3d` —— UI 预制体

`CRC 3D 3_Data/data.unity3d`（约 107 MB）是全部界面预制体，九万余个对象，
其中三万余个 MonoBehaviour、近两万个 RectTransform。

界面文本在此以**序列化值**存放，因此有两层含义：

- 它们不走 `set_text`，运行时只能等对象被实例化后靠扫描拿到
- **但离线可读**，前提是解决类型树问题

发行版把 MonoBehaviour 的类型树剥掉了，直接读会报 `Expected to read N bytes, but only read 32 bytes`。
需要用 `TypeTreeGeneratorAPI` 从游戏自带的 `Managed/*.dll` 反向重建类型树——
本作是 Mono 后端，所以能直接读本地程序集。做法见 `docs/workflow.md`。

> 注意：这里大量文本是占位样张（成排的 `■□`、`ああああ`、`9999人`），
> 真正需要翻译的只占少数。实测去重后 285 条里只有 36 条是缺口，且基本都是占位串。

### 画在贴图里的文字

另有一部分界面文案**直接烘焙进 Sprite**，既不在 `m_text` 也不走任何文本入口：
`素材`、`料理レシピ`、`デコレーション`、`撮影（UIなし）`、`任意テキスト` 都是这种。
1.3.1 导出时共 500 条清单项，对应 1.3.7 的 477 个真实目标。1.4.0 复核：477 个目标
名字与尺寸全部未变（新增 14 个 sprite 全是缩略图，无文字图），逐像素比对只有噪点级差异。

实测结构（离线扫 `data.unity3d` 1,714 个 Sprite、`system.aba` 3 千余个对象）：

- 全部挂在 `UnityEngine.UI.Image` 上，`type` 都是 Simple、border 都是 0，没有 `SpriteRenderer`
- 名字不一定是合法文件名：`sns_button_check 1` 带空格；1.3.7 还把 10 个 `gacha_*` 改成 `capsuletoy_*`
- 1.3.7 改过 30 张图的 sprite 矩形（内容没缩放，是加了透明内边距），所以旧 `list.tsv` 的尺寸不能直接用
- 多数 Sprite 在 UI Sprite Atlas 里：`Sprite.m_RD.texture` 为空，真实图集区域要读 `SpriteAtlas.m_RenderDataMap`

> 结论：**不重打包资源包**（要发 100MB+ 的游戏资源，每次更新还得重做）。插件按 sprite 名
> 换贴图，几何照抄原 Sprite；清单与校验见 `tools/l10n_lib/uitextures.py`，方案见 `docs/ui-textures.md`。

## `language.aba` —— 角色编辑器的语言表

`kcesplg_crc3d3/GameData/assets/language.aba` 内含两套 I2 Localization 语言源：
分类/界面 394 条、物品/服饰 10,919 条。每条词条含 `Term` 键与四种语言的文本数组。

已知三个陷阱：

- 官方中文列有错译（`腕` 标成"手腕"、`胴体` 标成"身体颜色"、`お尻` 标成"臀围"），
  对照官方英文列才能确认语义
- 部分词条的日文与英文被开发者写反了（同一件商品，日文写"套装"英文写"内裤"）
- 编辑器**不接受**中文语言码，启动后会把语言改回 `ja`

回填时只改一列，其余三列必须零改动；重打包后要验证词条集合、`Term` 键与其它语言列完全一致。

## 取舍

| 文件 | 建议 |
|---|---|
| `script.arc` | 运行时替换（KAG 层），不重打包 |
| `csv.aba` | 离线全量导出（见 `docs/workflow.md`） |
| `data.unity3d` | 离线导出界面静态文字 |
| `language.aba` | 可安全回填重打包（约 385 KB，只改一列） |
| `bg.aba` / `motion.aba` / `voice.arc` | 与文本无关，不要碰 |

`.aba` 本身是标准 UnityFS 资源包，配套的 `.ct` 是目录表。游戏会扫描 `GameData/` 根目录的 `.ct`
加载 mod 包，这是外部资源包能生效的机制——汉化不需要用到。
