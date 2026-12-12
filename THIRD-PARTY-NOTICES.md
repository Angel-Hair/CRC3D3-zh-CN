# 第三方组件与声明

本仓库**不包含**游戏本体文件与游戏内嵌字体。界面贴图是唯一例外，见文末。下列组件仅在构建或运行时被引用。

## 运行时依赖

| 组件 | 许可 | 说明 |
|---|---|---|
| BepInEx 5 | LGPL-2.1 | 插件加载框架，由使用者自行安装，本仓库不分发 |
| HarmonyX（0Harmony） | MIT | BepInEx 5 自带，用于运行时方法替换 |
| Unity TextMeshPro / UnityEngine | Unity 授权 | 编译期引用游戏自带程序集，**不打包、不内嵌** |
| Noto Sans CJK JP | SIL Open Font License 1.1 | 游戏内嵌字体。本项目在运行期**直接使用游戏里的这一份**，不另行分发 |

## 构建期依赖

| 组件 | 许可 | 用途 |
|---|---|---|
| .NET SDK | MIT | 编译插件 |
| UnityPy | MIT | 解析与重打包 Unity 资源包（仅本地分析/回填用） |
| Pillow | HPND | 界面贴图的尺寸校验与像素比对（仅本地工具用） |
| Mono.Cecil | MIT | `tools/ildump` 读取游戏程序集 IL（仅开发用，引用游戏自带的那一份） |
| Python 3 | PSF | 工具脚本 |

## 参考资料

以下项目仅作为技术思路参考，**未复制任何代码**：

- `elofaster/sarahs-house-i18n` —— TMP 全局 fallback 注入的实践先例
- `MeidoPromotionAssociation/MeidoSerialization` —— KISS 容器格式的工具链文档；`.menuassets`
  的 LZ4BlockArray 线格式与 Menu 槽位语义依据该项目（本项目按其文档用 Python 重写读取端）
- `MeidoPromotionAssociation/CRC3D3.NotEnoughTranslator.Plugin` —— 翻译数据格式参考

## 译文数据

`translations/` 下的 JSONL 以日文原文为键、中文为值。原文版权归游戏权利方所有，
此处仅作为翻译成果的必要索引使用。如需移除某条内容，请提交 Issue。

## 界面贴图

`textures/ui-textures.zip`（1.3.1 原图）与 `textures/ui-textures-zh.zip`（已嵌字的替换图）
是从游戏中导出的界面贴图或其修改版。它们无法通过文本系统替换，只能改图，放在仓库里
仅用于汉化协作与补丁分发；版权归游戏权利方所有，请勿用于其它用途或单独再分发。
