using System;
using System.Collections;
using Crc3d3.Zh.Core;
using Crc3d3.Zh.Fonts;
using Crc3d3.Zh.Hooks;
using UnityEngine;
using UnityEngine.SceneManagement;

namespace Crc3d3.Zh.Plugin
{
    /// <summary>
    /// 自带宿主：BepInEx 挂载插件的对象会被游戏切场景销毁，而 DontDestroyOnLoad 的
    /// 自有对象不会。场景事件、KAG 钩子重试、退出落盘都挂在这里。
    ///
    /// 字体初始化仍以 TMP_FontAsset.ReadFontAssetDefinition 为主触发（实测最可靠），
    /// 本宿主只做兜底，不改变原有策略。
    /// </summary>
    internal sealed class PluginHost : MonoBehaviour
    {
        private static PluginHost _instance;
        private float _nextKagRetry;
        private float _nextSweep;
        private int _retries;
        private const float SweepInterval = 2f;

        public static void Ensure()
        {
            if (_instance != null) return;
            try
            {
                var go = new GameObject("Crc3d3ZhHost");
                UnityEngine.Object.DontDestroyOnLoad(go);
                _instance = go.AddComponent<PluginHost>();
            }
            catch (Exception e)
            {
                Services.Warn("host create failed: " + e.Message);
            }
        }

        private void Awake()
        {
            _instance = this;
            DontDestroyOnLoad(gameObject);
            SceneManager.sceneLoaded += OnSceneLoaded;
            _nextKagRetry = Time.unscaledTime + 1f;
        }

        private void Start()
        {
            StartCoroutine(Boot());
        }

        private IEnumerator Boot()
        {
            // 等 TMP_Settings 与首批字体资产就绪
            for (int i = 0; i < 30; i++) yield return null;
            TryLateInit("boot");
        }

        private void Update()
        {
            // 兜底：驱动钩子没装上时，至少让预加载与周期扫描还能跑（Tick 内部按帧去重）
            if (Sprites.SpriteService.Active) Sprites.SpriteService.Tick();

            // 周期性补扫：运行时实例化的 UI（确认框、初始设定面板等）不会经过场景加载的
            // SweepAll，也不一定触发我们挂上的 OnEnable，只能靠轮询兜底。
            if (Services.Active && Time.unscaledTime >= _nextSweep)
            {
                _nextSweep = Time.unscaledTime + SweepInterval;
                try
                {
                    TmpTextHooks.SweepAll();
                    WriteStats();
                }
                catch
                {
                }
            }

            if (!Services.TranslateScript) return;
            if (HookInstaller.KagInstalled && HookInstaller.AnimInstalled) return;

            if (Time.unscaledTime < _nextKagRetry) return;
            _nextKagRetry = Time.unscaledTime + 1f;
            if (++_retries > 120)
            {
                Services.Warn("KAG/TextAnimation hook retries exhausted; script dialogue stays original.");
                return;
            }
            TryLateInit("tick");
        }

        private void OnSceneLoaded(Scene scene, LoadSceneMode mode)
        {
            try
            {
                FontService.EnsureInit("sceneLoaded");
                FontService.InjectIntoAllFonts();
                FontService.RefreshAllTexts();
                HookInstaller.TryInstallKag();
                if (Services.Active) TmpTextHooks.SweepAll();
                WriteStats();
            }
            catch (Exception e)
            {
                Services.Warn("sceneLoaded: " + e.Message);
            }
        }

        private void TryLateInit(string why)
        {
            try
            {
                HookInstaller.TryInstallKag();
                FontService.EnsureInit(why);
            }
            catch (Exception e)
            {
                Services.Warn("late init(" + why + "): " + e.Message);
            }
        }

        private void WriteStats()
        {
            try
            {
                Services.Diag.Dumped = Services.Dump.DumpedCount;
                Services.Diag.Suppressed = Services.Dump.SuppressedCount;
                Services.Diag.WriteJson(Services.PluginDir, Services.Catalog, PluginInfo.Version, Services.Enabled);
            }
            catch
            {
            }
        }

        private void OnApplicationQuit()
        {
            try
            {
                WriteStats();
                Services.Dump.Shutdown();
            }
            catch
            {
            }
        }
    }
}
