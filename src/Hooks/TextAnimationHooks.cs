using System;
using System.Globalization;
using System.Reflection;
using BepInEx.Logging;
using Crc3d3.Zh.Plugin;
using HarmonyLib;

namespace Crc3d3.Zh.Hooks
{
    /// <summary>
    /// 对白显示兜底：AdvSystem.TextAnimation 负责打字机。
    /// StartAnimation 会把整行写进私有 _textInfo，之后每帧取前缀发给界面。
    /// 在 postfix 里把 _textInfo 换成译文，逐字动画从第一个字就是中文。
    ///
    /// 不直接用 prefix 改参数：Release 程序集可能没有参数名，Harmony 按名注入会失败。
    /// </summary>
    internal static class TextAnimationHooks
    {
        public static bool Installed { get; private set; }

        private static FieldInfo _textInfoField;
        private static MethodInfo _setDisplayText;
        private static PropertyInfo _textProperty;

        public static bool TryInstall(Harmony harmony, ManualLogSource log)
        {
            if (Installed) return true;
            if (!Services.TranslateScript) return false;

            try
            {
                Type type = AccessTools.TypeByName("AdvSystem.TextAnimation");
                if (type == null) return false;

                MethodInfo method = AccessTools.Method(type, "StartAnimation",
                    new[] { typeof(string), typeof(int) });
                if (method == null)
                {
                    log.LogWarning("TextAnimation.StartAnimation not found; animation hook skipped.");
                    return false;
                }

                _textInfoField = AccessTools.Field(type, "_textInfo");
                _setDisplayText = AccessTools.Method(type, "SetDisplayText", new[] { typeof(string) });
                _textProperty = AccessTools.Property(type, "text");

                if (_textInfoField == null || _textProperty == null)
                {
                    log.LogWarning("TextAnimation fields not found (_textInfo/text); animation hook skipped.");
                    return false;
                }

                var postfix = new HarmonyMethod(typeof(TextAnimationHooks).GetMethod(
                    "Postfix", BindingFlags.Static | BindingFlags.NonPublic));
                harmony.Patch(method, postfix: postfix);
                Installed = true;
                return true;
            }
            catch (Exception e)
            {
                log.LogWarning("TextAnimation hook failed: " + e.Message);
                return false;
            }
        }

        private static void Postfix(object __instance)
        {
            if (!Services.Active || !Services.TranslateScript || __instance == null) return;

            try
            {
                if (_textProperty == null) return;
                string current = _textProperty.GetValue(__instance, null) as string;
                if (string.IsNullOrEmpty(current)) return;

                string translated;
                if (!Services.Catalog.TryTranslate(current, out translated) || translated == current) return;

                _textInfoField.SetValue(__instance, new StringInfo(translated));

                // StartAnimation 内部已经发了第一个日文字；这里改成第一个中文字，避免闪一帧
                if (_setDisplayText != null)
                {
                    string first = FirstTextElement(translated);
                    if (first.Length > 0)
                        _setDisplayText.Invoke(__instance, new object[] { first });
                }

                Services.Dump.BeginLine(translated);
                Services.Diag.AnimLines++;
            }
            catch
            {
                // 兜底钩子失败不影响 KAG 主路径
            }
        }

        private static string FirstTextElement(string s)
        {
            try
            {
                var info = new StringInfo(s);
                if (info.LengthInTextElements > 0)
                    return info.SubstringByTextElements(0, 1);
            }
            catch
            {
            }
            return s.Length > 0 ? s.Substring(0, 1) : string.Empty;
        }
    }
}
