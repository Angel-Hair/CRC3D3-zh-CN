using System;
using System.Reflection;
using BepInEx.Logging;
using Crc3d3.Zh.Hooks;
using Crc3d3.Zh.Kces.Fonts;
using Crc3d3.Zh.Kces.Hooks;
using Crc3d3.Zh.Plugin;
using HarmonyLib;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace Crc3d3.Zh.Kces
{
    /// <summary>
    /// 编辑器侧的驱动点。
    ///
    /// 本体那边踩过坑：BepInEx 挂的插件对象会被切场景销毁，所以补扫挂到了游戏自己的
    /// 每帧方法上，还要额外补建宿主对象。编辑器这边更省事——本插件不建任何 GameObject，
    /// 只订阅静态事件、只挂 Harmony，界面重刷就不依赖任何会被销毁的实例。
    ///
    /// 驱动点两个，互为备份：
    ///   1. GameMain.Update              游戏主循环
    ///   2. Canvas.willRenderCanvases    静态事件，主循环钩子没装上时兜底
    /// 帧内去重，两个都跑也只执行一次。
    /// </summary>
    internal static class KcesDriver
    {
        private static int _lastFrame = -1;
        private static bool _booted;
        private static bool _sceneHooked;
        private static float _next;
        private static int _ticks;

        public static bool Installed { get; private set; }

        public static void Install(Harmony harmony, ManualLogSource log)
        {
            int patched = 0;
            try
            {
                Type t = AccessTools.TypeByName("GameMain");
                MethodInfo m = t == null ? null : AccessTools.Method(t, "Update", Type.EmptyTypes);
                if (m != null)
                {
                    var postfix = new HarmonyMethod(typeof(KcesDriver).GetMethod(
                        "Postfix", BindingFlags.Static | BindingFlags.NonPublic));
                    harmony.Patch(m, postfix: postfix);
                    patched++;
                }
                else
                {
                    log.LogWarning("driver: GameMain.Update 没找到，改用 Canvas 事件驱动");
                }
            }
            catch (Exception e)
            {
                log.LogWarning("driver: GameMain 补丁失败：" + e.Message);
            }

            try
            {
                Canvas.willRenderCanvases += OnWillRenderCanvases;
                patched++;
            }
            catch (Exception e)
            {
                log.LogWarning("driver: Canvas 事件订阅失败：" + e.Message);
            }

            try
            {
                if (!_sceneHooked)
                {
                    SceneManager.sceneLoaded += OnSceneLoaded;
                    _sceneHooked = true;
                }
            }
            catch (Exception e)
            {
                log.LogWarning("driver: 场景事件订阅失败：" + e.Message);
            }

            Installed = patched > 0;
            log.LogInfo("driver: 驱动点 " + patched + " 个");
        }

        private static void Postfix()
        {
            Tick();
        }

        private static void OnWillRenderCanvases()
        {
            Tick();
        }

        /// <summary>切场景后实例全换：字体记忆作废，文本扫描缓存也作废。</summary>
        private static void OnSceneLoaded(Scene scene, LoadSceneMode mode)
        {
            try
            {
                LegacyFontService.Invalidate();
                TmpTextHooks.InvalidateScan();
                if (!_booted) return;

                LegacyFontService.SweepAll();
                if (Services.Active) TmpTextHooks.SweepNow("sceneLoaded");
            }
            catch (Exception e)
            {
                Services.Warn("sceneLoaded: " + e.Message);
            }
        }

        private static void Tick()
        {
            if (_lastFrame == Time.frameCount) return;
            _lastFrame = Time.frameCount;

            try
            {
                if (!_booted) Boot();
                TmpTextHooks.Tick();

                float now = Time.unscaledTime;
                if (now < _next) return;
                _next = now + 2f;

                LanguageHooks.Tick();
                if (++_ticks % 15 == 0) WriteStats();
            }
            catch
            {
                // 驱动点里的异常绝不能影响游戏
            }
        }

        private static void Boot()
        {
            // 等编译着色器/加载字体那几帧过去，太早拿不到界面对象
            if (Time.frameCount < 30) return;
            _booted = true;

            if (LegacyFontService.EnsureFont())
            {
                int n = LegacyFontService.SweepAll();
                Services.Info("font: 启动时替换 " + n + " 个 Text");
            }

            if (Services.Active) TmpTextHooks.SweepNow("boot");
            WriteStats();
        }

        public static void WriteStats()
        {
            try
            {
                Services.Diag.Dumped = Services.Dump.DumpedCount;
                Services.Diag.Suppressed = Services.Dump.SuppressedCount;
                Services.Diag.WriteJson(Services.PluginDir, Services.Catalog, KcesInfo.Version, Services.Enabled);
                Services.Diag.FrameMaxMs = 0f;
            }
            catch
            {
            }
        }
    }
}
