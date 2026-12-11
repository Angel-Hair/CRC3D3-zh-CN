using System;
using System.IO;
using System.Reflection;
using BepInEx;
using BepInEx.Configuration;
using Crc3d3.Zh.Hooks;
using Crc3d3.Zh.Kces.Fonts;
using Crc3d3.Zh.Kces.Hooks;
using Crc3d3.Zh.Plugin;
using HarmonyLib;

namespace Crc3d3.Zh.Kces
{
    /// <summary>
    /// 角色编辑器（CR EditSystem / KCES2）的汉化插件。
    ///
    /// 它是独立进程，和本体没有任何共享文件，所以单独一份产物、单独一个 zip。
    /// 三个子系统：
    ///   字体  编辑器的 legacy Font 缺简体字形 —— 换系统字体栈
    ///   文本  界面文案走 UGUI Text（含 I2 词条填进去的那部分）—— 与本体同一套译文目录
    ///   语言  官方简中列是可用的，只是被硬编码白名单挡住 —— 打开它
    /// 没有剧情对白、没有画在图里的界面文字，所以不需要 KAG 与贴图产线。
    /// </summary>
    [BepInPlugin(KcesInfo.Guid, KcesInfo.Name, KcesInfo.Version)]
    public class KcesPlugin : BaseUnityPlugin
    {
        internal static KcesPlugin Instance;

        internal static ConfigEntry<bool> CfgEnabled;
        internal static ConfigEntry<bool> CfgTextEnabled;
        internal static ConfigEntry<string> CfgTranslationDir;
        internal static ConfigEntry<bool> CfgDumpUntranslated;
        internal static ConfigEntry<float> CfgSweepInterval;
        internal static ConfigEntry<bool> CfgFontEnabled;
        internal static ConfigEntry<string> CfgFontStack;
        internal static ConfigEntry<bool> CfgChineseOption;
        internal static ConfigEntry<bool> CfgForceLanguage;
        internal static ConfigEntry<bool> CfgVerbose;

        private Harmony _harmony;

        private void Awake()
        {
            Instance = this;
            Services.Log = Logger;

            string dir = Path.GetDirectoryName(typeof(KcesPlugin).Assembly.Location);
            Services.PluginDir = string.IsNullOrEmpty(dir) ? "." : dir;
            Services.Version = KcesInfo.Version;

            BindConfig();

            Services.Verbose = CfgVerbose.Value;
            if (!CfgEnabled.Value)
            {
                Logger.LogInfo("disabled by config.");
                return;
            }

            Services.Enabled = CfgTextEnabled.Value;
            if (Services.Enabled) LoadCatalog();

            Services.Dump.Configure(Services.PluginDir, CfgDumpUntranslated.Value, false, false);
            TmpTextHooks.ConfigureScan(CfgSweepInterval.Value);

            LegacyFontService.Configure(CfgFontEnabled.Value, CfgFontStack.Value);

            _harmony = new Harmony(KcesInfo.Guid);

            if (Services.Enabled)
            {
                int patched = TmpTextHooks.Install(_harmony, Logger);
                Logger.LogInfo("TMP/UGUI hooks installed: " + patched);
            }

            if (CfgFontEnabled.Value)
            {
                LegacyFontHooks.Install(_harmony, Logger);
                if (!LegacyFontService.EnsureFont())
                    Logger.LogWarning("font: 一个候选字体都没造出来，界面中文可能仍是方框");
            }

            if (CfgChineseOption.Value)
            {
                LanguageHooks.Install(_harmony, Logger);
                LanguageHooks.ForceOnStartup = CfgForceLanguage.Value;
            }

            KcesDriver.Install(_harmony, Logger);
        }

        private void BindConfig()
        {
            CfgEnabled = Config.Bind("General", "Enabled", true, "总开关。关闭则什么都不做。");

            CfgTextEnabled = Config.Bind("Text", "Enabled", true,
                "界面文字汉化。译文目录下所有 *.jsonl 会被递归加载，按路径排序，后面的覆盖前面的。");
            CfgTranslationDir = Config.Bind("Text", "TranslationDir", "translations", "译文目录（相对插件 DLL 所在目录）。");
            CfgDumpUntranslated = Config.Bind("Text", "DumpUntranslated", true,
                "把没命中的原文写到 dump\\untranslated.txt，方便补齐翻译。");
            CfgSweepInterval = Config.Bind("Text", "SweepInterval", 10f,
                "周期性补扫间隔（秒）。补扫只覆盖场上激活的文本组件，且按帧分摊。");

            CfgFontEnabled = Config.Bind("Font", "Enabled", true,
                "把界面字体换成系统里的中文动态字体。关闭则只有日文字形，简体字会显示成方框。");
            CfgFontStack = Config.Bind("Font", "NameStack",
                "Yu Gothic UI, Meiryo UI, Microsoft YaHei UI, Microsoft YaHei, SimHei",
                "系统字体名，按顺序逐字回落：前面的负责日文观感，后面的补简体字形。\n" +
                "系统里没装的会被自动跳过；一个都没有时退回系统默认字体。");

            CfgChineseOption = Config.Bind("Language", "EnableChineseOption", true,
                "把简体中文加进游戏的语言列表，配置界面就能选到它。\n" +
                "游戏本来就有简中列（官方填了几百条），只是被白名单挡住了。");
            CfgForceLanguage = Config.Bind("Language", "ForceOnStartup", false,
                "启动后自动把语言切到简体中文并写盘。\n" +
                "关闭时需要在游戏内的配置界面手动选一次。");

            CfgVerbose = Config.Bind("Debug", "Verbose", false, "打印详细日志。");
        }

        private void LoadCatalog()
        {
            string root = Path.Combine(Services.PluginDir, CfgTranslationDir.Value);
            string error = Services.Catalog.Load(root, delegate (string m) { Logger.LogWarning(m); });
            if (error != null)
            {
                Logger.LogWarning(error);
                Services.Enabled = false;
                return;
            }
            Logger.LogInfo(Services.Diag.Summary(Services.Catalog));
        }

        /// <summary>与本体同理：这里绝不能撤钩子，进程退出时补丁随进程一起消失。</summary>
        private void OnDestroy()
        {
            try
            {
                Logger.LogInfo("plugin object destroyed by game; Harmony patches intentionally kept.");
            }
            catch
            {
            }
        }
    }
}
