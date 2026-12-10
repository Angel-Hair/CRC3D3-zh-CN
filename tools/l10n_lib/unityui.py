"""从 data.unity3d 离线导出 UI 预制体的静态文本。

发行版把 MonoBehaviour 的类型树剥掉了，直接读会报
`Expected to read N bytes, but only read 32 bytes`（UnityPy issue #289 同款）。
解法是用游戏自带的 Managed DLL 反向重建类型树 —— 见 UnityPy README：

    pip install TypeTreeGeneratorAPI
    generator = TypeTreeGenerator(unity_version)
    generator.load_local_game(game_root)
    env.typetree_generator = generator

本作是 Mono 后端（`_Data/Managed/*.dll` 齐全，没有 GameAssembly.dll），
所以 `load_local_game` 能用；实测 30,222 / 30,260 个 MonoBehaviour 都能读出来。
"""
import io
import json
import os
import re

from .catalog import load_table
from .paths import BUILD_DIR, resolve_game_dir

ASSET_REL = os.path.join('CRC 3D 3_Data', 'data.unity3d')
CJK = re.compile(r'[\u3040-\u30ff\u4e00-\u9fff]')
CTRL = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f]')
TEXT_FIELDS = ('m_text', 'm_Text')


def _imports():
    try:
        import UnityPy
    except ImportError:
        raise SystemExit('需要 UnityPy：pip install -r tools/requirements.txt')
    try:
        from UnityPy.helpers.TypeTreeGenerator import TypeTreeGenerator
    except ImportError:
        raise SystemExit(
            '需要 TypeTreeGeneratorAPI 才能读 UI 预制体（类型树被剥离）：\n'
            '    pip install TypeTreeGeneratorAPI')
    return UnityPy, TypeTreeGenerator


def export(game_dir=None, outdir=None):
    UnityPy, TypeTreeGenerator = _imports()
    game_dir = game_dir or resolve_game_dir()
    outdir = outdir or os.path.join(BUILD_DIR)
    os.makedirs(outdir, exist_ok=True)

    asset = os.path.join(game_dir, ASSET_REL)
    if not os.path.exists(asset):
        raise SystemExit('找不到 ' + asset)

    env = UnityPy.load(asset)
    version = next(iter(env.objects)).assets_file.unity_version
    print('Unity 版本:', version)

    gen = TypeTreeGenerator(version)
    gen.load_local_game(game_dir)
    env.typetree_generator = gen

    names = {}
    rows = {}
    ok = fail = 0
    for o in env.objects:
        try:
            if o.type.name == 'GameObject':
                names[o.path_id] = o.read_typetree().get('m_Name', '')
                continue
            if o.type.name != 'MonoBehaviour':
                continue
            tree = o.read_typetree()
            ok += 1
        except Exception:
            fail += 1
            continue
        if not isinstance(tree, dict):
            continue
        go = tree.get('m_GameObject')
        gid = go.get('m_PathID') if isinstance(go, dict) else None
        for f in TEXT_FIELDS:
            v = tree.get(f)
            if not isinstance(v, str) or len(v) < 2:
                continue
            if not CJK.search(v) or CTRL.search(v):
                continue
            if v not in rows:
                rows[v] = {'field': f, 'go': names.get(gid, ''), 'count': 0}
            rows[v]['count'] += 1

    print('MonoBehaviour 读取成功 %d / 失败 %d' % (ok, fail))
    print('去重后 UI 静态文本 %d 条' % len(rows))

    table = load_table()
    missing = [t for t in rows if t not in table]

    path = os.path.join(outdir, 'ui3d_text.jsonl')
    with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
        for t, meta in sorted(rows.items(), key=lambda kv: (len(kv[0]), kv[0])):
            f.write(json.dumps({'text': t, **meta}, ensure_ascii=False) + '\n')

    print('译文表已有 %d 条，缺口 %d 条' % (len(rows) - len(missing), len(missing)))
    print('-> %s' % path)

    if missing:
        pend = os.path.join(outdir, 'ui3d_pending.tsv')
        with io.open(pend, 'w', encoding='utf-8', newline='\n') as f:
            f.write('# 原文\t译文\n')
            for s in sorted(missing, key=lambda x: (len(x), x)):
                f.write(s.replace('\\', '\\\\').replace('\t', '\\t')
                        .replace('\r', '\\r').replace('\n', '\\n') + '\t\n')
        print('待译清单 -> %s' % pend)

    return rows
