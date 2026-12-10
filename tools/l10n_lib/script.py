"""script.arc 提取、切批、译文配对。"""
import io
import json
import os
import re

from .catalog import load_table
from .paths import BUILD_DIR, ROOT, TRANS_DIR, resolve_game_dir
from .warc import parse_warc

TAG = re.compile(r'\[[^\]]*\]|<[^>]*>|%[^%\s]{1,24}%')
BRACKET = re.compile(r'\[[^\[\]\n]{1,60}\]')
KANJI = re.compile(r'[\u4e00-\u9fff]')
JP = re.compile(r'[\u3040-\u30ff\u4e00-\u9fff]')
CODE_TAGGED = re.compile(
    r'(instanceof|typeof|\bvar\s|\bfunction\s|=>|\breturn\s|\brelease\s*\(|\bdm\s*\(|_dmlist|drawstr'
    r'|\[tmp\[|\[Array\]|\[Dictionary\]|\[intrandom|\["|"\s*\+|\+\s*"'
    r'|GetRandomScenarioName|GetCurrentCameraPos|___tmp_)')


def tagged_kind(s):
    """含括号的行分三类：可译对白 / 纯占位符 / 引擎代码。"""
    if CODE_TAGGED.search(s):
        return 'code'
    if not JP.search(s):
        return 'skip'
    return 'text'


def token_signature(s):
    import collections
    return collections.Counter(BRACKET.findall(s))

SMALL_KANA = set('っゃゅょぁぃぅぇぉャュョァィゥェォ')
JUNK = re.compile(r'^[\{\}\[\]\(\)\|<>=\*\+/\\…。、・\s]+$')
CODE_WORDS = {'else', 'if', 'endif', 'br', 'clear', 'wait', 'end', 'return'}
STRIP = re.compile(r'[\s…。、・！？!?ー~～「」『』,.\-—]+')
STRUCT = '「」『』…！？'


def is_trivial_moan(s):
    core = STRIP.sub('', s)
    if len(core) >= 3 and len(set(core)) <= 1:
        return True
    if len(core) >= 5 and len(set(core)) <= 2:
        return True
    return False


def classify(s):
    t = s.strip()
    if not t or JUNK.match(t) or t.lower() in CODE_WORDS:
        return 'junk'
    if KANJI.search(t):
        return 'dialogue'
    # 无汉字的行里，只有「很短 + 小假名占比高」才当拟声。
    # 旧判据是 `len<=4 or 小假名>=12%`，`っ` 又极常见，于是
    # 「なんで？」「え？」「わかったよ。それじゃ――」「そっか。」这类真对白
    # 全被判成拟声，既不进对白批次也不翻译，实机一直显示日文。
    if len(t) <= 8:
        small = sum(1 for c in t if c in SMALL_KANA)
        if small / max(1, len(t)) >= 0.30:
            return 'moan'
    return 'dialogue'


# 裸 JS 语句的特征。正常对白里几乎不会出现 `||` / `==`。
CODE_LINE = re.compile(r'\|\||==|!=|\)\s*;\s*$|IsUnreadLoverRoute|toLowerCase|\.length\b')

# script.arc 里有两类"不是文案"的行，1.3.7 起必须挡住，否则会进批次：
#   1. `:` 开头的 KAG 注释行（`:@MotionOffset ...`、`:\t@ChoicesSet ...`）
#   2. 剧本里整段内嵌的 JS 库（class / function / var / return / 花括号 / `//` 注释）
# 旧版本只挡了 `@*;#` 开头和少量裸 JS，于是 `// 現在のカメラ…`、
# `function GetCurrentCameraPos()`、`return "渡されたのが…";` 都被当成对白切进批次。
JS_LINE = re.compile(
    r'^(?://|/\*)'
    r'|^(?:function|class|var|let|const|return|if|else|for|while|switch|try|catch|finally'
    r'|case|break|continue|throw|new|delete|typeof)\b'
    r'|^[{}]$'
    r'|^[)\]}]'
    r'|;\s*$')


def is_text_line(s):
    s = s.strip()
    if not s or s[0] in '@*;#:':
        return False
    if re.fullmatch(r'[-=─-╌\s]+', s):
        return False
    # 少数剧本行是裸 JS（不以 @ 开头），以前会被当成对白切进批次，
    # 例如 `return flag == 0 || (...).toLowerCase() == "false";`。
    if CODE_LINE.search(s):
        return False
    if JS_LINE.search(s):
        return False
    return True


def default_arc(game_dir=None):
    """默认的 script.arc 路径：<游戏目录>/GameData/script.arc。"""
    path = os.path.join(resolve_game_dir(game_dir), 'GameData', 'script.arc')
    if not os.path.isfile(path):
        raise SystemExit('找不到剧本归档：%s\n'
                         '  用 --game 指定游戏根目录，或运行 python tools\\l10n.py doctor 自检。' % path)
    return path


# 选项文案藏在标签属性里（@ChoicesSet text="..."），这类行以前被整行跳过，
# 导致选项和一部分旁白永远进不了批次。实测本作有 9,614 处。
TAG_ATTRS = re.compile(r'\b(label|text)="((?:[^"]|"")*)"')


def choice_entry(line):
    """`@ChoicesSet` 行 -> (label, text)；不是该标签或没有 text 时返回 None。"""
    s = line.strip()
    if not s.startswith('@ChoicesSet'):
        return None
    attrs = {}
    for key, value in TAG_ATTRS.findall(s):
        attrs[key] = value.replace('""', '"').strip()
    text = attrs.get('text')
    if not text:
        return None
    return attrs.get('label', ''), text


def tag_text(line):
    """从 `@ChoicesSet label="..." text="..."` 这类标签行里取出可译文本。"""
    entry = choice_entry(line)
    return entry[1] if entry else None


# 系统消息（右侧弹窗）藏在 @eval 的 JS 表达式里：
#   @eval exp="CallSystemMessage('オートセーブしました。\nコンフィグから…')"
# 这类行以 `@` 开头，is_text_line() 会整行跳过，所以必须单独扫一遍。
# 实测 411 处调用全是纯单引号字面量，没有拼接、没有双引号参数。
SYSTEM_CALL = re.compile(r"CallSystemMessage\s*\(\s*'((?:[^'\\]|\\.)*)'\s*\)")

# 装饰分隔行：`-----标题-----`、`〓〓第1章〓〓`。它们出现在 @ChoicesSet 里，
# 会真的显示成玩法菜单的分隔条，但内容多为内部代号，单独归类、不进对白批次。
# 注意：`─`(U+2500) 在本作剧本里是正常破折号对白（`──でも、気づいたの。`），不能算装饰符。
SEP = re.compile(r'^([-=〓■□◆◇★☆]{2,})(.*?)\1$')

_JS_ESCAPES = {'n': '\n', 'r': '\r', 't': '\t', "'": "'", '"': '"', '\\': '\\'}


def js_unescape(s):
    """还原 JS 单引号字符串里的转义。`\\n` 在展示时是真实换行。"""
    out = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c == '\\' and i + 1 < n:
            e = s[i + 1]
            out.append(_JS_ESCAPES.get(e, e))
            i += 2
            continue
        out.append(c)
        i += 1
    return ''.join(out)


def separator_text(s):
    """装饰分隔行返回中间那段文字，否则返回 None。"""
    m = SEP.match(s.strip())
    return m.group(2).strip() if m else None


def _esc(s):
    """TSV 行转义：反斜杠先行，再转义换行/制表符。"""
    return (s.replace('\\', '\\\\').replace('\t', '\\t')
             .replace('\r', '\\r').replace('\n', '\\n'))


def _unesc(s):
    """`_esc` 的逆运算，单趟扫描，避免链式 replace 的次序问题。"""
    out = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c == '\\' and i + 1 < n:
            e = s[i + 1]
            out.append({'n': '\n', 'r': '\r', 't': '\t', '\\': '\\'}.get(e, e))
            i += 2
            continue
        out.append(c)
        i += 1
    return ''.join(out)


def extract(arc, outdir=None, batch_size=800, only_missing=False, include_tagged=True,
            tagged_batch_size=400, sys_batch_size=400):
    outdir = outdir or os.path.join(BUILD_DIR, 'script')
    bdir = os.path.join(outdir, 'batches')
    os.makedirs(bdir, exist_ok=True)

    done = load_table() if only_missing else {}

    entry_lines = []
    system_raw = []
    total = junk = trivial = 0

    for body in parse_warc(arc):
        try:
            txt = body.decode('utf-8-sig')
        except UnicodeDecodeError:
            txt = body.decode('utf-8', 'replace')
        lines = []
        for ln in txt.split('\n'):
            ln = ln.rstrip('\r')
            for m in SYSTEM_CALL.finditer(ln):
                system_raw.append(m.group(1))
            t = tag_text(ln)
            if t is not None:
                total += 1
                if classify(t) != 'junk' and not (classify(t) == 'moan' and is_trivial_moan(t)):
                    lines.append(t)
                continue
            if not is_text_line(ln):
                continue
            s = ln.strip()
            total += 1
            kind = classify(s)
            if kind == 'junk':
                junk += 1
                continue
            if kind == 'moan' and is_trivial_moan(s):
                trivial += 1
                continue
            lines.append(s)
        entry_lines.append(lines)

    per_entry = [sum(1 for s in ls if classify(s) == 'dialogue') for ls in entry_lines]
    order = sorted(range(len(entry_lines)), key=lambda i: -per_entry[i])
    seq = []
    for i in order:
        seq.extend(entry_lines[i])

    dialog, moan, tagged, tagged_skip, separators = [], [], [], [], []
    seen = set()
    for s in seq:
        if s in seen:
            continue
        seen.add(s)
        if separator_text(s) is not None:
            separators.append(s)
        elif TAG.search(s):
            kind = tagged_kind(s)
            if kind != 'text':
                tagged_skip.append(s)
            elif s not in done:
                tagged.append(s)
        elif classify(s) == 'moan':
            moan.append(s)
        elif s not in done:
            dialog.append(s)

    # 系统消息（右侧弹窗）：@eval 里的 CallSystemMessage 参数
    system, seen_sys = [], set()
    for raw in system_raw:
        v = js_unescape(raw).strip()
        if not v or v in seen_sys:
            continue
        seen_sys.add(v)
        if v in done:
            continue
        system.append(v)

    for f in os.listdir(bdir):
        if f.endswith('.tsv'):
            os.remove(os.path.join(bdir, f))

    def write_batches(prefix, items, size):
        # TSV 是行式格式，条目内的反斜杠与换行/制表符必须转义；`pair` 会自动还原。
        n = 0
        for i in range(0, len(items), size):
            n += 1
            path = os.path.join(bdir, f'{prefix}_{n:03d}.tsv')
            with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
                f.write('# 原文\t译文\n')
                for t in items[i:i + size]:
                    f.write(_esc(t) + '\t\n')
        return n

    nd = write_batches('s', dialog, batch_size)
    nt = write_batches('t', tagged, tagged_batch_size) if include_tagged else 0
    ns = write_batches('sys', system, sys_batch_size)

    with io.open(os.path.join(outdir, 'script_dialogue.jsonl'), 'w', encoding='utf-8', newline='\n') as f:
        for t in dialog:
            f.write(json.dumps({'text': t}, ensure_ascii=False) + '\n')
    with io.open(os.path.join(outdir, 'script_system.jsonl'), 'w', encoding='utf-8', newline='\n') as f:
        for t in system:
            f.write(json.dumps({'text': t}, ensure_ascii=False) + '\n')
    with io.open(os.path.join(outdir, 'script_separators.jsonl'), 'w', encoding='utf-8', newline='\n') as f:
        for t in separators:
            f.write(json.dumps({'text': t}, ensure_ascii=False) + '\n')
    with io.open(os.path.join(outdir, 'script_tagged.jsonl'), 'w', encoding='utf-8', newline='\n') as f:
        for t in tagged:
            f.write(json.dumps({'text': t}, ensure_ascii=False) + '\n')
    with io.open(os.path.join(outdir, 'script_tagged_skip.jsonl'), 'w', encoding='utf-8', newline='\n') as f:
        for t in tagged_skip:
            f.write(json.dumps({'text': t}, ensure_ascii=False) + '\n')
    with io.open(os.path.join(outdir, 'script_moan.jsonl'), 'w', encoding='utf-8', newline='\n') as f:
        for t in moan:
            f.write(json.dumps({'text': t}, ensure_ascii=False) + '\n')
    with io.open(os.path.join(outdir, 'script_lines.jsonl'), 'w', encoding='utf-8', newline='\n') as f:
        for t in seq:
            f.write(json.dumps({'text': t}, ensure_ascii=False) + '\n')

    batch_lines = []
    for prefix, count, label in (
            ('s', nd, '普通对白'),
            ('t', nt, '含 [HF] 等占位符（保留占位符翻译）'),
            ('sys', ns, r'@eval CallSystemMessage 的系统消息（\n 已还原成真实换行）')):
        batch_lines.append(
            f'  {prefix}_001 ~ {prefix}_{count:03d}  {label}' if count
            else f'  （{label}：无缺口，未切批）')

    lines_out = [
        '## script.arc 提取结果',
        f'对白行总数        {total:,}',
        f'跳过：纯符号/代码 {junk:,}',
        f'跳过：无意义拟声  {trivial:,}',
        f'对白（本次切批）  {len(dialog):,} 条 / {sum(len(t) for t in dialog):,} 字  → {nd} 批',
        f'含占位符可译      {len(tagged):,} 条  → {nt} 批（t_ 前缀）',
        f'含占位符跳过      {len(tagged_skip):,} 条（引擎代码/纯占位符）',
        f'拟声（不译）      {len(moan):,} 条 / {sum(len(t) for t in moan):,} 字',
        f'系统消息（弹窗）  {len(system):,} 条 / {sum(len(t) for t in system):,} 字  → {ns} 批（sys_ 前缀）',
        f'装饰分隔行        {len(separators):,} 条（@ChoicesSet 里的 ----标题---- 之类，单独归类，未切批）',
        f'文本行合计        {len(seq):,}（去重 {len(set(seq)):,}）',
        '',
        f'## 批次：普通对白每批 {batch_size} 条，占位符对白每批 {tagged_batch_size} 条，'
        f'系统消息每批 {sys_batch_size} 条',
    ] + batch_lines
    io.open(os.path.join(outdir, 'script_stats.txt'), 'w', encoding='utf-8', newline='\n').write('\n'.join(lines_out))
    print('\n'.join(lines_out))
    return outdir


def signature(s):
    return tuple(s.count(c) for c in STRUCT)


def find_shift(src, dst, window=12):
    mism = [i for i in range(min(len(src), len(dst))) if signature(src[i]) != signature(dst[i])]
    if not mism:
        return None
    run_start = mism[0]
    prev = mism[0]
    for i in mism[1:]:
        if i - prev > 3:
            run_start = i
        elif i - run_start + 1 >= window:
            return run_start
        prev = i
    return run_start if len(mism) >= window else None


def batch_jsonl(src, prefix, size=400, outdir=None, only_missing=True):
    """把任意 JSONL（每行 {"text": ...}）切成 `pair` 能吃的批次。

    用于给 `script extract` 不产批次的那几类（例如被判为拟声的行）单独切批。
    """
    if not os.path.exists(src):
        raise SystemExit('找不到来源：' + src)
    outdir = outdir or os.path.join(BUILD_DIR, 'batches')
    os.makedirs(outdir, exist_ok=True)
    for f in os.listdir(outdir):
        if f.endswith('.tsv'):
            os.remove(os.path.join(outdir, f))

    done = load_table() if only_missing else {}
    items = []
    for line in io.open(src, encoding='utf-8'):
        line = line.strip()
        if not line:
            continue
        try:
            s = json.loads(line)['text']
        except Exception:
            continue
        if s in done:
            continue
        items.append(_esc(s))

    n = 0
    for i in range(0, len(items), size):
        n += 1
        with io.open(os.path.join(outdir, '%s_%03d.tsv' % (prefix, n)), 'w',
                     encoding='utf-8', newline='\n') as f:
            f.write('# 原文\t译文\n')
            for s in items[i:i + size]:
                f.write(s + '\t\n')
    print('%s：%d 条 -> %d 批（每批 %d）-> %s' % (os.path.basename(src), len(items), n, size, outdir))
    return n


def pair(batch_id, raw_path=None, out_name=None, batch_dir=None, unescape_newlines=False):
    bdir = batch_dir or os.path.join(BUILD_DIR, 'script', 'batches')
    tsv = os.path.join(bdir, f'{batch_id}.tsv')
    if not os.path.exists(tsv):
        raise SystemExit(f'找不到批次：{tsv}（先运行 script extract）')

    raw_path = raw_path or os.path.join(ROOT, 'translations', 'raw', f'{batch_id}.txt')
    if not os.path.exists(raw_path):
        raise SystemExit(f'找不到译文：{raw_path}')

    src = []
    for line in io.open(tsv, encoding='utf-8'):
        line = line.rstrip('\n')
        if not line or line.startswith('#'):
            continue
        src.append(line.split('\t')[0])

    dst = [line.rstrip('\n').strip() for line in io.open(raw_path, encoding='utf-8')]
    while dst and dst[-1] == '':
        dst.pop()

    if unescape_newlines or any('\\' in s for s in src):
        src = [_unesc(s) for s in src]
        dst = [_unesc(s) for s in dst]

    problems = []
    if len(src) != len(dst):
        problems.append(f'行数不一致：原文 {len(src)} 行，译文 {len(dst)} 行')
    empty = [i + 1 for i, d in enumerate(dst) if not d]
    if empty:
        problems.append(f'译文有 {len(empty)} 行为空：{empty[:10]}')
    from .catalog import KANA
    kana = [i + 1 for i, d in enumerate(dst) if KANA.search(d)]
    if kana:
        problems.append(f'译文含日文假名 {len(kana)} 行：{kana[:10]}')

    # 占位符必须原样保留：数量与种类都按行比对
    if len(src) == len(dst):
        bad_tokens = [i + 1 for i in range(len(src)) if token_signature(src[i]) != token_signature(dst[i])]
        if bad_tokens:
            problems.append(f'占位符不一致 {len(bad_tokens)} 行：{bad_tokens[:10]}')

    if len(src) == len(dst):
        n_mis = sum(1 for i in range(len(src)) if signature(src[i]) != signature(dst[i]))
        rate = n_mis / max(1, len(src))
        if rate > 0.10:
            shift = find_shift(src, dst)
            problems.append(f'疑似行错位：结构失配 {n_mis}/{len(src)} = {rate:.1%}'
                            + (f'，错位起点约第 {shift + 1} 行' if shift is not None else ''))

    if problems:
        print('校验失败，未生成 JSONL：')
        for p in problems:
            print('  -', p)
        return 1

    n = min(len(src), len(dst))
    if not out_name:
        prefix = 'script'
        if batch_id.startswith('t_'):
            prefix = 'script_tagged'
        elif batch_id.startswith('c_'):
            prefix = 'code'
        elif batch_id.startswith('sys_'):
            # 命名成 script_system_*：`terms check` 默认只查 script_*.jsonl，
            # 这样系统消息也会走严格术语校验
            prefix = 'script_system'
        existing = [f for f in os.listdir(TRANS_DIR)
                    if re.fullmatch(re.escape(prefix) + r'_(\d+)\.jsonl', f)]
        nxt = max((int(re.search(r'(\d+)', f).group(1)) for f in existing), default=0) + 1
        out_name = f'{prefix}_{nxt:03d}.jsonl'
    if not out_name.endswith('.jsonl'):
        out_name += '.jsonl'

    out = os.path.join(TRANS_DIR, out_name)
    with io.open(out, 'w', encoding='utf-8', newline='\n') as f:
        for i in range(n):
            f.write(json.dumps({'original': src[i], 'text': dst[i]}, ensure_ascii=False) + '\n')

    print(f'{batch_id}: {n} 条 -> {os.path.basename(out)}')
    return 0
