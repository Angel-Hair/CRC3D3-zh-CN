# 插件架构与运行原理

> 本文讲的是**游戏本体**那份插件。角色编辑器是另一个独立程序，链路差异很大，
> 见 [`kces.md`](kces.md)。

## 1. 总览

源码分三块：`src/Shared/` 是两个产物共用的部分，`src/Crc/` 只属于本体，`src/Kces/` 只属于编辑器。
两个 csproj 各自把 `Shared/` 编进自己的 DLL，所以下面这张图对本体成立，编辑器只选用其中的共享层。

```
Crc3d3ChineseFont.dll
├─ FontPlugin   字体（GUID crc3d3.chinesefont）
├─ TextPlugin   文本（GUID crc3d3.zhtranslate）
├─ SpritePlugin 界面贴图（GUID crc3d3.uisprites）
├─ Core/        纯 .NET：译文目录、JSONL、归一化、sprite 名解析、dump、统计
├─ Fonts/       donor 字体、fallback、预热、刷新
├─ Sprites/     嵌字图加载、替代 Sprite 构造、缓存
└─ Hooks/       七组补丁：TMP、SNS 折行前、字体资产、KAG 对白、打字机、Image 贴图、周期驱动
```

四个 Harmony 实例各管一摊，**互不影响**——这一点在排障时很关键：

| Harmony ID | 管什么 |
|---|---|
| `crc3d3.zhtranslate` | TMP 文本钩子、周期驱动 |
| `crc3d3.kaghooks` | 剧情对白、打字机动画 |
| `crc3d3.chinesefont` | 字体资产初始化 |
| `crc3d3.uisprites` | Image 贴图替换 |

## 2. 两条文本链路

游戏文本走两条完全不同的路，混在一起就会得出错误结论（例如"对白是中文、界面是日文"）。

**剧情对白**：剧本存档 → `KagScript.GetText()` → 一串转换 → 打字机 `TextAnimation.StartAnimation`
→ 内部按帧发前缀 → 最后才到 `TMP_Text.set_text`。

关键是**必须拦在最早那一层**。`[HF]` 这类角色名占位符是在链路中间才被替换成人名的，
所以译文要在 `GetText()` 处命中，占位符原样交给游戏自己填。打字机每帧发的是字符串前缀，
只在最后那层拦截的话，整句要等动画结束才命中，中途全是日文。

**但并非所有文本都走这条主链路。** 恋爱场景的旁白和选项从别的入口进来，
到 TMP 时人名已经替换完毕，表里的 `[HF]` 键就永远对不上。这类文本靠
`Utility.ReplaceCharaName` 前置钩子兜住——它是这些入口的共同前置。

钩子之外还有一层保险：译文目录会把**含角色名占位符的键当通配符**。
精确匹配失败后，用键的字面段去比对运行时字符串，命中就把捕获到的人名填回译文。
这样无论人名是在哪一层被替换掉的都能翻——实测有的旁白在
`MessageDisplayClassicStyle.SetMessage` 链上才完成替换，前置钩子够不着。

占位符家族由 `AdvSystem.Utility.ReplaceCharaName(string, Maid)` 一家包办，
全引擎只有这 5 个（遍历 `Managed/*.dll` 的 `#US` 堆确认，另有 `[DLC]` 与名字无关）：

| 占位符 | 替换成 | 目录内条数 |
|---|---|---|
| `[HF]` | 女仆的 `callName` | 8,920 |
| `[HF1]` / `[HF3]` … | 第 N 位女仆的 `callName`（数字由爪机小游戏动态生成） | 27 |
| `[HL]` | 女仆的姓 | 0（本作未用） |
| `[HLF]` | 女仆全名，`姓 + 空格 + 名` | 0（本作未用） |
| `[HN]` | 女仆昵称 | 0（本作未用） |
| `[SF]` | **玩家**的 `callName` | 7 |

`callName` 不是"名字"本身，而是**称呼**：`BaseStatus.callNameType` 是
`{ firstName=0, lastName=1, nickName=2 }` 三选一，`get_callName()` 按它返回
名 / 姓 / 昵称。所以**没有单独的"名"占位符**——玩家侧只有 `[SF]` 一个，
它在玩家把称呼设成"名/字/昵称"时分别给出对应字段；实机 dump 里先后出现过
`無常様`、`终様` 两种，就是同一个 `[SF]` 的两次不同取值。

匹配器早期只支持"单个 `[HF]` 且后缀 ≥4 字符"，靠着"末 4 字符"建索引。
实测 **744 条译文因此永远不会生效**，实机表现就是「说话人是中文、对白是日文」：

| 失效形态 | 条数 | 例 |
|---|---|---|
| 占位符在句末，后缀只有 `。`/`は。`/`だ。`/`です。` | 544 | `余裕ともとれる笑みを浮かべる[HF]。` |
| 一句两个占位符 | 200 | `[HF]と話し、[HF]の事を知る事ができた。` |
| `[SF]`（token 都不被识别） | 7 | `こんにちは、[SF]様ですね？` |

实机验证：新开一档用旧版跑，dump 出 247 条唯一日文缺口，其中 34 条属于上面这几类，
新版匹配器全部命中（`柔らかな笑みで応える心。`、`おやすみ。心。`、`はい、终です。` 等）。

现在按**字面段**拆模板，支持任意个占位符与任意长度的字面段；索引改为首段前 4 字符为主、
末段后 4 字符为辅（实测最大桶 237 / 114），首尾都不足 4 字符的进线性小表。
人名回填优先按占位符身份对应（`[HF1]` 仍填 `[HF1]`），对不上再退化为按序填充。
`stats.json` 的 `tplHits` 是这条路的命中计数，为 0 就说明完全没走通。


拦截点是 `GetText()` 的返回值；打字机那层只作兜底（任务、小游戏等不经过前者的入口）。

**界面文本**：直接设到 `TextMeshProUGUI` / `UnityEngine.UI.Text` 上。这里要同时覆盖
`set_text`、`SetText` 的各个重载、`SetCharArray`、组件启用事件，外加一次全量扫描——
预置体里的静态文本在实例化时直接渲染序列化值，不会经过设置入口。

**SNS 文本**：动态正文和评论在进 TMP 前会先经 `SNSUIManager.LineBreakText()` 按每 20 字
插入一个换行，直接拿运行时字符串查表会对不上。插件在折行前先翻译，再由游戏按中文折行；
通知和话题获取提示也在同一入口处理。`SNSPostItem.GetLineCount()` 用同样的 20 字口径
摆放图片和操作栏，所以替换必须发生在折行之前。

**界面贴图**：画在 PNG 里的文字既不在 `m_text` 也不走任何文本入口，只能换图。
插件按 sprite 名把 `textures/*.png` 挂到 `Image` 上；新 Sprite 的 rect/pivot/PPU/border
照抄原 Sprite，所以只换像素、不动布局（目标全是 `Image.type=Simple`、border=0）。
预制体里的 sprite 同样是反序列化直接写字段，主钩子因此是 `Image.OnEnable`；
按钮态走 `overrideSprite`，动画改属性走 `OnDidApplyAnimationProperties`。
细节与性能数据见 `docs/ui-textures.md`。

## 3. 钩子与驱动点

| 位置 | 作用 |
|---|---|
| 字体资产初始化 | 最可靠的字体注入时机：任何文本渲染前必然执行 |
| `KagScript.GetText` | 剧情对白主入口（全程序集只有两处调用：`ADVKagManager.TagHitRet` 与 1.3 起的 `YotogiKagManager.TagHitRet`，后者负责浪漫情境玩法，同一个钩子即可覆盖） |
| `Utility.ReplaceCharaName` | **人名替换之前**。恋爱场景旁白与选项走别的入口，到 TMP 时 `[HF]` 已变成人名，与译文表的键对不上；在替换前拦住才能命中 |
| `TextAnimation.StartAnimation` | 打字机兜底，避免开头闪一帧日文 |
| `SNSUIManager.LineBreakText` | SNS 动态/评论/通知/话题提示：每 20 字插换行之前先查译文，翻译后仍由游戏折行，保证 `GetLineCount` 布局一致 |
| TMP 各文本入口 | 界面文本 |
| 组件启用 + 场景加载补扫 | 预置体静态文本 |
| `Image.OnEnable` / `set_sprite` / `set_overrideSprite` / `OnDidApplyAnimationProperties` | 界面贴图 |
| **周期驱动** | 每帧推进「分帧增量补扫」：每帧最多 128 个对象，一轮扫完（默认 10 秒）后停，兜住运行时才实例化的界面 |

- 周期驱动挂在**游戏自己的每帧方法**上（`GameMain.Update`，备选 `TMP_UpdateManager` 的每帧回调），
  不是挂在自己的宿主对象上——原因见下一节。
- 取对象用 `FindObjectsByType(FindObjectsInactive.Exclude, FindObjectsSortMode.None)`——只返回场景里
  激活的组件，不返回资产；数组缓存，只在场景切换或新一轮开始时重建；
- 每帧只处理 128 个，游标续跑，不砸单帧；
- 实例 ID + 上次文本双记忆，文本没变直接跳过；查表结果另有一层源串缓存（`memoHits`），稳态零分配；
- 场景加载后仍同步扫一遍（`SweepNow`），保证新界面第一帧就是中文。

尽量不要全量扫：比如用 `Resources.FindObjectsOfTypeAll`，官方文档明确提及
"very slow and is not recommended to be used every frame"，而且会连 **prefab 资产和内部对象**
一起返回（实测 8,000+ 个）；再叠上「宿主 Update + 驱动钩子」两个独立定时器，实际是每秒一次全量遍历，
未命中路径还要分配字符串。

贴图替换默认**不做**周期扫描：实测整场扫一次 40 ms 以上，而 `Image.OnEnable` 已覆盖预制体；
`crc3d3.uisprites.cfg` 的 `SweepInterval` 默认 0，只作排障开关。**这个开关不要常开**——
它每 N 秒对场上全部 Image 做一次全量替换尝试，实测单次 20~40 ms，是最容易被误开的卡顿源。

## 4. 两条运行时约束（必须遵守）

这两条是本作最容易踩、也最难排查的坑。**任何一条被破坏，症状都一样：剧情是中文、字体正常，
但界面只有标题画面那次是中文，之后全是日文，且 dump 不再增长。**

### 4.1 `HideManagerGameObject` 必须为 `true`

BepInEx 官方排障文档记录过这个现象：游戏切场景时会把 BepInEx 的管理器对象一起销毁，
之后插件的 `Update` / `OnGUI` 再也不被调用，表现为"插件加载正常但不生效"。
本作正是这种情况。发行包内置的 BepInEx 已把 `BepInEx/config/BepInEx.cfg` 预置为
`HideManagerGameObject = true`，不再依赖安装脚本；若换成自装 BepInEx 或该配置被覆盖，需保持它为 `true`。

### 4.2 `OnDestroy` 里不能撤钩子

游戏销毁插件对象时 `OnDestroy` 会被调用。在里面撤钩子，等于把 TMP 钩子和周期驱动全部卸掉；
而对白钩子、字体钩子挂在另外两个 Harmony 实例上、又没有撤钩逻辑，所以它们活着。
结果就是那个极具迷惑性的组合：**对白中文、字体正常、界面日文**。

进程退出时补丁随进程消失，不需要手工撤。

### 4.3 为什么补扫不放在自己的宿主对象里

本作切场景会连 `DontDestroyOnLoad` 的自建宿主一起收掉。宿主一没，`Update` 和场景事件全部停摆。
所以补扫改为挂在游戏主循环上，并顺带在宿主不存在时补建一个，让场景事件恢复。

**补建宿主时必须注意 `sceneLoaded` 是静态事件**：宿主被销毁后，它上面仍留着指向已销毁实例的委托，
而 `OnSceneLoaded` 里调用的全是静态方法（字体注入、文本刷新、补扫），僵尸宿主照样会把整段跑完，
只在最后访问实例成员时抛异常被 catch 吞掉。旧实现每次重建都 `+=` 一次，于是切场景的开销随
宿主重建次数线性增长。现在改成**静态处理器 + 只订阅一次**（`_sceneLoadedHooked`），
`stats.json` 里的 `hosts` 计数可以确认重建次数。

## 5. 字体链路

游戏主字体是日文的 BIZ UDGothic 动态图集：源字体只覆盖 61% 的 GB2312 汉字，
图集已经塞满、没有空位，而且全局回落表和每字体回落表都是空的——三条叠加就是"部分中文变方框"。

解法是注入一个自带独立图集、开启多图集的中文字体资产，挂到全局回落表上：

- **来源用游戏自带的 Noto Sans CJK JP**，不分发任何字体文件，也没有授权问题
- **必须开启多图集**，常用字加标点四千余个，单张图集放不下
- **已渲染的文本要强制重新解析**，只做普通刷新的话回落表查不到新字形
- **预烘焙一批常用字**，否则某个字首次出现时会闪一帧方框

细节与成因数字见 `docs/font.md`。

## 6. dump 与统计

- `dump/untranslated.txt`：未命中的原文，追加写入
- `dump/miss-sites.txt`：同上，另附**是哪个游戏方法**把这条文本交进来的，用于定位漏网的界面
- `dump/replaced.txt`：可选，记录每次实际替换
- `dump/stats.json`：译文条数、命中/丢弃/抑制计数、`depthSkips`、`snsHits`，以及 0.3.5 起的扫描计数：
  `sweepPasses` / `sweepObjects` / `sweepVisits` / `sweepSkips` / `sweepHits` / `sweepMsMax` /
  `memoHits` / `hosts` / `frameMaxMs`（上一次写盘以来的最差帧）

排查"某界面不翻译"时，先看 `stats.json` 的计数是否在涨——不涨说明钩子没在跑，
再去看 `untranslated.txt` 里有没有那条文本。

判断补扫是否健康：`sweepHits` 长期为 0 说明钩子已经全覆盖，补扫可以再拉长间隔；
`sweepMsMax` 应在 1 ms 以内（每帧最多 128 个）；`frameMaxMs` 是主观卡顿的量化指标。

**重入保护是深度计数而非开关**。早期用一个布尔量，导致在自己写入的窗口内，
游戏顺手设置的文本既不翻译也不记录，界面上看不出任何线索；现在只挡超深递归。

## 7. 配置

| 文件 | 键 | 默认 | 说明 |
|---|---|---|---|
| `crc3d3.chinesefont.cfg` | `General/Enabled` | true | 字体总开关 |
| | `General/PreferGameNoto` | true | 用游戏内嵌 Noto，否则系统字体 |
| | `General/Prewarm` | true | 启动预烘焙 |
| | `Atlas/SamplingPointSize` | 48 | SDF 采样字号 |
| | `Atlas/AtlasSize` | 2048 | 图集边长 |
| | `Atlas/AtlasPadding` | 5 | 与游戏原字体一致，避免描边错位 |
| `crc3d3.zhtranslate.cfg` | `General/Enabled` | true | 文本总开关 |
| | `General/TranslationDir` | translations | 译文目录 |
| | `General/DumpUntranslated` | true | 未命中写盘 |
| | `General/TranslateScriptDialogue` | true | 剧情对白替换 |
| | `General/SuppressDialogueDump` | true | 抑制打字机逐字帧 |
| | `General/SweepInterval` | 10 | 补扫间隔（秒）；补扫按帧分摊，只覆盖激活对象 |
| | `Debug/Verbose` | false | 详细日志 |
| `crc3d3.uisprites.cfg` | `General/Enabled` | true | 贴图总开关 |
| | `General/TextureDir` | textures | 嵌字图目录 |
| | `General/Preload` | true | 启动时预解码小图 |
| | `General/PreloadMaxPixels` | 262144 | 只预加载 ≤512×512 的图 |
| | `General/PreloadMaxMB` | 8 | 预加载显存上限 |
| | `General/SweepInterval` | 0 | 周期兜底扫描；0 = 关闭 |
| | `Debug/DumpSpriteNames` | false | 导出见过的 sprite 名对账 |
| | `Debug/Verbose` | false | 详细日志 |

## 8. 失败模式

| 现象 | 原因 | 处理 |
|---|---|---|
| 只有标题画面中文 | `HideManagerGameObject` 被改回 false，或 `OnDestroy` 里撤了钩子 | 见 §4，两条一起查；确认 `BepInEx.cfg` 仍为 true（发行包已预置） |
| 中文显示方框 | donor 未注入 | 看 `font patch active` 与 `prewarm missing=0` |
| 剧情日文、界面中文 | 对白钩子未装 | 看日志有无 `KAG hook installed`；确认游戏版本 |
| 对白开头闪一帧日文 | 走了打字机兜底而非主路径 | 属兜底路径，主路径不会出现 |
| SNS 动态/评论仍是日文，其他界面正常 | SNS 折行前钩子未装或方法改名 | 看日志有无 `SNS hook installed`；确认 `stats.json` 的 `snsHits` 是否增长 |
| 部分界面贴图仍是日文 | 该图未嵌字，或 `textures/` 没装 | 看 `sprite patch active` 与 `textures/ui-textures-status.tsv` |
| 贴图错位/拉伸 | 替换图尺寸与当前 sprite 不符 | 日志有 `sprite size mismatch`；按新清单重嵌，不能缩放 |
| 打开整屏页顿一下 | 大图首次解码 | 属一次性开销；可调 `PreloadMaxPixels` |
| 周期性卡顿（每几秒一顿，帧率不掉） | 0.3.2 及以前：补扫每秒全量遍历 + 每 2 秒写 stats + `sceneLoaded` 处理器泄漏；贴图 `SweepInterval` 被误开 | 升到 0.3.5；确认 `crc3d3.uisprites.cfg` 的 `SweepInterval = 0`；看 `stats.json` 的 `sweepMsMax`（应 <1）与 `hosts` |
