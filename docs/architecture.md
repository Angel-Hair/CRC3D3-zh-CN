# 插件架构与运行原理

> 适用于 2.x。补丁是单个 DLL，内含两个 BepInPlugin，共用一个程序集，用户只需放一个文件。

## 1. 总览

```
Crc3d3ChineseFont.dll
├─ FontPlugin   字体（GUID crc3d3.chinesefont）
├─ TextPlugin   文本（GUID crc3d3.zhtranslate）
├─ Core/        纯 .NET：译文目录、JSONL、归一化、dump、统计
├─ Fonts/       donor 字体、fallback、预热、刷新
└─ Hooks/       五组补丁：TMP、字体资产、KAG 对白、打字机、周期驱动
```

三个 Harmony 实例各管一摊，**互不影响**——这一点在排障时很关键：

| Harmony ID | 管什么 |
|---|---|
| `crc3d3.zhtranslate` | TMP 文本钩子、周期驱动 |
| `crc3d3.kaghooks` | 剧情对白、打字机动画 |
| `crc3d3.chinesefont` | 字体资产初始化 |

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

钩子之外还有一层保险：译文目录会把**含且仅含一个 `[HF]` 的键当通配符**。
精确匹配失败后，用键的「前缀 + 任意人名 + 后缀」去比对运行时字符串，
命中就把捕获到的人名填回译文。这样无论人名是在哪一层被替换掉的都能翻——
实测有的旁白在 `MessageDisplayClassicStyle.SetMessage` 链上才完成替换，前置钩子够不着。

拦截点是 `GetText()` 的返回值；打字机那层只作兜底（任务、小游戏等不经过前者的入口）。

**界面文本**：直接设到 `TextMeshProUGUI` / `UnityEngine.UI.Text` 上。这里要同时覆盖
`set_text`、`SetText` 的各个重载、`SetCharArray`、组件启用事件，外加一次全量扫描——
预置体里的静态文本在实例化时直接渲染序列化值，不会经过设置入口。

## 3. 钩子与驱动点

| 位置 | 作用 |
|---|---|
| 字体资产初始化 | 最可靠的字体注入时机：任何文本渲染前必然执行 |
| `KagScript.GetText` | 剧情对白主入口 |
| `Utility.ReplaceCharaName` | **人名替换之前**。恋爱场景旁白与选项走别的入口，到 TMP 时 `[HF]` 已变成人名，与译文表的键对不上；在替换前拦住才能命中 |
| `TextAnimation.StartAnimation` | 打字机兜底，避免开头闪一帧日文 |
| TMP 各文本入口 | 界面文本 |
| 组件启用 + 场景全量扫描 | 预置体静态文本 |
| **周期驱动** | 每 2 秒扫一次场上全部文本，兜住运行时才实例化的界面 |

周期驱动挂在**游戏自己的每帧方法**上（`GameMain.Update`，备选 `TMP_UpdateManager` 的每帧回调），
不是挂在自己的宿主对象上——原因见下一节。

## 4. 两条运行时约束（必须遵守）

这两条是本作最容易踩、也最难排查的坑。**任何一条被破坏，症状都一样：剧情是中文、字体正常，
但界面只有标题画面那次是中文，之后全是日文，且 dump 不再增长。**

### 4.1 `HideManagerGameObject` 必须为 `true`

BepInEx 官方排障文档记录过这个现象：游戏切场景时会把 BepInEx 的管理器对象一起销毁，
之后插件的 `Update` / `OnGUI` 再也不被调用，表现为"插件加载正常但不生效"。
本作正是这种情况。安装脚本会自动改这一项。

### 4.2 `OnDestroy` 里不能撤钩子

游戏销毁插件对象时 `OnDestroy` 会被调用。在里面撤钩子，等于把 TMP 钩子和周期驱动全部卸掉；
而对白钩子、字体钩子挂在另外两个 Harmony 实例上、又没有撤钩逻辑，所以它们活着。
结果就是那个极具迷惑性的组合：**对白中文、字体正常、界面日文**。

进程退出时补丁随进程消失，不需要手工撤。

### 4.3 为什么补扫不放在自己的宿主对象里

本作切场景会连 `DontDestroyOnLoad` 的自建宿主一起收掉。宿主一没，`Update` 和场景事件全部停摆。
所以补扫改为挂在游戏主循环上，并顺带在宿主不存在时补建一个，让场景事件恢复。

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
- `dump/stats.json`：译文条数、命中/丢弃/抑制计数、`depthSkips`

排查"某界面不翻译"时，先看 `stats.json` 的计数是否在涨——不涨说明钩子没在跑，
再去看 `untranslated.txt` 里有没有那条文本。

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
| | `Debug/Verbose` | false | 详细日志 |

## 8. 失败模式

| 现象 | 原因 | 处理 |
|---|---|---|
| 只有标题画面中文 | `HideManagerGameObject` 为 false，或 `OnDestroy` 里撤了钩子 | 见 §4，两条一起查 |
| 中文显示方框 | donor 未注入 | 看 `font patch active` 与 `prewarm missing=0` |
| 剧情日文、界面中文 | 对白钩子未装 | 看日志有无 `KAG hook installed`；确认游戏版本 |
| 对白开头闪一帧日文 | 走了打字机兜底而非主路径 | 属兜底路径，主路径不会出现 |
| dump 很大 | 这些行没有译文 | 先补译；补扫会抑制已有译文的逐字帧 |
| 编辑器里部分文本仍是日文 | 编辑器是独立进程 | 见 `docs/workflow.md` |
