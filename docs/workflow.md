# 翻译流程
遇到语义存疑的条目要对照官方英文列。
`kces` 子命令需要 UnityPy。已知的两处官方错译（中文列把 `お尻` 标成"臀围"等）见 `docs/formats.md`，
## 六、角色编辑器

编辑器是**独立程序**，产物、安装包、排障都和本体分开，完整说明见 [`kces.md`](kces.md)。这里只列产线位置。

它不需要开游戏，四步走完：

```
python tools\l10n.py kces import    # 把旧的 Term→中文 表折成 日文→中文（语言表变动后重跑）
python tools\l10n.py kces collect --dump <dump 路径>   # 扫四源、去重、跳过已译
python tools\l10n.py kces sync      --dump <dump 路径>   # 本体已有的译法直接搬，不必重译
python tools\l10n.py kces pair --raw <译好的纯文本>
```

译文落在 `translations/zh-CN/kces_*.jsonl`，与本体共用 `verify` / `terms check` / `charset check`。
判"已入库"只看 `kces_*.jsonl`——编辑器包单独分发，本体译文里有同一句不算数。

工具只需要编辑器目录，与游戏目录无关：`--kces` → `CRC3D3_KCES_DIR` → `.kcespath` →
`<游戏目录>\kcesplg_crc3d3` → 同级扫描。

**不要用旧做法**：往 `language.aba` 的日语列里写中文（`kces build`）会丢掉日文原文、
每次游戏更新都要重打包游戏文件。那条路只在需要按词条键精确指定译法时才用。

**术语裁决**：编辑器词条与本体高度重叠（服饰、部位、人物称谓），一律以 `translations/GLOSSARY.md` 为准；
官方简中列有已知错译（`腕` 标成"手腕"、`お尻` 标成"臀围"），语义存疑时对照官方英文列。
