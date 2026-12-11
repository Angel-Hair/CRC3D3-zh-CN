using System;
using System.Collections.Generic;
using System.Reflection;
using BepInEx.Logging;
using Crc3d3.Zh.Plugin;
using HarmonyLib;

namespace Crc3d3.Zh.Kces.Hooks
{
    /// <summary>
    /// 打开编辑器的中文选项。
    ///
    /// 语言表本身是四列的，简中列一直存在（官方还填了几百条），真正堵住的是
    /// `Product.supportedSystemLanguageCode`：它把可选语言硬编码成日英两项，配置界面的
    /// 下拉框照它填充，`set_systemLanguageCode` 也照它校验，于是中文语言码会被改回 ja。
    ///
    /// 所以这里只做两件事：让那个列表多一个 `zh-CN`，让下拉框能显示它的名字。
    /// </summary>
    internal static class LanguageHooks
    {
        public const string ChineseCode = "zh-CN";

        private static bool _patched;
        private static bool _forced;
        private static bool _forceTried;

        /// <summary>强制切到简中；为 true 时由驱动点延迟执行一次。</summary>
        public static bool ForceOnStartup;

        public static void Install(Harmony harmony, ManualLogSource log)
        {
            if (_patched) return;

            int ok = 0;
            ok += PatchSupportedList(harmony, log);
            ok += PatchLanguageName(harmony, log);

            _patched = ok > 0;
            if (_patched) log.LogInfo("language: 中文选项已打开（" + ok + "/2 个补丁点）");
        }

        private static int PatchSupportedList(Harmony harmony, ManualLogSource log)
        {
            try
            {
                Type t = AccessTools.TypeByName("Product");
                MethodInfo m = t == null ? null : AccessTools.Method(t, "get_supportedSystemLanguageCode");
                if (m == null)
                {
                    log.LogWarning("language: Product.supportedSystemLanguageCode 没找到，中文选项打不开");
                    return 0;
                }
                var postfix = new HarmonyMethod(typeof(LanguageHooks).GetMethod(
                    "SupportedPostfix", BindingFlags.Static | BindingFlags.NonPublic));
                harmony.Patch(m, postfix: postfix);
                return 1;
            }
            catch (Exception e)
            {
                log.LogWarning("language: 支持列表补丁失败：" + e.Message);
                return 0;
            }
        }

        private static int PatchLanguageName(Harmony harmony, ManualLogSource log)
        {
            try
            {
                Type t = AccessTools.TypeByName("ConfigUIManager");
                MethodInfo m = t == null ? null : AccessTools.Method(t, "LanguageCodeToLanguageName");
                if (m == null)
                {
                    // 缺这个只会让下拉框显示 "zh-CN" 而不是"简体中文"，不影响功能
                    log.LogWarning("language: LanguageCodeToLanguageName 没找到，下拉框会显示语言码");
                    return 0;
                }
                var postfix = new HarmonyMethod(typeof(LanguageHooks).GetMethod(
                    "LanguageNamePostfix", BindingFlags.Static | BindingFlags.NonPublic));
                harmony.Patch(m, postfix: postfix);
                return 1;
            }
            catch (Exception e)
            {
                log.LogWarning("language: 语言名补丁失败：" + e.Message);
                return 0;
            }
        }

        private static void SupportedPostfix(ref List<string> __result)
        {
            try
            {
                if (__result == null) __result = new List<string>();
                for (int i = 0; i < __result.Count; i++)
                    if (string.Equals(__result[i], ChineseCode, StringComparison.OrdinalIgnoreCase))
                        return;
                __result.Add(ChineseCode);
            }
            catch
            {
            }
        }

        private static void LanguageNamePostfix(string __0, ref string __result)
        {
            if (!string.Equals(__0, ChineseCode, StringComparison.OrdinalIgnoreCase)) return;
            if (string.IsNullOrEmpty(__result) || string.Equals(__result, __0, StringComparison.OrdinalIgnoreCase))
                __result = "简体中文";
        }

        /// <summary>
        /// 把配置里的语言码真的切过去。走 GameMain.ConfigManager.system，改完调一次 Apply 落盘。
        /// 拿不到对象就放弃，让用户在配置界面手动选。
        /// </summary>
        public static void Tick()
        {
            if (_forced || _forceTried || !ForceOnStartup) return;
            _forceTried = true;
            try
            {
                object cfg = GetConfigManager();
                if (cfg == null)
                {
                    Services.Warn("language: 拿不到 ConfigManager，请在游戏内配置界面手动选「简体中文」");
                    return;
                }

                object sys = AccessTools.Property(cfg.GetType(), "system").GetValue(cfg, null);
                if (sys == null)
                {
                    Services.Warn("language: ConfigManager.system 为空，请手动选语言");
                    return;
                }

                string current = (string)AccessTools.Method(sys.GetType(), "get_systemLanguageCode")
                    .Invoke(sys, null);
                if (string.Equals(current, ChineseCode, StringComparison.OrdinalIgnoreCase))
                {
                    _forced = true;
                    Services.Info("language: 当前已是 " + ChineseCode);
                    return;
                }

                AccessTools.Method(sys.GetType(), "set_systemLanguageCode")
                    .Invoke(sys, new object[] { ChineseCode });
                AccessTools.Method(cfg.GetType(), "Apply").Invoke(cfg, null);
                _forced = true;
                Services.Info("language: 已切换到 " + ChineseCode);
            }
            catch (Exception e)
            {
                Services.Warn("language: 自动切中文失败（可在配置界面手动选）：" + e.Message);
            }
        }

        private static object GetConfigManager()
        {
            try
            {
                Type gm = AccessTools.TypeByName("GameMain");
                if (gm == null) return null;

                PropertyInfo p = AccessTools.Property(gm, "ConfigManager");
                if (p != null)
                {
                    if (p.GetMethod != null && p.GetMethod.IsStatic) return p.GetValue(null, null);
                    object inst = AccessTools.Property(gm, "Instance") != null
                        ? AccessTools.Property(gm, "Instance").GetValue(null, null)
                        : null;
                    if (inst != null) return p.GetValue(inst, null);
                }

                object single = AccessTools.Property(gm, "Instance") != null
                    ? AccessTools.Property(gm, "Instance").GetValue(null, null)
                    : null;
                if (single != null && p != null) return p.GetValue(single, null);
                return null;
            }
            catch
            {
                return null;
            }
        }
    }
}
