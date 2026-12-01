using BepInEx.Logging;
using Crc3d3.Zh.Core;

namespace Crc3d3.Zh.Plugin
{
    /// <summary>两个插件共享的运行期单例。由 TextPlugin/FontPlugin 的 Awake 依次填充。</summary>
    internal static class Services
    {
        public static readonly TranslationCatalog Catalog = new TranslationCatalog();
        public static readonly DumpSink Dump = new DumpSink();
        public static readonly Diagnostics Diag = new Diagnostics();

        public static ManualLogSource Log;
        public static string PluginDir = ".";
        public static bool Enabled;
        public static bool TranslateScript = true;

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
