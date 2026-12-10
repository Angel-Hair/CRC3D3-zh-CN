"""csv.aba 数据表离线导出。

游戏把大量界面/内容文案放在 `GameData/assets/csv.aba` 里，每个表是一段
MessagePack，压缩后作为 TextAsset 存放。以前认为"离线不可靠提取"，实际格式是：

  未压缩：  [0, [1000, {id: [字段...]}, ...], ...]
  压缩：    [ext('b', [块1字节数, 块2字节数, ...]), <lz4 块>, ...]

`ext.data` 是一串 MessagePack int，等于各块解压后的字节数；**各块解压后必须按
顺序拼接**，拼出来才是一份完整 MessagePack 文档（逐块单独解会报 incomplete input，
这正是之前"只能解出残片"的原因）。

`.nei`（edit_* 等 10 个）不是这套体系，是 ID 列表，没有文本，直接跳过。

用途：这些表里的文案以前只能靠实机 dump 收集，必须玩到那个界面才有；
有了本模块就能一次性全导出来翻译。
"""
import io
import json
import os
import re
import sys

from .catalog import load_table
from .paths import BUILD_DIR, resolve_game_dir

REL_ABA = os.path.join('GameData', 'assets', 'csv.aba')

JP = re.compile(r'[\u3040-\u30ff]')
CJK = re.compile(r'[\u3040-\u30ff\u4e00-\u9fff]')
NOISE_CHARS = set('■□●○▲△◆◇★☆')
ZW = ('\u200b', '\u200c', '\u200d')

# 已知的名称库：这些是给玩家随机起名用的日文姓名，翻了反而奇怪
NAME_POOL_ROW_LEN = 5


def _assets(game_dir=None):
    try:
        import UnityPy
    except ImportError:
        raise SystemExit('需要 UnityPy：pip install -r tools/requirements.txt')
    path = os.path.join(game_dir or resolve_game_dir(), REL_ABA)
    if not os.path.exists(path):
        raise SystemExit('找不到 csv.aba：' + path)
    env = UnityPy.load(path)
    out = []
    for o in env.objects:
        if o.type.name != 'TextAsset':
            continue
        d = o.read()
        name = getattr(d, 'm_Name', '?')
        raw = d.m_Script
        if isinstance(raw, str):
            raw = raw.encode('utf-8', 'surrogateescape')
        out.append((name, bytes(raw)))
    return out


def _ext_ints(edata):
    out, i, n = [], 0, len(edata)
    while i < n:
        b = edata[i]
        if b == 0xcc and i + 2 <= n:
            out.append(edata[i + 1]); i += 2
        elif b == 0xcd and i + 3 <= n:
            out.append(int.from_bytes(edata[i + 1:i + 3], 'big')); i += 3
        elif b == 0xce and i + 5 <= n:
            out.append(int.from_bytes(edata[i + 1:i + 5], 'big')); i += 5
        elif b == 0xcf and i + 9 <= n:
            out.append(int.from_bytes(edata[i + 1:i + 9], 'big')); i += 9
        else:
            i += 1
    return out


def decode(raw):
    """把一张表的 TextAsset 解成 Python 对象。"""
    import lz4.block
    import msgpack

    v = msgpack.unpackb(raw, raw=False, strict_map_key=False)
    if not (isinstance(v, list) and v and isinstance(v[0], msgpack.ExtType)):
        return v
    sizes = _ext_ints(v[0].data)
    blobs = [x for x in v[1:] if isinstance(x, (bytes, bytearray))]
    if not blobs or len(blobs) != len(sizes):
        raise ValueError('分块数 %d 与尺寸数 %d 不一致' % (len(blobs), len(sizes)))
    joined = b''.join(lz4.block.decompress(bytes(b), uncompressed_size=s)
                      for b, s in zip(blobs, sizes))
    return msgpack.unpackb(joined, raw=False, strict_map_key=False)


def load_tables(game_dir=None):
    """-> (tables, failed)：tables 是 name -> 解析后对象。"""
    tables, failed = {}, []
    for name, raw in _assets(game_dir):
        if name.endswith('.json') or not name.endswith('.neimp'):
            continue
        try:
            tables[name] = decode(raw)
        except Exception as e:
            failed.append((name, str(e)[:80]))
    return tables, failed


def _is_name_pool(csvdata):
    """`[id, 姓, 名, 昵称]` 这种规整的行就是随机姓名库。"""
    if not (isinstance(csvdata, list) and len(csvdata) >= 2):
        return False
    rows = csvdata[1]
    if not isinstance(rows, dict) or not rows:
        return False
    for row in rows.values():
        if not (isinstance(row, list) and len(row) == NAME_POOL_ROW_LEN):
            return False
        tail = row[2:]
        if not all(isinstance(x, str) and 1 <= len(x) <= 12 for x in tail):
            return False
    return True


def _walk_strings(obj, out, in_name_pool=False):
    if isinstance(obj, str):
        if not in_name_pool:
            out.append(obj)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            _walk_strings(k, out, in_name_pool)
            _walk_strings(v, out, in_name_pool)
    elif isinstance(obj, (list, tuple)):
        pool = _is_name_pool(obj)
        for v in obj:
            _walk_strings(v, out, in_name_pool or pool)


# 数据表里混着少量条件表达式（例如 `GetManFlag('ロマンス解禁') && GetMaidStatus(...) >= 4`）。
# 它们含假名但会被当成文案切进批次，翻出来反而破坏数据逻辑，必须排除。
LOGIC_EXPR = re.compile(r'&&|\|\||^\s*[A-Za-z_]\w*\s*\(')


def _usable(s):
    if not (2 <= len(s) <= 500):
        return False
    if not CJK.search(s):
        return False
    if any(c in NOISE_CHARS for c in s):
        return False
    if any(z in s for z in ZW):
        return False
    if LOGIC_EXPR.search(s):
        return False
    return True


def _esc(s):
    return (s or '').replace('\\', '\\\\').replace('\t', '\\t').replace('\r', '\\r').replace('\n', '\\n')


def export(game_dir=None, outdir=None):
    outdir = outdir or os.path.join(BUILD_DIR, 'csv')
    os.makedirs(outdir, exist_ok=True)

    tables, failed = load_tables(game_dir)
    table = load_table()

    per = []
    all_uniq = []
    for name in sorted(tables):
        ss = []
        _walk_strings(tables[name], ss)
        uniq = [s for s in dict.fromkeys(ss) if _usable(s)]
        miss = [s for s in uniq if s not in table]
        per.append((name, len(uniq), len(miss)))
        all_uniq.extend(miss)

    pending = sorted(dict.fromkeys(all_uniq), key=lambda s: (len(s), s))

    with io.open(os.path.join(outdir, 'csv_pending.tsv'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('# 原文\n')
        for s in pending:
            f.write(_esc(s) + '\n')

    lines = ['# csv.aba 数据表导出报告', '']
    lines.append('  解出表 %d 张，失败 %d 张' % (len(tables), len(failed)))
    for n, e in failed:
        lines.append('    失败 %-40s %s' % (n, e))
    lines += ['', '## 各表文案', '', '  表\t文案\t缺译']
    for name, tot, miss in per:
        lines.append('  %s\t%d\t%d' % (name, tot, miss))
    lines += ['', '## 汇总',
              '  表内可译文案 %d 条' % sum(p[1] for p in per),
              '  其中译文表没有的 %d 条' % len(pending),
              '  待译清单 -> %s' % os.path.join(outdir, 'csv_pending.tsv')]
    io.open(os.path.join(outdir, 'csv_report.txt'), 'w', encoding='utf-8', newline='\n').write('\n'.join(lines))

    print('\n'.join(lines))
    return pending


def batches(size=400, outdir=None):
    """把待译清单切成批次，格式与 `script pair` 兼容（原文\\t译文）。"""
    outdir = outdir or os.path.join(BUILD_DIR, 'csv')
    src = os.path.join(outdir, 'csv_pending.tsv')
    if not os.path.exists(src):
        raise SystemExit('先运行 l10n.py csv export：' + src)
    bdir = os.path.join(outdir, 'batches')
    os.makedirs(bdir, exist_ok=True)
    for f in os.listdir(bdir):
        if f.endswith('.tsv'):
            os.remove(os.path.join(bdir, f))

    items = []
    for line in io.open(src, encoding='utf-8'):
        line = line.rstrip('\n')
        if not line or line.startswith('#'):
            continue
        items.append(line)

    n = 0
    for i in range(0, len(items), size):
        n += 1
        with io.open(os.path.join(bdir, 'x_%03d.tsv' % n), 'w', encoding='utf-8', newline='\n') as f:
            f.write('# 原文\t译文\n')
            for s in items[i:i + size]:
                f.write(s + '\t\n')
    print('切批 %d 条 -> %d 批（每批 %d 条）-> %s' % (len(items), n, size, bdir))
    return n
