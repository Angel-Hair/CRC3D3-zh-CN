"""CR EditSystem 的 I2 语言表：导出、回填、校验。

language.aba 内含两套 LanguageSource：
  set1   394 条  (分类/UI 词条)
  set2 10919 条  (物品/服饰/饰品 名称与说明)
语言列：ja / en / zh-CN / zh-TW

注意：编辑器不接受 zh-CN 语言码，启动后会改回 ja，所以回填的目标列是 ja。
"""
import io
import os
import shutil
import sys

from .paths import BUILD_DIR, KCES_TSV, resolve_game_dir

REL_ABA = os.path.join('kcesplg_crc3d3', 'GameData', 'assets', 'language.aba')
COLS = {'ja': 0, 'en': 1, 'zh': 2, 'tw': 3}


def _unitypy(pylibs=None):
    if pylibs:
        sys.path.insert(0, pylibs)
    try:
        import UnityPy  # noqa: F401
        return UnityPy
    except ImportError:
        raise SystemExit('需要 UnityPy：pip install -r tools/requirements.txt（或 --pylibs 指定目录）')


def _esc(s):
    return (s or '').replace('\\', '\\\\').replace('\t', '\\t').replace('\r', '\\r').replace('\n', '\\n')


def _has_cjk(s):
    return any(('\u3040' <= c <= '\u30ff') or ('\u4e00' <= c <= '\u9fff') or ('\uff00' <= c <= '\uffef')
               for c in s)


def _iter_terms(env):
    for o in env.objects:
        if o.type.name != 'MonoBehaviour':
            continue
        try:
            tree = o.read_typetree()
        except Exception:
            continue
        if isinstance(tree, dict) and 'mTerms' in tree:
            yield o, tree


def export(game_dir=None, outdir=None, pylibs=None):
    UnityPy = _unitypy(pylibs)
    game_dir = game_dir or resolve_game_dir()
    outdir = outdir or os.path.join(BUILD_DIR, 'kces')
    os.makedirs(outdir, exist_ok=True)

    env = UnityPy.load(os.path.join(game_dir, REL_ABA))
    rows = []
    setinfo = []
    si = 0
    for _o, tree in _iter_terms(env):
        si += 1
        n_ja = n_zh = 0
        for t in tree['mTerms']:
            if not isinstance(t, dict):
                continue
            langs = list(t.get('Languages') or [])
            while len(langs) < 4:
                langs.append('')
            ja, en, zh, tw = (langs[0] or '', langs[1] or '', langs[2] or '', langs[3] or '')
            if ja.strip():
                n_ja += 1
            if zh.strip():
                n_zh += 1
            rows.append({'set': si, 'term': t.get('Term') or '', 'ja': ja, 'en': en, 'zh': zh, 'tw': tw})
        setinfo.append((si, len(tree['mTerms']), n_ja, n_zh))

    with io.open(os.path.join(outdir, 'kces_terms_all.tsv'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('# set\tTerm\tja\ten\tzh-CN\tzh-TW\n')
        for r in rows:
            f.write('\t'.join([str(r['set']), _esc(r['term']), _esc(r['ja']), _esc(r['en']),
                               _esc(r['zh']), _esc(r['tw'])]) + '\n')

    pending = [r for r in rows if r['ja'].strip() and not r['zh'].strip() and _has_cjk(r['ja'])]
    pending.sort(key=lambda r: (len(r['ja']), r['term']))
    with io.open(os.path.join(outdir, 'kces_pending.tsv'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('# Term\tja\n')
        for r in pending:
            f.write(_esc(r['term']) + '\t' + _esc(r['ja']) + '\n')

    lines = ['# CR EditSystem language.aba 导出报告', '', '## 词条集']
    for s, n, nja, nzh in setinfo:
        lines.append(f'  set{s} terms={n} ja有内容={nja} zh-CN已填={nzh} 待译={nja - nzh}')
    lines += ['', '## 汇总',
              f'  总词条      : {len(rows)}',
              f'  ja 有内容   : {sum(1 for r in rows if r["ja"].strip())}',
              f'  zh-CN 已填  : {sum(1 for r in rows if r["zh"].strip())}',
              f'  待译        : {len(pending)}']
    io.open(os.path.join(outdir, 'export_report.txt'), 'w', encoding='utf-8', newline='\n').write('\n'.join(lines))
    print(f'导出完成：{len(rows)} 条，待译 {len(pending)} -> {outdir}')
    return 0


def _load_tsv(path):
    dst = {}
    for ln in io.open(path, encoding='utf-8').read().split('\n'):
        if not ln.strip() or ln.startswith('#'):
            continue
        p = ln.split('\t')
        if len(p) >= 2 and p[0].strip() and p[1]:
            dst[p[0].strip()] = p[1]
    return dst


def build(mode='ja', game_dir=None, src=None, tsv=None, outdir=None, pylibs=None):
    UnityPy = _unitypy(pylibs)
    game_dir = game_dir or resolve_game_dir()
    if mode not in COLS:
        raise SystemExit('mode 只能是 ja/en/zh/tw')
    col = COLS[mode]
    tsv = tsv or KCES_TSV
    outdir = outdir or os.path.join(BUILD_DIR, 'kces')
    os.makedirs(outdir, exist_ok=True)

    src = src or os.path.join(game_dir, REL_ABA)
    if not os.path.exists(src):
        raise SystemExit('找不到 language.aba：' + src)

    dst = _load_tsv(tsv)
    print(f'mode={mode}（写入 Languages[{col}]）  译文 {len(dst)} 条')

    env = UnityPy.load(src)
    applied = sets = 0
    for o, tree in _iter_terms(env):
        sets += 1
        changed = 0
        for t in tree['mTerms']:
            if not isinstance(t, dict):
                continue
            term = t.get('Term') or ''
            if term not in dst:
                continue
            langs = t.get('Languages')
            if not isinstance(langs, list):
                langs = []
            while len(langs) < 4:
                langs.append('')
            langs[col] = dst[term]
            t['Languages'] = langs
            applied += 1
            changed += 1
        print(f'  set terms={len(tree["mTerms"])} 改动={changed}')
        o.save_typetree(tree)

    print(f'{sets} 套词条，共改动 {applied} 条')

    tmpdir = os.path.join(outdir, '_save')
    os.makedirs(tmpdir, exist_ok=True)
    for f in os.listdir(tmpdir):
        try:
            os.remove(os.path.join(tmpdir, f))
        except OSError:
            pass
    env.save(pack='lz4', out_path=tmpdir)
    made = os.listdir(tmpdir)
    if not made:
        raise SystemExit('UnityPy 没有产出文件')
    outp = os.path.join(outdir, f'language_{mode}.aba')
    shutil.copy2(os.path.join(tmpdir, made[0]), outp)
    print('written', outp, os.path.getsize(outp))
    return 0


def verify(orig=None, new=None, tsv=None, outdir=None, pylibs=None, game_dir=None):
    UnityPy = _unitypy(pylibs)
    orig = orig or os.path.join(resolve_game_dir(game_dir), REL_ABA)
    new = new or os.path.join(BUILD_DIR, 'kces', 'language_ja.aba')
    tsv = tsv or KCES_TSV
    outdir = outdir or os.path.join(BUILD_DIR, 'kces')
    os.makedirs(outdir, exist_ok=True)

    want = _load_tsv(tsv)

    def collect(path):
        env = UnityPy.load(path)
        res = {}
        for o, tree in _iter_terms(env):
            d = {}
            for term in tree['mTerms']:
                if isinstance(term, dict):
                    lg = list(term.get('Languages') or [])
                    while len(lg) < 4:
                        lg.append('')
                    d[term.get('Term') or ''] = tuple(lg[:4])
            res[o.path_id] = d
        return res

    a, b = collect(orig), collect(new)
    lines = ['# language_ja.aba 校验（mode=ja：只有 ja 列允许变）', '',
             f'原包 {os.path.getsize(orig):,} B   新包 {os.path.getsize(new):,} B', '']

    ok_all = True
    total_changed = 0
    for pid in sorted(a):
        da, db = a[pid], b.get(pid, {})
        same = set(da) == set(db)
        en_d = sum(1 for k in da if k in db and da[k][1] != db[k][1])
        zh_d = sum(1 for k in da if k in db and da[k][2] != db[k][2])
        tw_d = sum(1 for k in da if k in db and da[k][3] != db[k][3])
        ja_changed = [k for k in da if k in db and da[k][0] != db[k][0]]
        total_changed += len(ja_changed)
        bad = [k for k in ja_changed if want.get(k) is None or db[k][0] != want.get(k)]
        status = same and en_d == 0 and zh_d == 0 and tw_d == 0 and not bad
        ok_all = ok_all and status
        lines += [f'SET {pid}   terms 原={len(da)} 新={len(db)}  Term集合一致={same}',
                  f'  en 改动 {en_d} / zh-CN 改动 {zh_d} / zh-TW 改动 {tw_d}   （都必须是 0）',
                  f'  ja 改动 {len(ja_changed)} 条，其中不符合译文表 {len(bad)} 条',
                  f'  → {"OK" if status else "FAIL"}', '']

    lines += ['## 总计',
              f'  ja 列改动 {total_changed} 条（译文表 {len(want)} 条）',
              f'  其它三列零改动: {"是" if ok_all else "否"}',
              f'  结论: {"全部通过" if ok_all else "有问题，需检查"}']
    io.open(os.path.join(outdir, 'verify_ja_mode.txt'), 'w', encoding='utf-8', newline='\n').write('\n'.join(lines))
    print('ok_all =', ok_all, ' changed =', total_changed)
    return 0 if ok_all else 1
