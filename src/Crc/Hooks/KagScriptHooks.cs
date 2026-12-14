using System;
using System.Reflection;
using BepInEx.Logging;
using Crc3d3.Zh.Plugin;
using HarmonyLib;

namespace Crc3d3.Zh.Hooks
{
    /// <summary>
    /// 剧情对白的第一入口：KAG 原生层取当前行原文。
    /// 此时 [HF] 还没被替换成人名，译文可以原样保留占位符交给游戏替换。
    /// 这是对白能逐字显示中文的前提——只拦 TMP set_text 的话，
    /// 打字机每帧发出去的都是日文前缀，只有整句结束才会命中。
    ///
    /// KagScript 在 Com3d2Native.dll，不保证启动时已加载，所以用反射安装并由 Host 重试。
    /// </summary>
    internal static class KagScriptHooks
    {
        public static bool Installed { get; private set; }

        public static bool TryInstall(Harmony harmony, ManualLogSource log)
        {
            if (Installed) return true;
            if (!Services.TranslateScript) return false;

            try
            {
                Type type = AccessTools.TypeByName("KagScript");
                if (type == null) return false;

                MethodInfo method = AccessTools.Method(type, "GetText", Type.EmptyTypes);
                if (method == null)
                {
                    log.LogWarning("KagScript.GetText not found; script dialogue hook skipped.");
                    return false;
                }

                var postfix = new HarmonyMethod(typeof(KagScriptHooks).GetMethod(
                    "Postfix", BindingFlags.Static | BindingFlags.NonPublic));
                harmony.Patch(method, postfix: postfix);
                Installed = true;
                return true;
            }
            catch (Exception e)
            {
                log.LogWarning("KagScript hook failed: " + e.Message);
                return false;
            }
        }

        private static void Postfix(ref string __result)
        {
            if (!Services.Active) return;

            try
            {
                // 每次 GetText 都是一条新剧本行：先结束上一行的逐字帧抑制窗口，
                // 否则未命中译文的新行会继承旧窗口，把前缀相同的真实缺口一并吞掉。
                Services.Dump.EndLine();

                if (!Services.TranslateScript || string.IsNullOrEmpty(__result)) return;

                string translated;
                if (!Services.Catalog.TryTranslate(__result, out translated) || translated == __result) return;

                // 本行已有译文：开启抑制窗口，后面的逐字帧不再当“未译”写盘
                Services.Dump.BeginLine(translated);
                Services.Diag.KagLines++;
                __result = translated;
            }
            catch
            {
                // 钩子里的异常不能影响剧本执行
            }
        }
    }
}
