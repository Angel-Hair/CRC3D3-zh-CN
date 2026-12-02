"""CRC3D3 汉化工具箱。

用法：
  python tools/l10n.py verify
  python tools/l10n.py terms build
  python tools/l10n.py terms check
  python tools/l10n.py charset gen
  python tools/l10n.py charset check
  python tools/l10n.py dump analyze <dump...> [--out out.tsv]
  python tools/l10n.py code strings [--missing]
  python tools/l10n.py script extract <script.arc> [--only-missing] [--no-tagged]
  python tools/l10n.py script pair <batch-id> [--raw 译文.txt] [--out script_074.jsonl]
  python tools/l10n.py kces export|build|verify [--pylibs DIR]
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from l10n_lib import charset, codestrings, csvtables, dump, kces, script, terms, unityui, verify  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(prog='l10n.py', description='CRC3D3 汉化工具箱')
    sub = parser.add_subparsers(dest='command', required=True)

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
    p_da = dsub.add_parser('analyze', help='分析 dump，输出待译 TSV')
    p_da.add_argument('files', nargs='+')
    p_da.add_argument('--out', default=None)
    p_da.add_argument('--max-report', type=int, default=40)

    p_script = sub.add_parser('script', help='script.arc 提取与配对')
    ssub = p_script.add_subparsers(dest='script_command', required=True)
    p_se = ssub.add_parser('extract', help='提取对白并切批')
    p_se.add_argument('arc')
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
    p_cs = ccsub.add_parser('strings', help='提取 #US 日文字面量（不用开菜单）')
    p_cs.add_argument('--game', default=None)
    p_cs.add_argument('--missing', action='store_true', help='排除已有译文的条目')
    p_cs.add_argument('--out', default=None)
    p_cs.add_argument('--assemblies', nargs='*', default=None)

    p_csv = sub.add_parser('csv', help='csv.aba 数据表（.neimp）离线导出')
    xsub = p_csv.add_subparsers(dest='csv_command', required=True)
    p_xe = xsub.add_parser('export', help='解开全部数据表，导出待译清单')
    p_xe.add_argument('--game', default=None)
    p_xe.add_argument('--out', default=None)
    p_xb = xsub.add_parser('batches', help='把待译清单切成批次')
    p_xb.add_argument('--size', type=int, default=400)
    p_xb.add_argument('--out', default=None)

    p_ui = sub.add_parser('ui', help='data.unity3d 里的 UI 预制体静态文本')
    usub = p_ui.add_subparsers(dest='ui_command', required=True)
    p_ue = usub.add_parser('export', help='离线导出 UI 预制体文本并比对缺口')
    p_ue.add_argument('--game', default=None)
    p_ue.add_argument('--out', default=None)

    p_kces = sub.add_parser('kces', help='角色编辑器 language.aba')
    ksub = p_kces.add_subparsers(dest='kces_command', required=True)
    p_ke = ksub.add_parser('export', help='导出 language.aba 为 TSV')
    p_ke.add_argument('--game', default=None)
    p_ke.add_argument('--out', default=None)
    p_ke.add_argument('--pylibs', default=None)
    p_kb = ksub.add_parser('build', help='把译文写进 language.aba')
    p_kb.add_argument('--mode', default='ja', choices=['ja', 'en', 'zh', 'tw'])
    p_kb.add_argument('--game', default=None)
    p_kb.add_argument('--src', default=None)
    p_kb.add_argument('--tsv', default=None)
    p_kb.add_argument('--out', default=None)
    p_kb.add_argument('--pylibs', default=None)
    p_kv = ksub.add_parser('verify', help='校验重打包只改了目标列')
    p_kv.add_argument('--orig', default=None)
    p_kv.add_argument('--new', default=None)
    p_kv.add_argument('--tsv', default=None)
    p_kv.add_argument('--out', default=None)
    p_kv.add_argument('--pylibs', default=None)

    args = parser.parse_args(argv)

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
        dump.analyze(args.files, args.out, args.max_report)
        return 0

    if args.command == 'script':
        if args.script_command == 'extract':
            script.extract(args.arc, args.out, args.batch_size,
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
        if args.kces_command == 'export':
            return kces.export(args.game, args.out, args.pylibs)
        if args.kces_command == 'build':
            return kces.build(args.mode, args.game, args.src, args.tsv, args.out, args.pylibs)
        return kces.verify(args.orig, args.new, args.tsv, args.out, args.pylibs)

    parser.print_help()
    return 1


if __name__ == '__main__':
    sys.exit(main())
