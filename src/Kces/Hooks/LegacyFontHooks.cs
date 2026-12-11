using System;
using System.Reflection;
using BepInEx.Logging;
using Crc3d3.Zh.Kces.Fonts;
using Crc3d3.Zh.Plugin;
using HarmonyLib;
using UnityEngine.UI;

namespace Crc3d3.Zh.Kces.Hooks
{
    /// <summary>
    /// 字体替换的触发点。和界面贴图同源的问题：预制体里的静态文本是反序列化直接渲染的，
    /// 不走任何 setter，所以主路径是组件启用；启动与切场景后再整体补一遍。
    /// </summary>
    internal static class LegacyFontHooks
    {
        public static bool Installed { get; private set; }

        public static void Install(Harmony harmony, ManualLogSource log)
        {
            if (Installed) return;
            try
            {
                MethodInfo m = AccessTools.Method(typeof(Text), "OnEnable");
                if (m != null)
                {
                    var postfix = new HarmonyMethod(typeof(LegacyFontHooks).GetMethod(
                        "OnEnablePostfix", BindingFlags.Static | BindingFlags.NonPublic));
                    harmony.Patch(m, postfix: postfix);
                    Installed = true;
                }
                else
                {
                    log.LogWarning("font: Text.OnEnable 没找到，只能靠补扫换字体");
                }
            }
            catch (Exception e)
            {
                log.LogWarning("font: 钩子安装失败：" + e.Message);
            }
        }

        private static void OnEnablePostfix(Text __instance)
        {
            if (!LegacyFontService.Active || __instance == null) return;
            try
            {
                LegacyFontService.ApplyTo(__instance);
            }
            catch
            {
            }
        }
    }
}
