using System;
using System.Reflection;
using BepInEx.Logging;
using Crc3d3.Zh.Sprites;
using HarmonyLib;
using UnityEngine;
using UnityEngine.UI;

namespace Crc3d3.Zh.Hooks
{
    /// <summary>
    /// Image 的贴图替换钩子。
    ///
    /// 预制体里的 sprite 是反序列化直接写字段的，不走 set_sprite，所以
    /// Image.OnEnable 是主路径；按钮高亮/按下态由 Selectable 改 overrideSprite，
    /// 所以 set_sprite / set_overrideSprite 都要拦；Animation 改属性走
    /// OnDidApplyAnimationProperties。周期全量扫描只作兜底（默认 10 秒）。
    /// </summary>
    internal static class ImageSpriteHooks
    {
        public static int Install(Harmony harmony, ManualLogSource log)
        {
            int patched = 0;

            patched += Patch(harmony, AccessTools.Method(typeof(Image), "OnEnable"),
                "OnEnablePostfix", log);
            patched += Patch(harmony, AccessTools.PropertySetter(typeof(Image), "sprite"),
                "SetSpritePrefix", log);
            patched += Patch(harmony, AccessTools.PropertySetter(typeof(Image), "overrideSprite"),
                "SetOverridePrefix", log);
            patched += Patch(harmony, AccessTools.Method(typeof(Image), "OnDidApplyAnimationProperties"),
                "AnimationPostfix", log);

            log.LogInfo("sprite hook detail: image hooks=" + patched);
            return patched;
        }

        private static int Patch(Harmony harmony, MethodBase target, string postfixOrPrefix, ManualLogSource log)
        {
            if (target == null)
            {
                log.LogWarning("sprite hook target not found: " + postfixOrPrefix);
                return 0;
            }
            try
            {
                MethodInfo patch = typeof(ImageSpriteHooks).GetMethod(
                    postfixOrPrefix, BindingFlags.Static | BindingFlags.NonPublic);
                if (patch == null) return 0;
                var hm = new HarmonyMethod(patch);
                if (postfixOrPrefix.EndsWith("Prefix", StringComparison.Ordinal))
                    harmony.Patch(target, prefix: hm);
                else
                    harmony.Patch(target, postfix: hm);
                return 1;
            }
            catch (Exception e)
            {
                log.LogWarning("sprite hook failed " + target.Name + "/" + postfixOrPrefix + ": " + e.Message);
                return 0;
            }
        }

        // ---------------------------------------------------------- 钩子

        private static void OnEnablePostfix(Image __instance)
        {
            SpriteService.OnGraphic(__instance);
        }

        private static void SetSpritePrefix(ref Sprite __0)
        {
            __0 = SpriteService.Replace(__0);
        }

        private static void SetOverridePrefix(ref Sprite __0)
        {
            __0 = SpriteService.Replace(__0);
        }

        private static void AnimationPostfix(Image __instance)
        {
            SpriteService.OnGraphic(__instance);
        }
    }
}
