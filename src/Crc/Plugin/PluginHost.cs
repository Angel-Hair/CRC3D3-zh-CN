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
        private static int _hostsCreated;
        private static bool _sceneLoadedHooked;

        private float _nextKagRetry;
        private int _retries;

        /// <summary>历史创建过的宿主对象数。切场景被销毁后由 DriverHooks 补建，会 +1。</summary>
        public static int HostsCreated { get { return _hostsCreated; } }

        public static void Ensure()
        {
            if (_instance != null) return;
            try
            {
                var go = new GameObject("Crc3d3ZhHost");
                UnityEngine.Object.DontDestroyOnLoad(go);
                _instance = go.AddComponent<PluginHost>();
                _hostsCreated++;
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

            // SceneManager.sceneLoaded 是静态事件：宿主被场景销毁后，它上面仍然留着指向
            // 已销毁实例的委托，而 OnSceneLoaded 里调用的全是静态方法（字体注入、刷新、
            // 补扫），所以僵尸宿主照样会跑完 —— 切一次场景就跑 N 份全量刷新，N 随宿主
            // 重建次数增长。改成静态处理器 + 只订阅一次，彻底断掉这个放大器。
            if (!_sceneLoadedHooked)
            {
                SceneManager.sceneLoaded += OnSceneLoaded;
                _sceneLoadedHooked = true;
            }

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

            // 插件是在首场景加载过程中才挂上的，那批文本的 OnEnable 早于钩子安装，
            // 必须在这里同步补一遍，否则标题画面会一直是日文（直到下一轮周期补扫）。
            if (Services.Active) TmpTextHooks.SweepNow("boot");
        }

        private void Update()
        {
            // 兜底：驱动钩子没装上时，至少让预加载与周期扫描还能跑（Tick 内部按帧去重）
            if (Sprites.SpriteService.Active) Sprites.SpriteService.Tick();

            // 文本分帧增量扫描。DriverHooks 每帧也会调一次，靠 frameCount 去重。
            TmpTextHooks.Tick();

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

        private static void OnSceneLoaded(Scene scene, LoadSceneMode mode)
        {
            try
            {
                // 新场景的对象全是新实例：先作废扫描缓存与实例记忆
                TmpTextHooks.InvalidateScan();

                FontService.EnsureInit("sceneLoaded");
                FontService.InjectIntoAllFonts();

                // 场景加载后立刻补齐译文，再统一重排字形（只有字形表变化时才真跑）
                if (Services.Active) TmpTextHooks.SweepNow("sceneLoaded");
                FontService.RefreshAllTexts(false);

                HookInstaller.TryInstallKag();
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

        internal static void WriteStats()
        {
            try
            {
                Services.Diag.Dumped = Services.Dump.DumpedCount;
                Services.Diag.Suppressed = Services.Dump.SuppressedCount;
                Services.Diag.Hosts = _hostsCreated;
                Services.Diag.WriteJson(Services.PluginDir, Services.Catalog, PluginInfo.Version, Services.Enabled);

                // frameMaxMs 是「上一次写盘到现在」这段窗口里的最差帧，写盘后重新统计
                Services.Diag.FrameMaxMs = 0f;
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
