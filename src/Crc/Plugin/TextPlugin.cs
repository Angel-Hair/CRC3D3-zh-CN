using System;
using System.IO;
using BepInEx;
using BepInEx.Configuration;
using Crc3d3.Zh.Core;
using Crc3d3.Zh.Hooks;
using HarmonyLib;

namespace Crc3d3.Zh.Plugin
{
    /// <summary>
    /// 文本替换插件：加载译文表，安装 TMP/UGUI 钩子；KAG 层钩子由 Host 重试安装。
    /// 配置键与 1.x 保持一致，新增键向后兼容。
    /// </summary>
    [BepInPlugin(PluginInfo.TextGuid, PluginInfo.TextName, PluginInfo.Version)]
    public class TextPlugin : BaseUnityPlugin
    {
        internal static TextPlugin Instance;
        internal static ConfigEntry<bool> CfgEnabled;
        internal static ConfigEntry<string> CfgTranslationDir;
        internal static ConfigEntry<bool> CfgDumpUntranslated;
        internal static ConfigEntry<bool> CfgDumpReplaced;
        internal static ConfigEntry<bool> CfgTranslateScriptDialogue;
        internal static ConfigEntry<bool> CfgSuppressDialogueDump;
        internal static ConfigEntry<float> CfgSweepInterval;
        internal static ConfigEntry<bool> CfgVerbose;

        private Harmony _harmony;

        private void Awake()
        {
            Instance = this;
            Services.Log = Logger;

            string dir = Path.GetDirectoryName(typeof(TextPlugin).Assembly.Location);
            Services.PluginDir = string.IsNullOrEmpty(dir) ? "." : dir;

            CfgEnabled = Config.Bind("General", "Enabled", true,
                "总开关。关闭则不替换任何文本。");
            CfgTranslationDir = Config.Bind("General", "TranslationDir", "translations",
                "译文目录（相对插件 DLL 所在目录）。目录下所有 *.jsonl 会被递归加载，按路径排序，后面的覆盖前面的。");
            CfgDumpUntranslated = Config.Bind("General", "DumpUntranslated", true,
                "把没命中译文表的原文写到 dump\\untranslated.txt，方便补齐翻译。");
            CfgDumpReplaced = Config.Bind("General", "DumpReplaced", false,
                "把每一次实际发生的替换写到 dump\\replaced.txt（原文→译文）。");
            CfgTranslateScriptDialogue = Config.Bind("General", "TranslateScriptDialogue", true,
                "在 KAG 层替换剧情对白（含打字机逐字动画）。关闭后只汉化界面。");
            CfgSuppressDialogueDump = Config.Bind("General", "SuppressDialogueDump", true,
                "对话逐字显示产生的前缀帧不写入 dump，避免一次游戏写出几万行噪声。");
            CfgSweepInterval = Config.Bind("General", "SweepInterval", 10f,
                "周期性补扫的间隔（秒）。补扫只覆盖场景里激活的界面文本，且按帧分摊（每帧最多 128 个），" +
                "文本没变的对象直接跳过。调大更省 CPU，调小能更早发现绕过钩子的界面。");
            CfgVerbose = Config.Bind("Debug", "Verbose", false, "打印详细日志。");

            Services.Version = PluginInfo.Version;
            Services.Verbose = CfgVerbose.Value;
            Services.Enabled = CfgEnabled.Value;
            Services.TranslateScript = CfgEnabled.Value && CfgTranslateScriptDialogue.Value;

            if (!CfgEnabled.Value)
            {
                Logger.LogInfo("disabled by config.");
                return;
            }

            Services.Dump.Configure(Services.PluginDir,
                CfgDumpUntranslated.Value, CfgDumpReplaced.Value, CfgSuppressDialogueDump.Value);

            TmpTextHooks.ConfigureScan(CfgSweepInterval.Value);

            string root = Path.Combine(Services.PluginDir, CfgTranslationDir.Value);
            string error = Services.Catalog.Load(root, delegate (string m) { Logger.LogWarning(m); });
            if (error != null)
            {
                Logger.LogWarning(error);
                Services.Enabled = false;
                Services.TranslateScript = false;
            }
            else
            {
                Logger.LogInfo(Services.Diag.Summary(Services.Catalog));
            }

            _harmony = new Harmony(PluginInfo.TextGuid);
            int patched = TmpTextHooks.Install(_harmony, Logger);
            Logger.LogInfo("TMP hooks installed: " + patched);

            SnsHooks.Install(_harmony, Logger);
            DriverHooks.Install(_harmony, Logger);
            UtilityHooks.Install(_harmony, Logger);

            HookInstaller.EnsureKagInstaller();
            HookInstaller.TryInstallKag();

            PluginHost.Ensure();
        }

        /// <summary>
        /// 注意：**这里绝对不能 UnpatchSelf()**。
        ///
        /// 本作切场景时会连 BepInEx 挂载的插件对象一起销毁（见 docs/font.md），
        /// 于是 OnDestroy 会在游戏仍在运行时被调用。旧实现在这里撤钩，
        /// 结果是把挂在 crc3d3.zhtranslate 上的 TMP 钩子、驱动钩子、周期补扫全部卸掉，
        /// 而 KAG 对白钩子（crc3d3.kaghooks）与字体钩子（crc3d3.chinesefont）
        /// 挂在别的 Harmony 实例上不受影响 —— 表现就是：
        ///   对白一直是中文、字体正常，但界面从第二幕起永远是日文，dump 也不再增长。
        /// 每局 stats.json 都停在启动后十来秒、lookups 恒为同一个数，就是这个问题的指纹。
        ///
        /// 进程退出时补丁随进程一起消失，不需要手工撤。
        /// </summary>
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

        internal static bool Verbose
        {
            get { return CfgVerbose != null && CfgVerbose.Value; }
        }
    }
}
