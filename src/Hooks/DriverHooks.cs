using System;
using System.Reflection;
using BepInEx.Logging;
using Crc3d3.Zh.Plugin;
using HarmonyLib;
using TMPro;
using UnityEngine;

namespace Crc3d3.Zh.Hooks
{
    /// <summary>
    /// 与"宿主对象"无关的驱动点。
    ///
    /// 实测本作切场景会把我们的 DontDestroyOnLoad 宿主一起收掉：Harmony 钩子还活着
    /// （对白照常翻译），但宿主的 Update / sceneLoaded 再也不跑，于是
    /// 运行时实例化的 UI 再也没被扫描过——表现就是"对话是中文、弹窗和设定面板全是日文"。
    ///
    /// 这里改挂到游戏自己的每帧方法上：
    ///   1. GameMain.Update        —— 游戏主循环，一定存在
    ///   2. TMP_UpdateManager.OnCameraPreCull —— TMP 每帧的渲染前回调，作备份
    /// 每 2 秒做一次全量扫描；顺便把被销毁的宿主补回来，让 sceneLoaded 恢复。
    /// </summary>
    internal static class DriverHooks
    {
        private const float Interval = 2f;
        private static float _next;
        private static int _ticks;

        public static bool Installed { get; private set; }

        public static void Install(Harmony harmony, ManualLogSource log)
        {
            if (Installed) return;
            int patched = 0;

            try
            {
                Type t = AccessTools.TypeByName("GameMain");
                if (t != null)
                {
                    MethodInfo m = AccessTools.Method(t, "Update", Type.EmptyTypes);
                    if (m != null && Patch(harmony, m, "Postfix", log)) patched++;
                    else log.LogWarning("GameMain.Update not found; falling back to TMP driver only.");
                }
                else
                {
                    log.LogWarning("GameMain not found; falling back to TMP driver only.");
                }
            }
            catch (Exception e)
            {
                log.LogWarning("GameMain driver patch failed: " + e.Message);
            }

            try
            {
                MethodInfo m = AccessTools.Method(typeof(TMP_UpdateManager), "OnCameraPreCull", Type.EmptyTypes);
                if (m != null && Patch(harmony, m, "Postfix", log)) patched++;
            }
            catch (Exception e)
            {
                log.LogWarning("TMP driver patch failed: " + e.Message);
            }

            Installed = patched > 0;
            log.LogInfo("periodic driver installed: " + patched + " point(s)");
        }

        private static bool Patch(Harmony harmony, MethodInfo target, string postfixName, ManualLogSource log)
        {
            try
            {
                var postfix = new HarmonyMethod(typeof(DriverHooks).GetMethod(
                    postfixName, BindingFlags.Static | BindingFlags.NonPublic));
                harmony.Patch(target, postfix: postfix);
                return true;
            }
            catch (Exception e)
            {
                log.LogWarning("driver patch failed " + target.DeclaringType + "." + target.Name + ": " + e.Message);
                return false;
            }
        }

        private static void Postfix()
        {
            try
            {
                float now = Time.unscaledTime;
                if (now < _next) return;
                _next = now + Interval;

                // 宿主被场景收掉时补一个，让 sceneLoaded（字体刷新、KAG 重试）恢复
                PluginHost.Ensure();

                if (!Services.Active) return;

                TmpTextHooks.SweepAll();
                _ticks++;

                // 宿主被收掉后字体服务也失去场景刷新，这里补一次（EnsureInit 幂等）
                if (_ticks % 5 == 0)
                {
                    try
                    {
                        Fonts.FontService.EnsureInit("driver");
                        Fonts.FontService.InjectIntoAllFonts();
                    }
                    catch
                    {
                    }
                }

                // 每 15 次（约 30 秒）落一次盘，便于观察实时状态
                if (_ticks % 15 == 0)
                {
                    Services.Diag.Dumped = Services.Dump.DumpedCount;
                    Services.Diag.Suppressed = Services.Dump.SuppressedCount;
                    Services.Diag.WriteJson(Services.PluginDir, Services.Catalog,
                        PluginInfo.Version, Services.Enabled);
                }
            }
            catch
            {
                // 驱动点里的异常绝不能影响游戏
            }
        }
    }
}
