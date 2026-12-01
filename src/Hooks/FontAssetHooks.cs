using System;
using Crc3d3.Zh.Fonts;
using HarmonyLib;
using TMPro;

namespace Crc3d3.Zh.Hooks
{
    /// <summary>
    /// 字体资产初始化钩子。这是本作最可靠的初始化时机：
    /// 任何文本渲染之前必然先初始化字体。InitRoutine/Update 在本作不可靠，已删。
    /// </summary>
    [HarmonyPatch(typeof(TMP_FontAsset), nameof(TMP_FontAsset.ReadFontAssetDefinition))]
    internal static class FontAssetHooks
    {
        [HarmonyPostfix]
        private static void Postfix(TMP_FontAsset __instance)
        {
            try
            {
                FontService.EnsureInit("ReadFontAssetDefinition");
                FontService.TryAttachPerFontFallback(__instance);
                HookInstaller.TryInstallKag();
            }
            catch
            {
                // 绝不能让字体钩子把游戏搞崩
            }
        }
    }
}
