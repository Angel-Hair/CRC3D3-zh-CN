"""Sprite 引用核查：哪些贴图已经没有任何预制体在引用（游戏更新后判定弃用）。

核心口径：**只看两版对比，不看单版本是否为零。**
本作有一部分界面图按资源路径在运行时加载（图集 / Resources 预制体的依赖），
组件字段里没有指针，引用数天然为 0——实测 477 个目标里 85 个属于这种情况，
其中 57 张已发货的图在游戏里正常显示。所以判定表是：

  旧版有引用 + 新版 0 + 包里已无此图  → 确认弃用
  旧版有引用 + 新版 0 + 图仍在包里    → 可疑，需实机确认
  两版都是 0                          → 无法判定（多为运行时加载）
  仅次数变化                          → 无需处理

扫描范围：MonoBehaviour（Image/Button SpriteState/脚本字段）、SpriteRenderer、
ParticleSystemRenderer、AnimationClip 的 sprite 关键帧。PPtr 按
(FileID→外部文件名, PathID) 严格解析——PathID 只在单个 serialized file 内唯一，
跨文件按 PathID 猜会产生假引用。

用法：
  python tools/l10n.py sprites refs [--baseline <旧版目录>] [--out DIR] [--verbose]

输出（默认 build/gen/sprites/）：
  sprite_refs.tsv       canonical, refs, in_manifest, status, asset
  sprite_refs_lost.tsv  仅发现失去引用时生成：sprite, refs_baseline, status, asset, verdict
"""
import io
import os

from .paths import BUILD_DIR, resolve_game_dir
from .uitextures import BUNDLES, canonical, load_manifest, load_status

#: 会持有 sprite 引用的对象类型
SCAN_TYPES = ('MonoBehaviour', 'SpriteRenderer', 'ParticleSystemRenderer', 'AnimationClip')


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


# ------------------------------------------------------------------ 纯逻辑（可单测）

def walk_pptrs(node, out=None):
    """递归收集 typetree 里所有 PPtr（{'m_FileID','m_PathID'}），返回 [(file_id, path_id)]。

    碰到 PPtr 就停止下钻：PPtr 内部不会再有 PPtr。
    """
    if out is None:
        out = []
    if isinstance(node, dict):
        if 'm_PathID' in node:
            out.append((node.get('m_FileID') or 0, node.get('m_PathID') or 0))
            return out
        for v in node.values():
            walk_pptrs(v, out)
    elif isinstance(node, (list, tuple)):
        for v in node:
            walk_pptrs(v, out)
    return out


def target_base_name(base_name, externals, file_id):
    """PPtr.m_FileID → 目标 serialized file 的文件名；0 表示同文件。

    externals 是 `serialized_file.externals`（FileIdentifier 列表，可能有 .path /
    .fileName / .name 三种写法）。解析不出来时返回 None——宁可漏计，也不按
    pathID 猜（跨文件猜会造假引用）。
    """
    if not file_id:
        return base_name
    try:
        ext = externals[file_id - 1]
    except (IndexError, TypeError):
        return None
    for attr in ('path', 'fileName', 'name'):
        value = getattr(ext, attr, None)
        if value:
            return os.path.basename(value)
    return None


def merge_canonical(raw):
    """原始 sprite 名 → 规范名（处理 gacha↔capsuletoy、空格等），并合并计数。"""
    out = {}
    for name, count in (raw or {}).items():
        key = canonical(name)
        out[key] = out.get(key, 0) + count
    return out


def classify(manifest, current, baseline=None, status=None,
             current_assets=None, baseline_assets=None):
    """把一次扫描结果整理成报告用的几组清单。

    manifest        : {canonical: {...}}（uitextures.load_manifest）
    current         : {canonical: 引用次数}
    baseline        : {canonical: 引用次数}，None 表示不做对比
    status          : {canonical: 'shipped'|'pending'|'unchanged'}
    current_assets  : 当前包里仍然存在的 sprite 规范名集合，用于区分"资源还在但没人引用"
                      与"资源已经被删"；None 表示不区分
    baseline_assets : 同上，基线版本

    「资源还在、引用归零」正是最常见的弃用形态：图还打在包体里，游戏不再挂它。
    """
    status = status or {}
    result = {
        'referenced': len([k for k, v in current.items() if v > 0]),
        'assets': len(current_assets) if current_assets is not None else 0,
        'targets': len(manifest),
        'targets_referenced': 0,
        'targets_unreferenced': [],
        'lost': [],
        'gained': [],
        'count_changed': [],
    }
    for key in manifest:
        if current.get(key, 0) > 0:
            result['targets_referenced'] += 1
        else:
            result['targets_unreferenced'].append(
                (key, status.get(key, ''), baseline.get(key, 0) if baseline else 0,
                 _asset_state(key, current_assets)))

    if baseline is None:
        return result

    for key in set(current) | set(baseline) | set(manifest):
        old = baseline.get(key, 0)
        new = current.get(key, 0)
        if old > 0 and new == 0:
            result['lost'].append((key, old, status.get(key, ''),
                                   _asset_state(key, current_assets)))
        elif old == 0 and new > 0:
            result['gained'].append((key, new, status.get(key, ''),
                                     _asset_state(key, current_assets)))
        elif old != new:
            result['count_changed'].append((key, old, new))

    result['lost'].sort()
    result['gained'].sort()
    result['count_changed'].sort()
    return result


def _asset_state(key, assets):
    """'present' = 图还在包里；'removed' = 包里已经没有了；'' = 未提供资源清单。"""
    if assets is None:
        return ''
    return 'present' if key in assets else 'removed'


_VERDICT = {
    'removed': '确认弃用（资源已删除）',
    'present': '可疑（资源仍在包里）',
    '': '未知（无资源清单）',
}


def _verdict(asset):
    return _VERDICT.get(asset, _VERDICT[''])


# ------------------------------------------------------------------ 实际扫描

def _scan_bundle(path, game_dir, label, log, verbose=False):
    UnityPy, TypeTreeGenerator = _imports()
    env = UnityPy.load(path)
    objects = list(env.objects)
    if not objects:
        return {}
    version = objects[0].assets_file.unity_version
    gen = TypeTreeGenerator(version)
    gen.load_local_game(game_dir)
    env.typetree_generator = gen

    sprites = {}
    for o in objects:
        if o.type.name != 'Sprite':
            continue
        try:
            name = o.read_typetree().get('m_Name')
        except Exception:
            continue
        if name:
            sprites[(os.path.basename(o.assets_file.name), o.path_id)] = name

    refs = {}
    ok = fail = 0
    for o in objects:
        if o.type.name not in SCAN_TYPES:
            continue
        try:
            tree = o.read_typetree()
            ok += 1
        except Exception:
            fail += 1
            continue
        if not isinstance(tree, dict):
            continue
        base = os.path.basename(o.assets_file.name)
        seen = set()
        for file_id, path_id in walk_pptrs(tree):
            if not path_id:
                continue
            target = target_base_name(base, getattr(o.assets_file, 'externals', None), file_id)
            name = sprites.get((target, path_id)) if target else None
            if not name or name in seen:
                continue
            seen.add(name)
            refs[name] = refs.get(name, 0) + 1
    if verbose:
        log('  %-14s 组件 %d 个（读取失败 %d），命中 %d 次，不同 sprite %d 个（资产 %d 个）'
            % (label, ok, fail, sum(refs.values()), len(refs), len(sprites)))
    return refs, set(sprites.values())


def scan(game_dir=None, bundles=BUNDLES, log=print, verbose=False):
    """扫描整个游戏。

    -> (refs, assets)
       refs   : {sprite 原始名: 引用次数}
       assets : 包里存在的 sprite 原始名集合（用来区分"资源还在"与"资源已删"）
    """
    game_dir = game_dir or resolve_game_dir()
    totals = {}
    assets = set()
    for rel, label in bundles:
        path = os.path.join(game_dir, rel)
        if not os.path.exists(path):
            log('跳过（不存在）：%s' % path)
            continue
        log('扫描 %s …' % label)
        refs, names = _scan_bundle(path, game_dir, label, log, verbose)
        for name, count in refs.items():
            totals[name] = totals.get(name, 0) + count
        assets |= names
    return totals, assets


def _write_tsv(path, rows, header):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write('# ' + '\t'.join(header) + '\n')
        for row in rows:
            f.write('\t'.join(str(x) for x in row) + '\n')


def run(game=None, baseline=None, outdir=None, verbose=False):
    game = resolve_game_dir(game)
    outdir = outdir or os.path.join(BUILD_DIR, 'sprites')
    os.makedirs(outdir, exist_ok=True)

    print('游戏目录：%s' % game)
    current_raw, current_asset_raw = scan(game, verbose=verbose)
    current = merge_canonical(current_raw)
    current_assets = set(canonical(n) for n in current_asset_raw)
    print('当前版本：包里 sprite %d 个，其中被直接引用 %d 个（原始名 %d）'
          % (len(current_assets), len(current), len(current_raw)))

    base = None
    base_assets = None
    if baseline:
        baseline = resolve_game_dir(baseline)
        print('基线目录：%s' % baseline)
        base_raw, base_asset_raw = scan(baseline, verbose=verbose)
        base = merge_canonical(base_raw)
        base_assets = set(canonical(n) for n in base_asset_raw)
        print('基线版本：包里 sprite %d 个，其中被直接引用 %d 个'
              % (len(base_assets), len(base)))

    manifest = load_manifest()
    status = load_status()
    report = classify(manifest, current, base, status, current_assets, base_assets)

    rows = []
    for key in sorted(set(current) | set(manifest) | current_assets):
        rows.append((key, current.get(key, 0), 'yes' if key in manifest else '',
                     status.get(key, '') if key in manifest else '',
                     'present' if key in current_assets else 'removed'))
    path = os.path.join(outdir, 'sprite_refs.tsv')
    _write_tsv(path, rows, ('canonical', 'refs', 'in_manifest', 'status', 'asset'))

    print()
    print('清单目标 %d 个：有引用 %d，无引用 %d'
          % (report['targets'], report['targets_referenced'], len(report['targets_unreferenced'])))
    print('  （无引用 ≠ 弃用：部分界面图在运行时加载，判定口径见 docs/ui-textures.md §7）')
    if report['targets_unreferenced']:
        sample = report['targets_unreferenced'][:8]
        print('  无引用示例：%s%s' % ('、'.join(s[0] for s in sample),
                                  ' …' if len(report['targets_unreferenced']) > len(sample) else ''))

    if base is not None:
        print()
        print('与基线对比：')
        confirmed = [x for x in report['lost'] if x[3] == 'removed']
        suspect = [x for x in report['lost'] if x[3] == 'present']
        print('  失去引用 %d 条：确认弃用 %d，可疑 %d'
              % (len(report['lost']), len(confirmed), len(suspect)))
        for key, old, st, asset in report['lost']:
            print('    - %-38s 基线引用 %-3d status=%-9s %s'
                  % (key, old, st or '-', _verdict(asset)))
        if report['lost']:
            print('  可疑项：开 Debug/DumpSpriteNames 把对应界面点开一次，'
                  'dump/sprite-names.txt 里没出现即可确认弃用')
        if report['gained']:
            print('  新增引用 %d' % len(report['gained']))
            for key, new, st, asset in report['gained'][:20]:
                print('    + %-38s 引用 %-3d status=%s' % (key, new, st or '-'))
        if report['count_changed']:
            print('  引用次数变化 %d 条（同一张图被更多/更少组件复用，一般无需处理）'
                  % len(report['count_changed']))
            for key, old, new in report['count_changed'][:10]:
                print('    ~ %-38s %d -> %d' % (key, old, new))
        if report['lost']:
            lost_path = os.path.join(outdir, 'sprite_refs_lost.tsv')
            _write_tsv(lost_path,
                       [(k, o, s, a, _verdict(a)) for k, o, s, a in report['lost']],
                       ('sprite', 'refs_baseline', 'status', 'asset', 'verdict'))
            print('  清单 -> %s' % lost_path)

    print()
    print('明细 -> %s' % path)
    return 0
