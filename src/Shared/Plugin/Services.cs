using BepInEx.Logging;
using Crc3d3.Zh.Core;

namespace Crc3d3.Zh.Plugin
{
    /// <summary>
    /// 各产物共享的运行期单例。两个游戏（本体 / 角色编辑器）用的是同一份代码，
    /// 差异由具体插件在 Awake 里填进来：版本号、开关、是否用 TMP。
    /// </summary>
    internal static class Services
    {
        public static readonly TranslationCatalog Catalog = new TranslationCatalog();
        public static readonly DumpSink Dump = new DumpSink();
        public static readonly Diagnostics Diag = new Diagnostics();

        public static ManualLogSource Log;
        public static string PluginDir = ".";

        /// <summary>插件版本，写进 stats.json。</summary>
        public static string Version = "0.0.0";

        public static bool Enabled;
        public static bool TranslateScript = true;

        /// <summary>详细日志。共享层不引用任何具体插件类，统一从这里取。</summary>
        public static bool Verbose;

        /// <summary>贴图产线的详细日志，与文本分开是为了排障时互不干扰。</summary>
        public static bool SpriteVerbose;

        public static bool Active { get { return Enabled; } }

        public static void Info(string message)
        {
            if (Log != null) Log.LogInfo(message);
        }

        public static void Warn(string message)
        {
            if (Log != null) Log.LogWarning(message);
        }
    }
}
