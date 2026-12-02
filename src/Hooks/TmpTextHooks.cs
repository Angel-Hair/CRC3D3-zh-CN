using System;
using System.Collections.Generic;
using System.Reflection;
using System.Text;
using BepInEx.Logging;
using Crc3d3.Zh.Plugin;
using HarmonyLib;
using TMPro;
using UnityEngine;

namespace Crc3d3.Zh.Hooks
{
    /// <summary>
    /// TMP / UGUI 文本入口钩子。覆盖：
    ///   set_text、SetText(string)、SetText(StringBuilder)、SetCharArray、OnEnable
    /// 预置体里的静态文本不走 set_text，所以 OnEnable 与 SweepAll 必须保留。
    /// </summary>
    internal static class TmpTextHooks
    {
        /// <summary>
        /// 重入深度。旧版是一个 bool：只要在 SweepAll/OnEnable 自己的写入窗口里，
        /// 游戏顺手设置的任何文本都会被整个跳过——既不翻译也不进 dump，
        /// 于是"界面永远是日文且 dump 里查不到"，极难排查。
        /// 改成深度计数后，嵌套调用照常处理，只用它挡住病态递归。
        /// </summary>
        [ThreadStatic] private static int _depth;

        private const int MaxDepth = 8;

        public static int Install(Harmony harmony, ManualLogSource log)
        {
            int patched = 0;

            patched += PatchSetter(harmony, typeof(TMP_Text), "set_text", "TmpSetterPrefix", log);
            patched += PatchSetter(harmony, typeof(UnityEngine.UI.Text), "set_text", "UguiSetterPrefix", log);

            patched += PatchOnEnable(harmony, typeof(TextMeshProUGUI), "OnEnableTmpPostfix", log);
            patched += PatchOnEnable(harmony, typeof(TextMeshPro), "OnEnableTmpPostfix", log);
            patched += PatchOnEnable(harmony, typeof(UnityEngine.UI.Text), "OnEnableUguiPostfix", log);

            int setTextString = 0;
            int setTextBuilder = 0;
            int setTextChars = 0;
            try
            {
                foreach (var m in AccessTools.GetDeclaredMethods(typeof(TMP_Text)))
                {
                    if (m.Name != "SetText" || m.GetParameters().Length == 0) continue;
                    var ps = m.GetParameters();
                    if (ps[0].ParameterType == typeof(string))
                    {
                        string prefixName = ps[0].Name == "sourceText" ? "SetTextSourcePrefix" : "SetTextPrefix";
                        if (Patch(harmony, m, prefixName, log)) setTextString++;
                    }
                    else if (ps[0].ParameterType == typeof(StringBuilder))
                    {
                        if (Patch(harmony, m, "SetTextBuilderPrefix", log)) setTextBuilder++;
                    }
                    else if (ps[0].ParameterType == typeof(char[]))
                    {
                        // 这两个重载以前漏了：SetText(char[]) 与 SetText(char[], int, int)
                        string prefixName = ps.Length >= 3
                            ? "SetTextCharArrayRangePrefix"
                            : "SetTextCharArrayPrefix";
                        if (Patch(harmony, m, prefixName, log)) setTextChars++;
                    }
                }
            }
            catch (Exception e)
            {
                log.LogWarning("SetText overload patching failed: " + e.Message);
            }

            int charArrays = 0;
            try
            {
                foreach (var m in AccessTools.GetDeclaredMethods(typeof(TMP_Text)))
                {
                    if (m.Name != "SetCharArray") continue;
                    var ps = m.GetParameters();
                    if (ps.Length < 3 || ps[0].ParameterType != typeof(char[])) continue;
                    if (Patch(harmony, m, "SetCharArrayPrefix", log)) charArrays++;
                }
            }
            catch (Exception e)
            {
                log.LogWarning("SetCharArray patching failed: " + e.Message);
            }

            log.LogInfo(string.Format(
                "TMP hook detail: setters={0}, SetText(string)={1}, SetText(StringBuilder)={2}, " +
                "SetText(char[])={3}, SetCharArray={4}",
                patched, setTextString, setTextBuilder, setTextChars, charArrays));
            return patched + setTextString + setTextBuilder + setTextChars + charArrays;
        }

        private static int PatchSetter(Harmony harmony, Type type, string methodName, string prefixName, ManualLogSource log)
        {
            try
            {
                var target = AccessTools.DeclaredMethod(type, methodName);
                if (target == null)
                {
                    log.LogWarning("method not found: " + type.Name + "." + methodName);
                    return 0;
                }
                return Patch(harmony, target, prefixName, log) ? 1 : 0;
            }
            catch (Exception e)
            {
                log.LogWarning("patch failed " + type.Name + "." + methodName + ": " + e.Message);
                return 0;
            }
        }

        private static int PatchOnEnable(Harmony harmony, Type type, string postfixName, ManualLogSource log)
        {
            try
            {
                var target = AccessTools.Method(type, "OnEnable");
                if (target == null)
                {
                    log.LogWarning("OnEnable not found: " + type.Name);
                    return 0;
                }
                var postfix = new HarmonyMethod(typeof(TmpTextHooks).GetMethod(
                    postfixName, BindingFlags.Static | BindingFlags.NonPublic));
                harmony.Patch(target, postfix: postfix);
                return 1;
            }
            catch (Exception e)
            {
                log.LogWarning("OnEnable patch failed " + type.Name + ": " + e.Message);
                return 0;
            }
        }

        private static bool Patch(Harmony harmony, MethodBase target, string prefixName, ManualLogSource log)
        {
            try
            {
                var prefix = new HarmonyMethod(typeof(TmpTextHooks).GetMethod(
                    prefixName, BindingFlags.Static | BindingFlags.NonPublic));
                harmony.Patch(target, prefix);
                return true;
            }
            catch (Exception e)
            {
                log.LogWarning("patch failed " + target.Name + "/" + prefixName + ": " + e.Message);
                return false;
            }
        }

        // ------------------------------------------------------------ 实际替换

        private static void Translate(ref string value)
        {
            if (!Services.Active || value == null) return;

            string original = value;
            if (_depth < MaxDepth)
            {
                _depth++;
                try
                {
                    Services.Diag.Lookups++;

                    string translated;
                    if (Services.Catalog.TryTranslate(original, out translated) && translated != original)
                    {
                        Services.Dump.LogReplacement(original, translated);
                        value = translated;
                        // 这一行已经是中文了；随后的打字机帧不该再当"未译"写盘
                        Services.Dump.BeginLine(translated);
                        Services.Diag.UiHits++;
                        return;
                    }
                }
                catch
                {
                    // 任何异常都不能影响游戏
                }
                finally
                {
                    _depth--;
                }
            }
            else
            {
                Services.Diag.DepthSkips++;
            }

            // 未命中（或被深度上限挡下）都要留痕：只靠这一条才能判断
            // “界面是日文”到底是没译文、还是钩子根本没被调用。
            try
            {
                Services.Dump.MaybeDump(original, Services.Catalog.ContainsValue(original));
            }
            catch
            {
            }
        }

        internal static void TmpSetterPrefix(ref string value) { Translate(ref value); }
        internal static void UguiSetterPrefix(ref string value) { Translate(ref value); }
        internal static void SetTextPrefix(ref string text) { Translate(ref text); }
        internal static void SetTextSourcePrefix(ref string sourceText) { Translate(ref sourceText); }

        internal static void SetTextBuilderPrefix(ref StringBuilder sourceText)
        {
            if (sourceText == null || !Services.Active || _depth >= MaxDepth) return;
            try
            {
                _depth++;
                Services.Diag.Lookups++;
                string current = sourceText.ToString();
                if (current.Length == 0) return;

                string translated;
                if (Services.Catalog.TryTranslate(current, out translated) && translated != current)
                {
                    Services.Dump.LogReplacement(current, translated);
                    sourceText = new StringBuilder(translated);
                    Services.Diag.UiHits++;
                }
                else
                {
                    Services.Dump.MaybeDump(current, Services.Catalog.ContainsValue(current));
                }
            }
            catch
            {
            }
            finally
            {
                _depth--;
            }
        }

        /// <summary>TMP 内部高频路径；富文本与输入框会走这里。</summary>
        internal static void SetCharArrayPrefix(ref char[] sourceText, ref int start, ref int length)
        {
            if (sourceText == null || !Services.Active || _depth >= MaxDepth) return;
            try
            {
                _depth++;
                Services.Diag.Lookups++;
                if (start < 0) start = 0;
                if (length < 0) length = 0;
                if (start + length > sourceText.Length)
                    length = Math.Max(0, sourceText.Length - start);

                string current = new string(sourceText, start, length);
                if (current.Length == 0) return;

                string translated;
                if (Services.Catalog.TryTranslate(current, out translated) && translated != current)
                {
                    Services.Dump.LogReplacement(current, translated);
                    sourceText = translated.ToCharArray();
                    start = 0;
                    length = sourceText.Length;
                    Services.Diag.UiHits++;
                }
                else
                {
                    Services.Dump.MaybeDump(current, Services.Catalog.ContainsValue(current));
                }
            }
            catch
            {
            }
            finally
            {
                _depth--;
            }
        }

        /// <summary>SetText(char[])：与 SetCharArray 不同，它是独立的重载，之前漏掉了。</summary>
        internal static void SetTextCharArrayPrefix(ref char[] __0)
        {
            if (__0 == null) return;
            int start = 0;
            int length = __0.Length;
            SetCharArrayPrefix(ref __0, ref start, ref length);
        }

        /// <summary>SetText(char[], int, int)。</summary>
        internal static void SetTextCharArrayRangePrefix(ref char[] __0, ref int __1, ref int __2)
        {
            SetCharArrayPrefix(ref __0, ref __1, ref __2);
        }

        // ------------------------------------------------------------ 启用/扫描

        internal static void OnEnableTmpPostfix(TMP_Text __instance)
        {
            if (__instance == null) return;
            Reapply(__instance, delegate (TMP_Text x) { return x.text; },
                delegate (TMP_Text x, string v) { x.text = v; });
        }

        internal static void OnEnableUguiPostfix(UnityEngine.UI.Text __instance)
        {
            if (__instance == null) return;
            Reapply(__instance, delegate (UnityEngine.UI.Text x) { return x.text; },
                delegate (UnityEngine.UI.Text x, string v) { x.text = v; });
        }

        private static void Reapply<T>(T target, Func<T, string> get, Action<T, string> set) where T : class
        {
            if (!Services.Active) return;
            try
            {
                Services.Diag.Lookups++;
                string current = get(target);
                if (string.IsNullOrEmpty(current)) return;

                string translated;
                if (!Services.Catalog.TryTranslate(current, out translated) || translated == current)
                {
                    // 未命中也记录：预置体里的静态菜单文本从不经过 set_text，只能靠这里收进 dump
                    Services.Dump.MaybeDump(current, Services.Catalog.ContainsValue(current));
                    return;
                }

                Services.Dump.LogReplacement(current, translated);
                set(target, translated);
                Services.Dump.BeginLine(translated);
                Services.Diag.UiHits++;
            }
            catch
            {
            }
        }

        /// <summary>场景加载后的兜底扫描：补上任何没被上面几种钩子拦到的设置路径。</summary>
        public static void SweepAll()
        {
            if (!Services.Active) return;
            int fixedCount = 0;
            try
            {
                var tmp = Resources.FindObjectsOfTypeAll<TMP_Text>();
                for (int i = 0; i < tmp.Length; i++)
                {
                    var t = tmp[i];
                    if (t == null) continue;
                    Services.Diag.Lookups++;
                    string current = t.text;
                    if (string.IsNullOrEmpty(current)) continue;
                    string translated;
                    if (!Services.Catalog.TryTranslate(current, out translated) || translated == current)
                    {
                        Services.Dump.MaybeDump(current, Services.Catalog.ContainsValue(current));
                        continue;
                    }
                    try
                    {
                        Services.Dump.LogReplacement(current, translated);
                        t.text = translated;
                        fixedCount++;
                        Services.Diag.UiHits++;
                    }
                    catch
                    {
                    }
                }

                var ugui = Resources.FindObjectsOfTypeAll<UnityEngine.UI.Text>();
                for (int i = 0; i < ugui.Length; i++)
                {
                    var t = ugui[i];
                    if (t == null) continue;
                    Services.Diag.Lookups++;
                    string current = t.text;
                    if (string.IsNullOrEmpty(current)) continue;
                    string translated;
                    if (!Services.Catalog.TryTranslate(current, out translated) || translated == current)
                    {
                        Services.Dump.MaybeDump(current, Services.Catalog.ContainsValue(current));
                        continue;
                    }
                    try
                    {
                        Services.Dump.LogReplacement(current, translated);
                        t.text = translated;
                        fixedCount++;
                        Services.Diag.UiHits++;
                    }
                    catch
                    {
                    }
                }
            }
            catch
            {
            }

            if (fixedCount > 0 && TextPlugin.Verbose)
                Services.Info("sweep: translated " + fixedCount + " missed text(s).");
        }
    }
}
