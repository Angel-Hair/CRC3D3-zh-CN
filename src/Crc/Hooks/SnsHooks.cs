using System;
using System.Reflection;
using BepInEx.Logging;
using Crc3d3.Zh.Core;
using Crc3d3.Zh.Plugin;
using HarmonyLib;

namespace Crc3d3.Zh.Hooks
{
    /// <summary>
    /// SNS 文本必须在折行前翻译。
    ///
    /// SNSUIManager.LineBreakText 会把动态正文、评论、通知和话题获取提示按每 20 字插入
    /// 一个换行，之后才交给 TMP。译文表存的是原文，运行时字符串一旦带换行就永远查不到，
    /// 实机表现就是"界面是中文、SNS 正文和评论还是日文"。
    ///
    /// 在 LineBreakText 前先替换成中文，再让游戏按同样规则折行：既覆盖它的全部四个调用点，
    /// 又让 SNSPostItem.GetLineCount 继续用 (长度 - 1) / 20 摆图片和操作栏，布局不会错位。
    /// </summary>
    internal static class SnsHooks
    {
        public static bool Installed { get; private set; }

        public static bool Install(Harmony harmony, ManualLogSource log)
        {
            if (Installed) return true;
            try
            {
                Type type = AccessTools.TypeByName("CRC.UI.SNS.SNSUIManager");
                if (type == null)
                {
                    log.LogWarning("SNS hook skipped: CRC.UI.SNS.SNSUIManager not found.");
                    return false;
                }

                MethodInfo method = AccessTools.Method(type, "LineBreakText", new[] { typeof(string) });
                if (method == null)
                {
                    log.LogWarning("SNS hook skipped: SNSUIManager.LineBreakText(string) not found.");
                    return false;
                }

                var prefix = new HarmonyMethod(typeof(SnsHooks).GetMethod(
                    "LineBreakTextPrefix", BindingFlags.Static | BindingFlags.NonPublic));
                harmony.Patch(method, prefix: prefix);
                Installed = true;
                log.LogInfo("SNS hook installed: SNSUIManager.LineBreakText");
                return true;
            }
            catch (Exception e)
            {
                log.LogWarning("SNS hook failed: " + e.Message);
                return false;
            }
        }

        /// <summary>__0 是折行前的 SNS 原文；替换后原方法继续按中文长度折行。</summary>
        private static void LineBreakTextPrefix(ref string __0)
        {
            if (!Services.Active || string.IsNullOrEmpty(__0)) return;
            try
            {
                string translated;
                if (!SnsText.TryTranslate(Services.Catalog, __0, out translated)) return;
                if (string.Equals(translated, __0, StringComparison.Ordinal)) return;

                __0 = translated;
                Services.Diag.SnsHits++;
            }
            catch
            {
                // 钩子里的异常不能影响 SNS 界面
            }
        }
    }
}
