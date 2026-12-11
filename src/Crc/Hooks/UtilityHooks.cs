using System;
using System.Reflection;
using BepInEx.Logging;
using Crc3d3.Zh.Plugin;
using HarmonyLib;

namespace Crc3d3.Zh.Hooks
{
    /// <summary>
    /// 人名替换前的钩子。
    ///
    /// 译文表里含 `[HF]` 的行是按"占位符原样"存的，游戏会在显示前把 `[HF]` 换成人名。
    /// 主线对白走 `KagScript.GetText`，我们的钩子在替换前，没问题；但角色好感/恋爱场景的
    /// 旁白和选项走的是别的入口（`Utility.GetLocalizationStringFromScriptText`、
    /// `TagChoicesSet` 等），等文本到 TMP 时 `[HF]` 已经变成「心」这类人名，
    /// 与表里的键对不上，于是整句保持日文。
    ///
    /// `ReplaceCharaName` 是所有这些入口的共同前置，在它之前替换即可覆盖。
    /// </summary>
    internal static class UtilityHooks
    {
        public static bool Installed { get; private set; }

        public static void Install(Harmony harmony, ManualLogSource log)
        {
            if (Installed) return;
            try
            {
                Type t = AccessTools.TypeByName("AdvSystem.Utility");
                if (t == null)
                {
                    log.LogWarning("AdvSystem.Utility not found; name-placeholder hook skipped.");
                    return;
                }

                MethodInfo m = AccessTools.Method(t, "ReplaceCharaName", new[] { typeof(string) });
                if (m == null)
                {
                    log.LogWarning("Utility.ReplaceCharaName(string) not found; hook skipped.");
                    return;
                }

                var prefix = new HarmonyMethod(typeof(UtilityHooks).GetMethod(
                    "Prefix", BindingFlags.Static | BindingFlags.NonPublic));
                harmony.Patch(m, prefix: prefix);
                Installed = true;
                log.LogInfo("name-placeholder hook installed: Utility.ReplaceCharaName");
            }
            catch (Exception e)
            {
                log.LogWarning("Utility hook failed: " + e.Message);
            }
        }

        private static void Prefix(ref string __0)
        {
            if (!Services.Active || !Services.TranslateScript) return;
            if (string.IsNullOrEmpty(__0)) return;

            try
            {
                string translated;
                if (!Services.Catalog.TryTranslate(__0, out translated) || translated == __0) return;

                Services.Dump.BeginLine(translated);
                Services.Diag.SubstLines++;
                __0 = translated;
            }
            catch
            {
                // 钩子里的异常不能影响剧本执行
            }
        }
    }
}
