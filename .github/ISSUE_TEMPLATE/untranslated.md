---
name: 界面未汉化 / 剧情未汉化 / 译文有误
about: 报告没翻到的文本或错误的译文
title: ''
labels: translation
---

## 问题类型

<!-- 勾选一项 -->
- [ ] 界面仍是日文
- [ ] 剧情仍是日文 / 只显示半句
- [ ] 译文有错（错字、用词不对、语义错）
- [ ] 译文显示异常（方框、溢出、换行错位）

## 位置

哪个界面/哪段剧情、哪个按钮/角色。能截图最好。

## 期望

这里应该显示什么。

## 请附上统计文件（最重要）

补丁会在退出时写 `BepInEx/plugins/Crc3d3ChineseFont/dump/stats.json`，
里面有译文条数与各类命中计数。把它和下面的 dump 一起上传，比截图有用得多。

- 主程序：`BepInEx/plugins/Crc3d3ChineseFont/dump/stats.json`
- 编辑器：`kcesplg_crc3d3/BepInEx/plugins/Crc3d3ChineseFont/dump/stats.json`

## 如果是“仍是日文”，请附上 dump

补丁会记录所有没命中的原文：

1. 启动游戏，把出问题的界面点开一次（剧情问题就进入那段剧情），退出
2. 找到 `BepInEx/plugins/Crc3d3ChineseFont/dump/untranslated.txt`
3. 把这个文件拖进来（它是追加写入的，直接整个上传即可）

```
（把文件拖到这里）
```

> 剧情已接入 KAG 层替换：命中的行不会产生逐字帧，dump 里只剩真正没翻的文本。
> 如果日志里没有 `KAG hook installed`，请先附上完整日志。

## 环境

- 游戏版本：
- 补丁版本（见 `build-info.json` 或 README）：
- BepInEx 版本：
- 日志：`BepInEx/LogOutput.log`（有报错时请附上）
