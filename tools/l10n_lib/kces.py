"""CR EditSystem 的文案提取、译文入库与 language.aba 回填。

编辑器是独立程序，和不共享任何文件。它的文案有四个来源：

  1. I2 语言表（language.aba）—— 分类、按钮、说明、服饰名称与描述，量最大
  2. UI 组件里序列化的日文      —— 弹窗标题、提示、下拉框选项
  3. 程序集字面量                —— 配置界面的错误提示等硬编码文案
  4. 部件菜单（.menuassets）    —— 下拉列表与底部条显示的部件名、说明栏文本

第 4 类不走语言表：它存在各 `.aba` 里的 `.menuassets`，只能按格式解出来（见
`menuassets.py`）。这类文本以前被判成"只能实机 dump"，实际是读字节的方式错了。

运行期译文按"日文原文 → 中文"存入 `translations/zh-CN/kces_*.jsonl`，与本体同一套
校验链。`language.aba` 里的 Term 只用来定位来源，不作为匹配键：I2 在缺译时按
Fallback 回落到日文，交到 Text 上的仍是日文，所以按日文原文匹配即可。

`export/build/verify` 是逐条精确回填 language.aba 的另一条路（需要改游戏文件），
只在"同一句日文对应多个不同译法"这种按原文匹配分不清的场合才用。
"""
import io
import os
import re
import shutil
import sys

from . import menuassets
from .paths import BUILD_DIR, KCES_OVERRIDES, KCES_TSV, TRANS_DIR, resolve_kces_dir

REL_ABA = os.path.join('GameData', 'assets', 'language.aba')
REL_GAMEDATA = 'GameData'
REL_MANAGED = os.path.join('CR EditSystem_Data', 'Managed')
ASSEMBLY = 'Assembly-CSharp.dll'
COLS = {'ja': 0, 'en': 1, 'zh': 2, 'tw': 3}

KANA = re.compile(r'[\u3040-\u30ff]')
CJK = re.compile(r'[\u3040-\u30ff\u4e00-\u9fff]')
KANJI = re.compile(r'[\u4e00-\u9fff]')
JUNK = re.compile(r'^[\s0-9\-+*/\\.,:;%#@!?~=_|<>\[\]{}()"\']+$')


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


def export(kces_dir=None, outdir=None, pylibs=None):
    UnityPy = _unitypy(pylibs)
    kces_dir = kces_dir or resolve_kces_dir()
    outdir = outdir or os.path.join(BUILD_DIR, 'kces')
    os.makedirs(outdir, exist_ok=True)

    env = UnityPy.load(os.path.join(kces_dir, REL_ABA))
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


def build(mode='ja', kces_dir=None, src=None, tsv=None, outdir=None, pylibs=None):
    UnityPy = _unitypy(pylibs)
    kces_dir = kces_dir or resolve_kces_dir()
    if mode not in COLS:
        raise SystemExit('mode 只能是 ja/en/zh/tw')
    col = COLS[mode]
    tsv = tsv or KCES_TSV
    outdir = outdir or os.path.join(BUILD_DIR, 'kces')
    os.makedirs(outdir, exist_ok=True)

    src = src or os.path.join(kces_dir, REL_ABA)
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


def verify(orig=None, new=None, tsv=None, outdir=None, pylibs=None, kces_dir=None):
    UnityPy = _unitypy(pylibs)
    orig = orig or os.path.join(resolve_kces_dir(kces_dir), REL_ABA)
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


# --------------------------------------------------------------- 文案收集与入库

# UI 组件里承载日文文案的字段。mTerm 不在此列：那是 I2 的词条键，
# 真正显示的文字来自 language.aba，键本身不需要翻译。
UI_TEXT_FIELDS = ('m_Text', 'helpMessage', 'defaultMessage')
DROPDOWN_NAME = 'dropdownSettingDatas'
ASSET_EXTRA = ('globalgamemanagers',)


def _editor_assets(kces_dir):
    """编辑器没有 data.unity3d，资源是经典的 assets 文件加场景文件。"""
    data = os.path.join(kces_dir, 'CR EditSystem_Data')
    out = []
    for name in sorted(os.listdir(data)):
        if name.endswith('.assets') or name.startswith('level') or name in ASSET_EXTRA:
            full = os.path.join(data, name)
            if os.path.isfile(full):
                out.append(full)
    return out


def _walk_strings(node, path, out, depth=0):
    if depth > 6:
        return
    if isinstance(node, dict):
        for k, v in node.items():
            _walk_strings(v, path + '.' + str(k), out, depth + 1)
    elif isinstance(node, list):
        for v in node[:300]:
            _walk_strings(v, path, out, depth + 1)
    elif isinstance(node, str):
        out.append((path, node))


_EDITOR_SCAN = {}


def _editor_scan(kces_dir, pylibs=None):
    """一次加载编辑器资产，返回 (UI 序列化日文, 组件引用的 I2 Term 键)。

    两样东西都出自同一批 `.assets`（三万余个 MonoBehaviour），所以只加载一次；
    `_ui_literals` 与 `_term_fallbacks` 各取所需。
    """
    cache_key = os.path.abspath(kces_dir)
    cached = _EDITOR_SCAN.get(cache_key)
    if cached is not None:
        return cached

    UnityPy = _unitypy(pylibs)
    try:
        from UnityPy.helpers.TypeTreeGenerator import TypeTreeGenerator
    except ImportError:
        raise SystemExit('需要 TypeTreeGeneratorAPI：pip install -r tools/requirements.txt')

    files = _editor_assets(kces_dir)
    if not files:
        raise SystemExit('编辑器资源文件没找到：' + os.path.join(kces_dir, 'CR EditSystem_Data'))
    env = UnityPy.load(*files)
    version = next(iter(env.objects)).assets_file.unity_version
    gen = TypeTreeGenerator(version)
    gen.load_local_game(kces_dir)
    env.typetree_generator = gen

    found = {}
    terms = set()
    for o in env.objects:
        if o.type.name != 'MonoBehaviour':
            continue
        try:
            tree = o.read_typetree()
        except Exception:
            continue
        if not isinstance(tree, dict):
            continue
        pairs = []
        _walk_strings(tree, '', pairs)
        for path, value in pairs:
            leaf = path.rsplit('.', 1)[-1]
            if leaf.lower().endswith('term'):
                key = value.strip()
                if key:
                    terms.add(key)
                continue
            if leaf in UI_TEXT_FIELDS:
                pass
            elif leaf == 'Name' and DROPDOWN_NAME in path:
                pass
            else:
                continue
            v = value.strip()
            # 单字标签也要收：部位/参数名（尻・幅・首・腹…）在编辑器里就是一个字，
            # 早期要求 len>=2 把它们全挡掉了，实机 dump 里出现「幅」就是这么漏的。
            # 但单字**假名**是字体预览的样张（「あ」这类），不是界面文案，跳过。
            if not v or not CJK.search(v) or JUNK.match(v):
                continue
            if len(v) == 1 and not KANJI.search(v):
                continue
            found.setdefault(v, set()).add('ui')

    result = (found, terms)
    _EDITOR_SCAN[cache_key] = result
    return result


def _ui_literals(kces_dir, pylibs=None):
    """序列化在 UI 组件里的日文。"""
    return _editor_scan(kces_dir, pylibs)[0]


def _term_fallbacks(kces_dir, pylibs=None):
    """组件引用了、但语言表里没有的 Term：I2 回落显示的是键尾那段日文。

    本作的 Term 命名是 `路径/名字_日文`，缺词条时界面显示的是最后一段下划线之后的内容：
    `SceneEditCategory/EditCategory/HeadSub_頭カスタム` → 「頭カスタム」。
    这类标签（分类页签、配置项）不在语言表里，只能从组件引用倒推；实测 214 个引用键里
    有 144 个不在语言表、可倒推出 114 条显示串，其中绝大多数同一句已在别处译过。
    """
    terms = _term_table(kces_dir, pylibs)
    keys = _editor_scan(kces_dir, pylibs)[1]
    out = {}
    for term in keys:
        if term in terms:
            continue
        tail = term.rsplit('/', 1)[-1]
        if '_' in tail:
            tail = tail.split('_', 1)[1]
        tail = tail.strip()
        if not tail or len(tail) > 30 or not CJK.search(tail) or JUNK.match(tail):
            continue
        out[tail] = {'fallback'}
    return out


def _code_literals(kces_dir):
    """程序集里硬编码的日文。只认带假名的行，纯汉字多半是数据键或单字标签。"""
    from . import codestrings
    path = os.path.join(kces_dir, REL_MANAGED, ASSEMBLY)
    if not os.path.exists(path):
        return {}
    data, streams = codestrings._parse_pe_streams(path)
    off, size = streams.get('#US', (0, 0))
    found = {}
    for s in codestrings._read_us(data, off, size):
        if not codestrings._plausible(s):
            continue
        v = s.strip()
        if len(v) < 2 or not KANA.search(v) or JUNK.match(v):
            continue
        found.setdefault(v, set()).add('code')
    return found


def _jsonl_originals(prefix=None, exclude=None):
    """读译文目录里符合条件的原文集合。

    prefix 限定文件名前缀。判"编辑器还缺什么"时必须只看随包发走的那些文件：
    本体译文里有同样一句，不代表编辑器包里带上了它——两个包各自独立分发。
    """
    import json

    out = set()
    if not os.path.isdir(TRANS_DIR):
        return out
    for name in sorted(os.listdir(TRANS_DIR)):
        if not name.endswith('.jsonl'):
            continue
        if prefix and not name.startswith(prefix):
            continue
        if exclude and name.startswith(exclude):
            continue
        for line in io.open(os.path.join(TRANS_DIR, name), encoding='utf-8'):
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            try:
                out.add(json.loads(line)['original'])
            except Exception:
                pass
    return out


def _shipped_originals(ignore_shared=False):
    """编辑器发行包里真正带走的译文（kces_*.jsonl）。

    ignore_shared=True 时把 kces_shared.jsonl 排除在外：那个文件是 sync 自己的产物，
    把它算进"已发货"会让 sync 以为没有缺口，进而把上一次的结果清空。
    """
    return _jsonl_originals(prefix='kces_', exclude='kces_shared' if ignore_shared else None)


def _main_table():
    """本体译文表（不含 kces_*），用于把已有译法借过来。"""
    import json

    out = {}
    for name in sorted(os.listdir(TRANS_DIR)):
        if not name.endswith('.jsonl') or name.startswith('kces_'):
            continue
        for line in io.open(os.path.join(TRANS_DIR, name), encoding='utf-8'):
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            try:
                obj = json.loads(line)
            except Exception:
                continue
            out[obj['original']] = obj['text']
    return out


def _overrides():
    """编辑器语境与本体不同的词：原文 -> 译文。见 kces_overrides.tsv 的说明。"""
    path = KCES_OVERRIDES
    if not os.path.exists(path):
        return {}
    out = {}
    for line in io.open(path, encoding='utf-8'):
        if not line.strip() or line.startswith('#'):
            continue
        parts = line.rstrip('\n').split('\t')
        if len(parts) >= 2 and parts[0].strip() and parts[1].strip():
            out[_unesc(parts[0].strip())] = parts[1].strip()
    return out


def _term_table(kces_dir, pylibs=None):
    """Term -> (ja, zh)。"""
    UnityPy = _unitypy(pylibs)
    env = UnityPy.load(os.path.join(kces_dir, REL_ABA))
    out = {}
    for _o, tree in _iter_terms(env):
        for t in tree['mTerms']:
            if not isinstance(t, dict):
                continue
            langs = list(t.get('Languages') or [])
            while len(langs) < 4:
                langs.append('')
            out[t.get('Term') or ''] = ((langs[0] or '').strip(), (langs[2] or '').strip())
    return out


def import_legacy(kces_dir=None, tsv=None, out=None, outdir=None, pylibs=None):
    """把旧的 Term→中文 表折成 日文→中文 的 JSONL。

    旧实现把中文写进 language.aba 的日语列，译文以 Term 为键保存。现在运行期按
    日文原文匹配，所以要借 language.aba 翻译一遍键名。同一句日文对应多个不同译法
    时报出来，由人工裁决。
    """
    kces_dir = kces_dir or resolve_kces_dir()
    tsv = tsv or KCES_TSV
    out = out or os.path.join(TRANS_DIR, 'kces_legacy.jsonl')
    outdir = outdir or os.path.join(BUILD_DIR, 'kces')
    os.makedirs(outdir, exist_ok=True)

    terms = _term_table(kces_dir, pylibs)
    pick = {}
    conflict = {}
    miss_term = []
    miss_ja = []
    for term, zh in _load_tsv(tsv).items():
        if term not in terms:
            miss_term.append(term)
            continue
        ja, official = terms[term]
        if not ja:
            miss_ja.append(term)
            continue
        # 旧表里的换行是字面量 \n，运行期拿到的是真实换行
        ja = _unesc_nl(ja)
        zh = _unesc_nl(zh).rstrip('\r\n')
        if ja in pick and pick[ja] != zh:
            conflict.setdefault(ja, {pick[ja]}).add(zh)
            continue
        pick[ja] = zh

    with io.open(out, 'w', encoding='utf-8', newline='\n') as f:
        import json
        for ja in sorted(pick):
            f.write(json.dumps({'original': ja, 'text': pick[ja]}, ensure_ascii=False) + '\n')

    lines = ['# 旧译文表折算报告', '',
             '  Term 总数      : %d' % len(_load_tsv(tsv)),
             '  折成日文键      : %d' % len(pick),
             '  同文异义（弃用后者）: %d' % len(conflict),
             '  Term 在语言表里没有 : %d' % len(miss_term),
             '  Term 的日语列为空   : %d' % len(miss_ja)]
    io.open(os.path.join(outdir, 'import_report.txt'), 'w', encoding='utf-8', newline='\n').write('\n'.join(lines))
    print('\n'.join(lines))
    for ja, zhs in list(conflict.items())[:10]:
        print('  冲突 %r -> %s' % (ja, ' / '.join(sorted(zhs))))
    print('->', out)
    return 0


def _runtime_literals(path):
    """运行期 dump 里的未命中原文。离线三源拿不到的运行时拼接文本靠它补。"""
    from .dump import is_noise

    if not path or not os.path.exists(path):
        return {}
    found = {}
    for line in io.open(path, encoding='utf-8'):
        s = line.rstrip('\n').strip()
        if not s or not CJK.search(s):
            continue
        if is_noise(s) or JUNK.match(s):
            continue
        found.setdefault(s, set()).add('runtime')
    return found


def _aba_bundles(kces_dir):
    """GameData 下全部 .aba（含 dlc/）。"""
    root = os.path.join(kces_dir, REL_GAMEDATA)
    out = []
    for base, _dirs, names in os.walk(root):
        for name in sorted(names):
            if name.lower().endswith('.aba'):
                out.append(os.path.join(base, name))
    return out


def _menuassets_rows(kces_dir, pylibs=None, log=None):
    """扫全部 .aba 里的 `.menuassets`，返回 (rows, stats)。

    rows 是 ``[(原文, 'name'|'info', 分类, 容器相对路径, menu 文件名)]``，按 (种类, 原文) 去重。
    只有少数包真的带菜单（实测 293 个包里 13 个），其余是纯网格/贴图包，所以这里只读
    TextAsset、不做任何几何解析。
    """
    UnityPy = _unitypy(pylibs)
    rows = []
    seen = set()
    stats = {'bundles': 0, 'carriers': 0, 'assets': 0, 'menus': 0, 'failed': 0}

    for path in _aba_bundles(kces_dir):
        rel = os.path.relpath(path, kces_dir)
        try:
            env = UnityPy.load(path)
        except Exception as e:
            stats['failed'] += 1
            if log:
                log('  跳过包 %s：%s' % (rel, e))
            continue
        stats['bundles'] += 1
        carried = False
        for obj in env.objects:
            if obj.type.name != 'TextAsset':
                continue
            try:
                d = obj.read()
            except Exception:
                continue
            name = getattr(d, 'm_Name', '') or ''
            if not name.lower().endswith('.menuassets'):
                continue
            stats['assets'] += 1
            try:
                doc = menuassets.decode(getattr(d, 'm_Script', b''))
            except Exception as e:
                stats['failed'] += 1
                if log:
                    log('  跳过 %s/%s：%s' % (rel, name, e))
                continue
            carried = True
            stats['menus'] += len(doc['menus'])
            for text, kind, category, menu_file in menuassets.strings(doc):
                key = (kind, text)
                if key in seen:
                    continue
                seen.add(key)
                rows.append((text, kind, category, rel, menu_file))
        if carried:
            stats['carriers'] += 1
    return rows, stats


# ---------------------------------------------------------------- 来源注册表
#
# 每个来源是一个函数 `(kces_dir, pylibs, dump) -> (terms|None, {原文: {'kinds', 'terms'}})`。
# 加新来源只需写一个函数并登记到 SOURCES：collect / sync 都按这张表跑，不必改动它们。


def _src_language_table(kces_dir, pylibs, dump):
    """I2 语言表。

    语言表里**所有有日文的词条都要收**，不能只收"没填中文"的：日文模式下 I2 一律回
    日文原文，官方填过中文的词条（如 `ブラ`→胸罩）同样会露出日文。这类词条的官方中文
    可以直接当译文用，不需要重翻。
    """
    terms = _term_table(kces_dir, pylibs)
    out = {}
    pending = set()
    official = set()
    for term, (ja, zh) in terms.items():
        if not ja or not CJK.search(ja):
            continue
        item = out.setdefault(ja, {'kinds': set(), 'terms': []})
        item['terms'].append(term)
        if zh:
            item['kinds'].add('official')
            official.add(ja)
        else:
            item['kinds'].add('term')
            pending.add(ja)
    print('语言表：Term %d 个，待译 %d 句，官方已带中文 %d 句'
          % (len(terms), len(pending), len(official)))
    return terms, out


def _as_kinds(src):
    """把 ``{原文: set(kind)}`` 统一成注册表要求的结构。"""
    return {text: {'kinds': set(kinds), 'terms': []} for text, kinds in src.items()}


def _src_ui(kces_dir, pylibs, dump):
    ui = _ui_literals(kces_dir, pylibs)
    print('界面序列化文本：%d 条' % len(ui))
    return None, _as_kinds(ui)


def _src_term_fallbacks(kces_dir, pylibs, dump):
    fallback = _term_fallbacks(kces_dir, pylibs)
    print('缺词条标签：    %d 条' % len(fallback))
    return None, _as_kinds(fallback)


def _src_code(kces_dir, pylibs, dump):
    code = _code_literals(kces_dir)
    print('程序集字面量：  %d 条' % len(code))
    return None, _as_kinds(code)


def _src_parts(kces_dir, pylibs, dump):
    rows, stats = _menuassets_rows(kces_dir, pylibs)
    names = sum(1 for r in rows if r[1] == 'name')
    print('部件菜单：     %d 条（部件名 %d / 说明 %d），%d 个包承载 / %d 个 .menuassets / %d 个 Menu'
          % (len(rows), names, len(rows) - names, stats['carriers'], stats['assets'], stats['menus']))
    out = {}
    for text, kind, _category, _rel, _menu in rows:
        out.setdefault(text, {'kinds': set(), 'terms': []})['kinds'].add(kind)
    return None, out


def _src_runtime(kces_dir, pylibs, dump):
    runtime = _runtime_literals(dump)
    if dump:
        print('运行期 dump：   %d 条' % len(runtime))
    return None, _as_kinds(runtime)


#: 来源登记表；顺序即打印顺序，不影响合并结果
SOURCES = (_src_language_table, _src_ui, _src_term_fallbacks, _src_code, _src_parts, _src_runtime)


def _sources(kces_dir, pylibs=None, dump=None, parts=True):
    """按 `SOURCES` 汇总全部来源，返回 (terms, merged)。"""
    terms = {}
    merged = {}
    for source in SOURCES:
        if source is _src_parts and not parts:
            continue
        src_terms, items = source(kces_dir, pylibs, dump)
        if src_terms is not None:
            terms = src_terms
        for text, item in items.items():
            slot = merged.setdefault(text, {'kinds': set(), 'terms': []})
            slot['kinds'].update(item['kinds'])
            if item['terms']:
                slot['terms'] = item['terms']
    return terms, merged


def _official_map(terms):
    """日文 -> 官方中文。语言表里本来就填了中文的条目，直接用它最准。"""
    out = {}
    for _term, (ja, zh) in terms.items():
        if ja and zh and CJK.search(ja):
            out.setdefault(ja, zh)
    return out


def _write_sources(outdir, merged):
    with io.open(os.path.join(outdir, 'kces_sources.tsv'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('# 原文\t来源\tTerm\n')
        for text in sorted(merged, key=lambda s: (len(s), s)):
            kinds = '+'.join(sorted(merged[text]['kinds']))
            f.write(_esc(text) + '\t' + kinds + '\t' + _esc(';'.join(merged[text]['terms'][:3])) + '\n')


def _write_todo(outdir, todo):
    with io.open(os.path.join(outdir, 'kces_todo.tsv'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('# 原文\t译文\n')
        for text in todo:
            f.write(_esc(text) + '\t\n')


def collect(kces_dir=None, outdir=None, pylibs=None, split=0, dump=None, parts=True):
    """扫描全部来源，产出可译清单。

    判"已入库"只看编辑器发行包真正带走的 kces_*.jsonl——本体译文里有同一句不算数，
    两个包各自独立分发。
    """
    kces_dir = kces_dir or resolve_kces_dir()
    outdir = outdir or os.path.join(BUILD_DIR, 'kces')
    os.makedirs(outdir, exist_ok=True)

    _terms, merged = _sources(kces_dir, pylibs, dump, parts=parts)
    shipped = _shipped_originals()
    main_table = _main_table()
    todo = sorted((t for t in merged if t not in shipped), key=lambda s: (len(s), s))
    borrowable = [t for t in todo if t in main_table]

    _write_sources(outdir, merged)
    _write_todo(outdir, todo)

    lines = ['# 角色编辑器文案收集',
             '',
             '  来源合计（去重）: %d' % len(merged),
             '  已在随包译文里   : %d' % (len(merged) - len(todo)),
             '  可借用本体译法   : %d  （kces sync 直接搬，不必重译）' % len(borrowable),
             '  需要新翻         : %d' % (len(todo) - len(borrowable))]
    io.open(os.path.join(outdir, 'collect_report.txt'), 'w', encoding='utf-8', newline='\n').write('\n'.join(lines))
    print('\n'.join(lines))
    print('待译清单 ->', os.path.join(outdir, 'kces_todo.tsv'))
    for text in todo[:10]:
        print('  ', repr(text[:60]))

    if split > 0:
        _write_batches(todo, outdir, split)
    return 0


def parts(kces_dir=None, outdir=None, pylibs=None, jsonl=None):
    """只导出部件名与说明文本（`.menuassets`）这一类缺口。

    与 collect 分开的原因：这类文本结构规整（分类 + 短名词 / 一句话说明），适合按
    categoryText 分组统一术语后再翻；collect 里它已经作为第五个来源并入，这里只是它的
    专属视图，附带分类与来源包，便于判断哪一类还没翻。

    产出：
      kces_parts.tsv      全量清单（原文 / 种类 / 分类 / 容器 / menu）
      kces_parts_todo.tsv 缺口清单（喂给 kces pair）
      kces_parts.jsonl    --jsonl 指定时顺带写出，结构同 TSV
    """
    import json

    kces_dir = kces_dir or resolve_kces_dir()
    outdir = outdir or os.path.join(BUILD_DIR, 'kces')
    os.makedirs(outdir, exist_ok=True)

    rows, stats = _menuassets_rows(kces_dir, pylibs, log=print)
    if not rows:
        print('没扫到任何 .menuassets：先确认 --kces 指向编辑器目录（含 CR EditSystem.exe）')
        return 1

    shipped = _shipped_originals()
    by_text = {}
    for text, kind, category, rel, menu_file in rows:
        item = by_text.setdefault(text, {'kinds': [], 'category': category,
                                         'container': rel, 'menu': menu_file})
        if kind not in item['kinds']:
            item['kinds'].append(kind)

    ordered = sorted(rows, key=lambda r: (len(r[0]), r[0]))
    with io.open(os.path.join(outdir, 'kces_parts.tsv'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('# 原文\t种类\t分类\t容器\tmenu\n')
        for text, kind, category, rel, menu_file in ordered:
            f.write('\t'.join([_esc(text), kind, _esc(category), _esc(rel), _esc(menu_file)]) + '\n')

    todo = sorted((t for t in by_text if t not in shipped), key=lambda s: (len(s), s))
    with io.open(os.path.join(outdir, 'kces_parts_todo.tsv'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('# 原文\t译文\n')
        for text in todo:
            f.write(_esc(text) + '\t\n')

    if jsonl:
        with io.open(jsonl, 'w', encoding='utf-8', newline='\n') as f:
            for text in todo:
                item = by_text[text]
                f.write(json.dumps({'original': text, 'kinds': item['kinds'],
                                    'category': item['category'],
                                    'container': item['container'],
                                    'menu': item['menu']}, ensure_ascii=False) + '\n')

    from collections import Counter
    names = sum(1 for r in rows if r[1] == 'name')
    cats = Counter(by_text[t]['category'] or '(null_mpn)' for t in todo)
    lines = ['# 部件菜单（.menuassets）',
             '',
             '  .aba 包            : %d 个（其中承载菜单 %d 个）' % (stats['bundles'], stats['carriers']),
             '  .menuassets        : %d 个，Menu %d 个' % (stats['assets'], stats['menus']),
             '  唯一文本           : %d 条（部件名 %d / 说明 %d）' % (len(by_text), names, len(rows) - names),
             '  已在随包译文里      : %d' % (len(by_text) - len(todo)),
             '  待译               : %d' % len(todo),
             '  读取/解码失败       : %d' % stats['failed'],
             '']
    if todo:
        lines.append('  待译最多的分类：')
        for name, count in cats.most_common(10):
            lines.append('    %-18s %d' % (name, count))
    report = '\n'.join(lines)
    io.open(os.path.join(outdir, 'kces_parts_report.txt'), 'w',
            encoding='utf-8', newline='\n').write(report)
    print('\n' + report)
    print('清单 -> %s' % os.path.join(outdir, 'kces_parts.tsv'))
    print('待译 -> %s' % os.path.join(outdir, 'kces_parts_todo.tsv'))
    return 0


def sync(kces_dir=None, outdir=None, pylibs=None, dump=None, out=None, parts=True):
    """把本体已有的译法搬进编辑器包，只留真正需要新翻的缺口。

    两个包独立分发，所以本体译文里有的句子编辑器未必带得上；这里按需复制一份到
    kces_shared.jsonl。语境不同的词由 kces_overrides.tsv 覆盖——例如 `なし` 在本体里
    是水果"梨"，在编辑器里是"无"。
    """
    import json

    kces_dir = kces_dir or resolve_kces_dir()
    outdir = outdir or os.path.join(BUILD_DIR, 'kces')
    out = out or os.path.join(TRANS_DIR, 'kces_shared.jsonl')
    os.makedirs(outdir, exist_ok=True)

    _terms, merged = _sources(kces_dir, pylibs, dump, parts=parts)
    shipped = _shipped_originals(ignore_shared=True)
    main_table = _main_table()
    overrides = _overrides()
    official = _official_map(_terms)

    picked = {}
    for text in merged:
        if text in shipped:
            continue
        if text in overrides:
            picked[text] = overrides[text]
        elif text in official:
            picked[text] = official[text]
        elif text in main_table:
            picked[text] = main_table[text]

    with io.open(out, 'w', encoding='utf-8', newline='\n') as f:
        for text in sorted(picked):
            f.write(json.dumps({'original': text, 'text': picked[text]}, ensure_ascii=False) + '\n')

    stale = sorted(t for t in overrides if t in shipped)
    leftover = sorted((t for t in merged if t not in shipped and t not in picked),
                      key=lambda s: (len(s), s))

    lines = ['# 角色编辑器译文补齐',
             '',
             '  借用本体 / 覆盖后写入: %d' % len(picked),
             '  仍缺（需翻译）      : %d' % len(leftover),
             '  已随包发走的覆盖项  : %d' % len(stale)]
    io.open(os.path.join(outdir, 'sync_report.txt'), 'w', encoding='utf-8', newline='\n').write('\n'.join(lines))
    print('\n'.join(lines))
    print('补齐 ->', out)
    for text in leftover[:20]:
        print('  缺', repr(text[:60]))
    return 0


def _write_batches(todo, outdir, size):
    """切批给译者：批内是纯原文，一行一条。换行与制表符保持 TSV 转义写法。"""
    bdir = os.path.join(outdir, 'batches')
    if os.path.isdir(bdir):
        for name in os.listdir(bdir):
            os.remove(os.path.join(bdir, name))
    os.makedirs(bdir, exist_ok=True)

    n = 0
    for start in range(0, len(todo), size):
        n += 1
        chunk = todo[start:start + size]
        base = os.path.join(bdir, 'k_%03d' % n)
        with io.open(base + '.tsv', 'w', encoding='utf-8', newline='\n') as f:
            f.write('# 原文\t译文\n')
            for text in chunk:
                f.write(_esc(text) + '\t\n')
        with io.open(base + '.txt', 'w', encoding='utf-8', newline='\n') as f:
            for text in chunk:
                f.write(_esc(text) + '\n')
    print('%d 条切成 %d 批（每批 %d）-> %s' % (len(todo), n, size, bdir))
    return n


def pair(tsv=None, raw=None, out=None, outdir=None):
    """把纯译文与待译清单配对成 JSONL，校验不过就不落盘。"""
    from .pairing import ENGINE_TOKEN, read_plain_lines, validate, write_jsonl

    tsv = tsv or os.path.join(BUILD_DIR, 'kces', 'kces_todo.tsv')
    if not os.path.exists(tsv):
        raise SystemExit('找不到待译清单：%s（先运行 kces collect）' % tsv)
    if not raw:
        raise SystemExit('缺少 --raw：译好的纯文本文件（一行对一行）')
    if not os.path.exists(raw):
        raise SystemExit('找不到译文：' + raw)

    src = []
    for line in io.open(tsv, encoding='utf-8'):
        line = line.rstrip('\n')
        if not line or line.startswith('#'):
            continue
        src.append(_unesc(line.split('\t')[0]))

    dst = [_unesc(x) for x in read_plain_lines(raw)]
    problems = validate(src, dst, allow_same=True, token_pattern=ENGINE_TOKEN)
    if problems:
        print('校验失败，未生成 JSONL：')
        for p in problems:
            print('  -', p)
        return 1

    if not out:
        import re
        existing = [f for f in os.listdir(TRANS_DIR) if re.fullmatch(r'kces_(\d+)\.jsonl', f)]
        nxt = max((int(re.search(r'(\d+)', f).group(1)) for f in existing), default=0) + 1
        out = os.path.join(TRANS_DIR, 'kces_%03d.jsonl' % nxt)
    if not out.endswith('.jsonl'):
        out += '.jsonl'

    n = write_jsonl(out, src, dst)
    print('%d 条 -> %s' % (n, os.path.basename(out)))
    return 0


def _unesc(s):
    return (s.replace('\\t', '\t').replace('\\r', '\r').replace('\\n', '\n')
             .replace('\\\\', '\\'))


def _unesc_nl(s):
    """只还原换行转义，不碰反斜杠本身：译文里可能有正当的反斜杠。"""
    return s.replace('\\r\\n', '\n').replace('\\n', '\n').replace('\\r', '\r')
