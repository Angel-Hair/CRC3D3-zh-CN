using System;
using BepInEx;
using BepInEx.Configuration;
using BepInEx.Logging;
using Crc3d3.Zh.Fonts;
using Crc3d3.Zh.Hooks;
using HarmonyLib;

namespace Crc3d3.Zh.Plugin
{
    /// <summary>
    /// 字体插件：解决中文方框。构造自带独立图集、开启 multi-atlas 的 donor 字体资产，
    /// 注入 TMP 全局 fallback。策略与 1.x 完全一致，只做了代码搬家与死代码清理。
    /// </summary>
    [BepInPlugin(PluginInfo.FontGuid, PluginInfo.FontName, PluginInfo.Version)]
    public class FontPlugin : BaseUnityPlugin
    {
        internal static FontPlugin Instance;
        internal static ManualLogSource Log;

        internal static ConfigEntry<bool> CfgEnabled;
        internal static ConfigEntry<bool> CfgPreferGameNoto;
        internal static ConfigEntry<int> CfgSamplingPointSize;
        internal static ConfigEntry<int> CfgAtlasSize;
        internal static ConfigEntry<int> CfgAtlasPadding;
        internal static ConfigEntry<bool> CfgPrewarm;
        internal static ConfigEntry<string> CfgPrewarmCharsetFile;
        internal static ConfigEntry<bool> CfgVerbose;

        private void Awake()
        {
            Instance = this;
            Log = Logger;
            if (Services.Log == null) Services.Log = Logger;

            CfgEnabled = Config.Bind("General", "Enabled", true,
                "总开关。关闭则不注入任何字体。");
            CfgPreferGameNoto = Config.Bind("General", "PreferGameNoto", true,
                "优先使用游戏自带的内嵌字体 NotoSansCJKjp-Bold（GB2312 汉字覆盖率 100%，无需依赖系统字体）。\n" +
                "设为 false 则改用系统字体（微软雅黑 / 苹方 / 思源黑体）。");
            CfgSamplingPointSize = Config.Bind("Atlas", "SamplingPointSize", 48,
                "SDF 采样字号。越大越清晰、图集占用越大。30~60 比较合适。");
            CfgAtlasSize = Config.Bind("Atlas", "AtlasSize", 2048,
                "单张图集边长（2 的幂）。开 multi-atlas 后不会再因为图集满而缺字。");
            CfgAtlasPadding = Config.Bind("Atlas", "AtlasPadding", 5,
                "字形内边距。与游戏原字体保持一致（实测为 5），避免描边/阴影效果错位。");
            CfgPrewarm = Config.Bind("General", "Prewarm", true,
                "启动时预先烘焙常用汉字，避免首次显示时闪一下方框。");
            CfgPrewarmCharsetFile = Config.Bind("General", "PrewarmCharsetFile", "crc3d3.charset.txt",
                "预热字符集文件（相对插件 DLL 所在目录）。不存在则只预热当前场景里已出现的字符。");
            CfgVerbose = Config.Bind("Debug", "Verbose", false, "打印详细日志。");

            Services.Version = PluginInfo.Version;

            if (!CfgEnabled.Value)
            {
                Log.LogInfo("disabled by config; nothing patched.");
                return;
            }

            try
            {
                var harmony = new Harmony(PluginInfo.FontGuid);
                harmony.PatchAll(typeof(FontAssetHooks));
                Log.LogInfo("Harmony patched TMP_FontAsset.ReadFontAssetDefinition.");
            }
            catch (Exception e)
            {
                Log.LogError("Harmony patch failed: " + e);
            }

            PluginHost.Ensure();
        }

        internal static bool Verbose
        {
            get { return CfgVerbose != null && CfgVerbose.Value; }
        }
    }
}
