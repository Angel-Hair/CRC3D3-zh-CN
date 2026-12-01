using System;
using Crc3d3.Zh.Plugin;
using HarmonyLib;

namespace Crc3d3.Zh.Hooks
{
    /// <summary>KAG / TextAnimation 钩子的幂等安装器。类型没加载时由 Host 重试。</summary>
    internal static class HookInstaller
    {
        private static Harmony _harmony;

        public static bool KagInstalled { get { return KagScriptHooks.Installed; } }
        public static bool AnimInstalled { get { return TextAnimationHooks.Installed; } }

        public static void EnsureKagInstaller()
        {
            if (_harmony == null) _harmony = new Harmony("crc3d3.kaghooks");
        }

        public static bool TryInstallKag()
        {
            if (!Services.TranslateScript) return false;
            if (Services.Log == null) return false;
            if (KagInstalled && AnimInstalled) return true;

            EnsureKagInstaller();
            try
            {
                if (!KagInstalled && KagScriptHooks.TryInstall(_harmony, Services.Log))
                    Services.Info("KAG hook installed: KagScript.GetText");

                if (!AnimInstalled && TextAnimationHooks.TryInstall(_harmony, Services.Log))
                    Services.Info("animation hook installed: TextAnimation.StartAnimation");
            }
            catch (Exception e)
            {
                Services.Warn("hook install: " + e.Message);
            }
            return KagInstalled;
        }
    }
}
