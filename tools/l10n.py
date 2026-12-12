"""CRC3D3 汉化工具箱。

用法：
  python tools/l10n.py doctor
  python tools/l10n.py verify
  python tools/l10n.py terms build|check
  python tools/l10n.py charset gen|check
  python tools/l10n.py dump analyze [dump文件...]
  python tools/l10n.py code strings [--missing]
  python tools/l10n.py script extract [script.arc] [--only-missing] [--no-tagged]
  python tools/l10n.py script pair <batch-id> [--raw 译文.txt] [--out script_074.jsonl]
  python tools/l10n.py kces collect [--dump dump.txt] [--no-parts]
  python tools/l10n.py kces parts [--jsonl out.jsonl]
  python tools/l10n.py kces export|build|verify [--pylibs DIR]
  python tools/l10n.py textures manifest|check|build|deploy|report
  python tools/l10n.py sprites refs [--baseline 旧版游戏目录]

游戏目录不用写死，按下面的顺序自动解析（与 build/build.ps1 一致）：
  --game DIR → 环境变量 CRC3D3_GAME_DIR → 仓库根 .gamepath → game/ → 同级目录
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from l10n_lib import charset, codestrings, csvtables, doctor, dump, kces, script, spriterefs, terms, unityui, uitextures, verify  # noqa: E402

GAME_HELP = ('游戏根目录（含 "CRC 3D 3.exe"）。默认自动解析：'
             '--game → 环境变量 CRC3D3_GAME_DIR → 仓库根 .gamepath → game/ → 同级目录')
KCES_HELP = ('角色编辑器目录（含 "CR EditSystem.exe"，即 kcesplg_crc3d3 那一层）。'
             '默认自动解析：--kces → 环境变量 CRC3D3_KCES_DIR → 仓库根 .kcespath → '
             '<游戏目录>/kcesplg_crc3d3 → 同级目录')


def _force_utf8():
    """Windows 控制台/管道默认按本地代码页编解码，中文日志容易乱码。"""
    for name in ('stdout', 'stderr'):
        stream = getattr(sys, name)
        try:
            stream.reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass


def _game_parent():
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument('--game', default=None, metavar='DIR', help=GAME_HELP)
    return p


def _kces_parent():
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument('--kces', default=None, metavar='DIR', help=KCES_HELP)
    return p


def main(argv=None):
    _force_utf8()
    game_opt = _game_parent()

    parser = argparse.ArgumentParser(prog='l10n.py', description='CRC3D3 汉化工具箱')
    sub = parser.add_subparsers(dest='command', required=True)

    sub.add_parser('doctor', parents=[game_opt],
                   help='自检：游戏目录、关键文件、Python 依赖、译文表')

    p_verify = sub.add_parser('verify', help='校验译文 JSONL')
    p_verify.add_argument('--target', default=None, help='译文目录（默认 translations/zh-CN）')

    p_terms = sub.add_parser('terms', help='术语表')
    tsub = p_terms.add_subparsers(dest='terms_command', required=True)
    p_tb = tsub.add_parser('build', help='从 GLOSSARY.md 生成 terms.tsv')
    p_tb.add_argument('--out', default=None)
    p_tc = tsub.add_parser('check', help='检查严格术语一致性（默认只查 script_*.jsonl）')
    p_tc.add_argument('--top', type=int, default=20)
    p_tc.add_argument('--target', default=None)
    p_tc.add_argument('--all', action='store_true', help='连界面译文一起查（可能出现复合词的合理变体）')

    p_charset = sub.add_parser('charset', help='字体预热字符集')
    csub = p_charset.add_subparsers(dest='charset_command', required=True)
    p_cg = csub.add_parser('gen', help='重新生成 crc3d3.charset.txt')
    p_cg.add_argument('--out', default=None)
    p_cc = csub.add_parser('check', help='检查译文用字是否都被预热覆盖')
    p_cc.add_argument('--out', default=None)

    p_dump = sub.add_parser('dump', help='实机 dump 清洗')
    dsub = p_dump.add_subparsers(dest='dump_command', required=True)
    p_da = dsub.add_parser('analyze', parents=[game_opt],
                           help='分析 dump，输出待译 TSV（默认读游戏里的 dump/untranslated.txt）')
    p_da.add_argument('files', nargs='*', help='dump 文件；省略则读游戏目录下的默认位置')
    p_da.add_argument('--out', default=None)
    p_da.add_argument('--max-report', type=int, default=40)

    p_script = sub.add_parser('script', help='script.arc 提取与配对')
    ssub = p_script.add_subparsers(dest='script_command', required=True)
    p_se = ssub.add_parser('extract', parents=[game_opt],
                           help='提取对白并切批（默认读 <游戏目录>/GameData/script.arc）')
    p_se.add_argument('arc', nargs='?', default=None, help='script.arc 路径；省略则用游戏目录下的')
    p_se.add_argument('--out', default=None)
    p_se.add_argument('--batch-size', type=int, default=800)
    p_se.add_argument('--tagged-batch-size', type=int, default=400)
    p_se.add_argument('--sys-batch-size', type=int, default=400, help='系统消息（@eval CallSystemMessage）每批条数')
    p_se.add_argument('--only-missing', action='store_true', help='只切未翻译的行')
    p_se.add_argument('--no-tagged', action='store_true', help='不为含占位符的行切批')
    p_sp = ssub.add_parser('pair', help='把纯译文与批次配对成 JSONL')
    p_sp.add_argument('batch_id')
    p_sp.add_argument('--raw', default=None)
    p_sp.add_argument('--out', default=None)
    p_sp.add_argument('--batch-dir', default=None, help='批次目录（默认 build/gen/script/batches）')
    p_sp.add_argument('--unescape', action='store_true', help='把原文/译文里的字面量 \\n 还原成真实换行')
    p_sb = ssub.add_parser('batches', help='把任意 JSONL 切成批次（给不产批次的行用）')
    p_sb.add_argument('--from', dest='src', required=True, help='来源 JSONL，每行 {"text": ...}')
    p_sb.add_argument('--prefix', default='m')
    p_sb.add_argument('--size', type=int, default=350)
    p_sb.add_argument('--out', default=None)

    p_code = sub.add_parser('code', help='从游戏程序集提取硬编码日文')
    ccsub = p_code.add_subparsers(dest='code_command', required=True)
    p_cs = ccsub.add_parser('strings', parents=[game_opt],
                            help='提取 #US 日文字面量（不用开菜单）')
    p_cs.add_argument('--missing', action='store_true', help='排除已有译文的条目')
    p_cs.add_argument('--out', default=None)
    p_cs.add_argument('--assemblies', nargs='*', default=None)

    p_csv = sub.add_parser('csv', help='csv.aba 数据表（.neimp）离线导出')
    xsub = p_csv.add_subparsers(dest='csv_command', required=True)
    p_xe = xsub.add_parser('export', parents=[game_opt], help='解开全部数据表，导出待译清单')
    p_xe.add_argument('--out', default=None)
    p_xb = xsub.add_parser('batches', help='把待译清单切成批次')
    p_xb.add_argument('--size', type=int, default=400)
    p_xb.add_argument('--out', default=None)

    p_ui = sub.add_parser('ui', help='data.unity3d 里的 UI 预制体静态文本')
    usub = p_ui.add_subparsers(dest='ui_command', required=True)
    p_ue = usub.add_parser('export', parents=[game_opt], help='离线导出 UI 预制体文本并比对缺口')
    p_ue.add_argument('--out', default=None)

    p_kces = sub.add_parser('kces', help='角色编辑器（CR EditSystem）汉化')
    ksub = p_kces.add_subparsers(dest='kces_command', required=True)
    p_kc = ksub.add_parser('collect', parents=[_kces_parent()],
                           help='扫描语言表 / 界面文本 / 程序集字面量 / 部件菜单 / 运行期 dump，产出待译清单')
    p_kc.add_argument('--out', default=None)
    p_kc.add_argument('--pylibs', default=None)
    p_kc.add_argument('--split', type=int, default=200, help='每批条数；0 表示不切批')
    p_kc.add_argument('--dump', default=None, help='运行期 dump/untranslated.txt；离线源拿不到的拼接文本靠它补')
    p_kc.add_argument('--no-parts', action='store_true', help='不扫 .menuassets（跳过部件名/说明这一类）')
    p_kpt = ksub.add_parser('parts', parents=[_kces_parent()],
                            help='只导出部件名/说明文本（.menuassets）的清单与缺口')
    p_kpt.add_argument('--out', default=None)
    p_kpt.add_argument('--pylibs', default=None)
    p_kpt.add_argument('--jsonl', default=None, help='顺带把缺口写成 JSONL（带分类与来源包）')
    p_ks = ksub.add_parser('sync', parents=[_kces_parent()],
                           help='把本体已有的译法搬进编辑器包，只留真正需要新翻的缺口')
    p_ks.add_argument('--out', default=None)
    p_ks.add_argument('--pylibs', default=None)
    p_ks.add_argument('--dump', default=None)
    p_ks.add_argument('--no-parts', action='store_true', help='不扫 .menuassets（跳过部件名/说明这一类）')
    p_ki = ksub.add_parser('import', parents=[_kces_parent()],
                           help='把旧的 Term→中文 表折成 日文→中文 的 JSONL')
    p_ki.add_argument('--tsv', default=None)
    p_ki.add_argument('--out', default=None)
    p_ki.add_argument('--pylibs', default=None)
    p_kp = ksub.add_parser('pair', help='把纯译文与待译清单配对成 JSONL')
    p_kp.add_argument('--tsv', default=None, help='待译清单（默认 build/gen/kces/kces_todo.tsv）')
    p_kp.add_argument('--raw', required=True, help='译好的纯文本，一行对一行')
    p_kp.add_argument('--out', default=None)
    p_ke = ksub.add_parser('export', parents=[_kces_parent()], help='导出 language.aba 词条为 TSV')
    p_ke.add_argument('--out', default=None)
    p_ke.add_argument('--pylibs', default=None)
    p_kb = ksub.add_parser('build', parents=[_kces_parent()], help='把译文逐条写回 language.aba（精确回填路径）')
    p_kb.add_argument('--mode', default='ja', choices=['ja', 'en', 'zh', 'tw'])
    p_kb.add_argument('--src', default=None)
    p_kb.add_argument('--tsv', default=None)
    p_kb.add_argument('--out', default=None)
    p_kb.add_argument('--pylibs', default=None)
    p_kv = ksub.add_parser('verify', parents=[_kces_parent()], help='校验重打包只改了目标列')
    p_kv.add_argument('--orig', default=None)
    p_kv.add_argument('--new', default=None)
    p_kv.add_argument('--tsv', default=None)
    p_kv.add_argument('--out', default=None)
    p_kv.add_argument('--pylibs', default=None)

    p_tex = sub.add_parser('textures', help='界面贴图：清单、交付校验、发货包')
    xsub2 = p_tex.add_subparsers(dest='textures_command', required=True)
    p_tm = xsub2.add_parser('manifest', parents=[game_opt],
                            help='扫描游戏资源，生成 1.3.7 的 sprite 清单')
    p_tm.add_argument('--out', default=None)
    p_tc = xsub2.add_parser('check', help='校验志愿者交付目录')
    p_tc.add_argument('--src', required=True)
    p_tb = xsub2.add_parser('build', help='校验并生成发货 zip（剔除未改动/尺寸不符）')
    p_tb.add_argument('--src', required=True)
    p_tb.add_argument('--out', default=None)
    p_td = xsub2.add_parser('deploy', help='把发货 zip 解到 dist 插件目录')
    p_td.add_argument('--out', default=None)
    xsub2.add_parser('report', help='校验发货包与清单一致（CI 用，不依赖游戏）')

    p_spr = sub.add_parser('sprites', help='Sprite 引用核查（游戏更新后判定哪些贴图被弃用）')
    sssub = p_spr.add_subparsers(dest='sprites_command', required=True)
    p_sr = sssub.add_parser('refs', parents=[game_opt],
                            help='扫描预制体/动画里对 sprite 的引用，可与旧版对比找弃用')
    p_sr.add_argument('--baseline', default=None, metavar='DIR',
                      help='旧版游戏目录；给出时输出「旧版有引用、新版没有」的弃用候选')
    p_sr.add_argument('--out', default=None, help='输出目录（默认 build/gen/sprites）')
    p_sr.add_argument('--verbose', action='store_true', help='打印每个包的扫描统计')

    args = parser.parse_args(argv)

    if args.command == 'doctor':
        return doctor.run(args.game)

    if args.command == 'verify':
        return verify.run(args.target)

    if args.command == 'terms':
        if args.terms_command == 'build':
            terms.build_terms(out=args.out)
            return 0
        return terms.check_strict(args.target, args.top, args.all)

    if args.command == 'charset':
        if args.charset_command == 'gen':
            charset.gen(args.out)
            return 0
        return charset.check(args.out)

    if args.command == 'dump':
        files = args.files
        if not files:
            path = dump.default_path(args.game)
            if not os.path.isfile(path):
                raise SystemExit('找不到 dump 文件：%s\n  也可以直接把文件路径作为参数传入。' % path)
            files = [path]
        dump.analyze(files, args.out, args.max_report)
        return 0

    if args.command == 'script':
        if args.script_command == 'extract':
            arc = args.arc or script.default_arc(args.game)
            script.extract(arc, args.out, args.batch_size,
                           args.only_missing, not args.no_tagged,
                           args.tagged_batch_size, args.sys_batch_size)
            return 0
        if args.script_command == 'batches':
            script.batch_jsonl(args.src, args.prefix, args.size, args.out)
            return 0
        return script.pair(args.batch_id, args.raw, args.out, args.batch_dir, args.unescape)

    if args.command == 'code':
        if args.code_command == 'strings':
            codestrings.strings(args.game, args.missing, args.out, args.assemblies)
            return 0

    if args.command == 'csv':
        if args.csv_command == 'export':
            csvtables.export(args.game, args.out)
            return 0
        csvtables.batches(args.size, args.out)
        return 0

    if args.command == 'ui':
        unityui.export(args.game, args.out)
        return 0

    if args.command == 'kces':
        if args.kces_command == 'collect':
            return kces.collect(args.kces, args.out, args.pylibs, args.split, args.dump,
                                parts=not args.no_parts)
        if args.kces_command == 'sync':
            return kces.sync(args.kces, args.out, args.pylibs, args.dump,
                             parts=not args.no_parts)
        if args.kces_command == 'parts':
            return kces.parts(args.kces, args.out, args.pylibs, args.jsonl)
        if args.kces_command == 'import':
            return kces.import_legacy(args.kces, args.tsv, args.out, None, args.pylibs)
        if args.kces_command == 'pair':
            return kces.pair(args.tsv, args.raw, args.out)
        if args.kces_command == 'export':
            return kces.export(args.kces, args.out, args.pylibs)
        if args.kces_command == 'build':
            return kces.build(args.mode, args.kces, args.src, args.tsv, args.out, args.pylibs)
        return kces.verify(args.orig, args.new, args.tsv, args.out, args.pylibs, args.kces)

    if args.command == 'textures':
        if args.textures_command == 'manifest':
            uitextures.build_manifest(args.game)
            return 0
        if args.textures_command == 'check':
            return uitextures.check(args.src)
        if args.textures_command == 'build':
            return uitextures.build(args.src, args.out or uitextures.SHIPPED_ZIP)
        if args.textures_command == 'deploy':
            return uitextures.deploy(args.out or uitextures.DIST_TEXTURES)
        return uitextures.report()

    if args.command == 'sprites':
        if args.sprites_command == 'refs':
            return spriterefs.run(args.game, args.baseline, args.out, args.verbose)

    parser.print_help()
    return 1


if __name__ == '__main__':
    sys.exit(main())
