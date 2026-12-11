using System;
using System.IO;
using BepInEx;
using BepInEx.Configuration;
using Crc3d3.Zh.Core;
using Crc3d3.Zh.Hooks;
using Crc3d3.Zh.Sprites;
using HarmonyLib;

namespace Crc3d3.Zh.Plugin
{
    /// <summary>
    /// 界面贴图插件：把烘焙在贴图里的日文 UI 换成嵌字图。
    /// 与文本/字体插件共用一个 DLL，配置独立（crc3d3.uisprites.cfg）。
    /// </summary>
    [BepInPlugin(PluginInfo.SpriteGuid, PluginInfo.SpriteName, PluginInfo.Version)]
    public class SpritePlugin : BaseUnityPlugin
    {
        internal static SpritePlugin Instance;

        internal static ConfigEntry<bool> CfgEnabled;
        internal static ConfigEntry<string> CfgTextureDir;
        internal static ConfigEntry<bool> CfgPreload;
        internal static ConfigEntry<int> CfgPreloadMaxPixels;
        internal static ConfigEntry<int> CfgPreloadMaxMB;
        internal static ConfigEntry<float> CfgSweepInterval;
        internal static ConfigEntry<bool> CfgDumpSpriteNames;
        internal static ConfigEntry<bool> CfgVerbose;

        private void Awake()
        {
            Instance = this;
            if (Services.Log == null) Services.Log = Logger;

            string dir = Path.GetDirectoryName(typeof(SpritePlugin).Assembly.Location);
            if (string.IsNullOrEmpty(Services.PluginDir) || Services.PluginDir == ".")
                Services.PluginDir = string.IsNullOrEmpty(dir) ? "." : dir;

            CfgEnabled = Config.Bind("General", "Enabled", true,
                "总开关。关闭则界面贴图保持日文，文本与字体补丁不受影响。");
            CfgTextureDir = Config.Bind("General", "TextureDir", "textures",
                "嵌字图目录（相对插件 DLL 所在目录），按 sprite 名匹配。");
            CfgPreload = Config.Bind("General", "Preload", true,
                "启动后在标题画面按帧预算预先解码小图，减少首次打开界面的卡顿。");
            CfgPreloadMaxPixels = Config.Bind("General", "PreloadMaxPixels", 262144,
                "只预加载像素数不超过该值的图（默认 512×512）。大图按需加载。");
            CfgPreloadMaxMB = Config.Bind("General", "PreloadMaxMB", 8,
                "预加载显存上限（MB）。");
            CfgSweepInterval = Config.Bind("General", "SweepInterval", 0f,
                "周期性兜底扫描的间隔（秒）。0 = 关闭。实测整场扫一次 40 ms 以上，" +
                "而 Image.OnEnable 已经能覆盖预制体，除非排障不建议打开。");
            CfgDumpSpriteNames = Config.Bind("Debug", "DumpSpriteNames", false,
                "把运行时见过的 sprite 名写到 dump\\sprite-names.txt（上限 2000 条），用于对账。");
            CfgVerbose = Config.Bind("Debug", "Verbose", false, "打印详细日志。");

            Services.Version = PluginInfo.Version;
            Services.SpriteVerbose = CfgVerbose.Value;

            if (!CfgEnabled.Value)
            {
                Logger.LogInfo("disabled by config; nothing patched.");
                return;
            }

            try
            {
                SpriteService.Log = Logger;
                SpriteService.Configure(Services.PluginDir, CfgTextureDir.Value, CfgPreload.Value,
                    CfgPreloadMaxPixels.Value, CfgPreloadMaxMB.Value,
                    CfgSweepInterval.Value, CfgDumpSpriteNames.Value);
            }
            catch (Exception e)
            {
                Logger.LogError("sprite service init failed: " + e);
                return;
            }

            if (!SpriteService.Active)
            {
                Logger.LogInfo("sprite patch inactive (no usable textures).");
                return;
            }

            try
            {
                var harmony = new Harmony(PluginInfo.SpriteGuid);
                int patched = ImageSpriteHooks.Install(harmony, Logger);
                Logger.LogInfo("sprite hooks installed: " + patched);
            }
            catch (Exception e)
            {
                Logger.LogError("sprite Harmony patch failed: " + e);
            }

            PluginHost.Ensure();
        }

        /// <summary>与文本插件同理：OnDestroy 里绝不能撤钩子（见 docs/architecture.md）。</summary>
        private void OnDestroy()
        {
            try
            {
                Logger.LogInfo("sprite plugin object destroyed by game; Harmony patches intentionally kept.");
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
