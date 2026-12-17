"""界面贴图：清单生成、交付校验、发货包与部署。

背景见 docs/ui-textures.md。三类文件：

  textures/ui-textures.zip          1.3.1 导出的 500 张原图（协作母版，已入库）
  textures/ui-textures-manifest.tsv 1.3.7 实际 Sprite 名与尺寸（由 `textures manifest` 生成）
  textures/ui-textures-zh.zip       实际要发的嵌字图（由 `textures build` 生成）

志愿者按 `ui-textures.zip` 里的 list.tsv 命名交图；因为 1.3.1→1.3.7 改过一批
sprite 的尺寸、还有改名（gacha→capsuletoy），所以交付物必须对照 manifest 校验，
不能照着旧 list.tsv 拉伸。

依赖约定：manifest / check / build 需要 Pillow（比较「是否改过」时要逐像素比），
report / deploy 只用标准库，CI 里没有 Pillow 也能跑。
"""
import io
import os
import re
import struct
import zipfile

from .paths import ROOT, resolve_game_dir

TEXTURES_DIR = os.path.join(ROOT, 'textures')
SOURCE_ZIP = os.path.join(TEXTURES_DIR, 'ui-textures.zip')
SHIPPED_ZIP = os.path.join(TEXTURES_DIR, 'ui-textures-zh.zip')
STATUS_TSV = os.path.join(TEXTURES_DIR, 'ui-textures-status.tsv')
MANIFEST = os.path.join(TEXTURES_DIR, 'ui-textures-manifest.tsv')
DIST_TEXTURES = os.path.join(ROOT, 'dist', 'BepInEx', 'plugins', 'Crc3d3ChineseFont', 'textures')

SOURCE_PREFIX = 'crc3d3-zh-ui-textures/'
SOURCE_LIST = SOURCE_PREFIX + 'list.tsv'
SOURCE_TEXTURES = SOURCE_PREFIX + 'textures/'

# 1.3.7 把扭蛋机（gacha）改名为扭蛋玩具（capsuletoy），图像逐像素相同
RENAMES = {
    'gacha_button_back': 'capsuletoy_button_back',
    'gacha_button_cancel': 'capsuletoy_button_cancel',
    'gacha_button_oneroll': 'capsuletoy_button_oneroll',
    'gacha_button_prize': 'capsuletoy_button_prize',
    'gacha_button_tenroll': 'capsuletoy_button_tenroll',
    'gacha_heading_charselect': 'capsuletoy_heading_charselect',
    'gacha_prizelist_heading': 'capsuletoy_prizelist_heading',
    'gacha_prizelist_rarity_copper': 'capsuletoy_prizelist_rarity_copper',
    'gacha_prizelist_rarity_gold': 'capsuletoy_prizelist_rarity_gold',
    'gacha_prizelist_rarity_silver': 'capsuletoy_prizelist_rarity_silver',
}

# 与 src/Crc3d3Zh.csproj 的游戏目录解析保持一致
BUNDLES = (
    (os.path.join('CRC 3D 3_Data', 'data.unity3d'), 'data.unity3d'),
    (os.path.join('GameData', 'assets', 'system.aba'), 'system.aba'),
)


def normalize(name):
    """运行时 sprite 名 → 文件名。本作有 3 个 sprite 名带空格（`sns_button_check 1`）。"""
    return (name or '').strip().replace(' ', '_')


def canonical(name):
    """把清单里的旧名字/交付文件名统一成发货用的规范名。"""
    n = normalize(name)
    return RENAMES.get(n, n)


def _strip_index(name):
    return re.sub(r'_\d+$', '', name)


def png_size(path):
    """只读 PNG 头，返回 (w, h)；不是 PNG 时返回 (0, 0)。"""
    try:
        with io.open(path, 'rb') as f:
            head = f.read(24)
        if len(head) < 24 or head[:8] != b'\x89PNG\r\n\x1a\n':
            return 0, 0
        w, h = struct.unpack('>II', head[16:24])
        return int(w), int(h)
    except OSError:
        return 0, 0


def _png_size_bytes(data):
    if len(data) < 24 or data[:8] != b'\x89PNG\r\n\x1a\n':
        return 0, 0
    w, h = struct.unpack('>II', data[16:24])
    return int(w), int(h)


# ---------------------------------------------------------------- manifest

def load_source_list():
    """ui-textures.zip 的 list.tsv -> [(name, w, h)]。"""
    with zipfile.ZipFile(SOURCE_ZIP) as z:
        lines = z.read(SOURCE_LIST).decode('utf-8-sig').splitlines()
    out = []
    for line in lines:
        if not line.strip() or line.startswith('#'):
            continue
        p = line.split('\t')
        if len(p) >= 3:
            out.append((p[0], int(p[1]), int(p[2])))
    return out


def load_manifest():
    """-> {canonical: {sprite, w, h, bundle, sources}}；文件不存在时返回空。"""
    out = {}
    if not os.path.exists(MANIFEST):
        return out
    with io.open(MANIFEST, encoding='utf-8') as f:
        for line in f:
            line = line.rstrip('\n')
            if not line or line.startswith('#'):
                continue
            p = line.split('\t')
            if len(p) < 5:
                continue
            name, sprite, w, h, bundle = p[0], p[1], p[2], p[3], p[4]
            sources = p[5].split(',') if len(p) > 5 and p[5] else [name]
            out[name] = {'sprite': sprite, 'w': int(w), 'h': int(h),
                         'bundle': bundle, 'sources': sources}
    return out


def write_manifest(rows):
    with io.open(MANIFEST, 'w', encoding='utf-8', newline='\n') as f:
        f.write('# canonical\tsprite\tw\th\tbundle\tsource_names\n')
        for r in rows:
            f.write('%s\t%s\t%d\t%d\t%s\t%s\n' % (
                r['canonical'], r['sprite'], r['w'], r['h'], r['bundle'],
                ','.join(r['sources'])))


def scan_bundles(game_dir=None, bundles=BUNDLES):
    """离线扫描游戏资源里的 Sprite 名与尺寸。返回 [(name, w, h, bundle)]。"""
    game_dir = game_dir or resolve_game_dir()
    try:
        import UnityPy
        from UnityPy.helpers.TypeTreeGenerator import TypeTreeGenerator
    except ImportError:
        raise SystemExit('需要 UnityPy / TypeTreeGeneratorAPI：pip install -r tools/requirements.txt')

    rows = []
    seen = set()
    for rel, label in bundles:
        path = os.path.join(game_dir, rel)
        if not os.path.exists(path):
            print('跳过（不存在）：%s' % path)
            continue
        print('扫描 %s …' % label)
        env = UnityPy.load(path)
        objects = list(env.objects)
        if not objects:
            continue
        version = objects[0].assets_file.unity_version
        gen = TypeTreeGenerator(version)
        gen.load_local_game(game_dir)
        env.typetree_generator = gen
        n = 0
        for o in objects:
            if o.type.name != 'Sprite':
                continue
            try:
                tree = o.read_typetree()
            except Exception:
                continue
            name = tree.get('m_Name') or ''
            rect = tree.get('m_Rect') or {}
            w = int(rect.get('width', 0) or 0)
            h = int(rect.get('height', 0) or 0)
            if not name or w <= 0 or h <= 0:
                continue
            key = normalize(name)
            if key in seen:
                continue
            seen.add(key)
            rows.append((name, w, h, label))
            n += 1
        print('  %s: %d 个 Sprite' % (label, n))
    return rows


def _candidates(name):
    """清单名 -> 可能对应的运行时 sprite 名/规范名，按优先级排列。"""
    n = normalize(name)
    out = [n]
    r = RENAMES.get(n)
    if r:
        out.append(r)
    bare = _strip_index(n)
    if bare != n:
        out.append(bare)
        r = RENAMES.get(bare)
        if r:
            out.append(r)
    return out


def build_manifest(game_dir=None, bundles=BUNDLES):
    """扫描游戏 + 清单，生成 manifest。"""
    sprites = scan_bundles(game_dir, bundles)
    index = {}
    for name, w, h, bundle in sprites:
        index[normalize(name)] = (name, w, h, bundle)

    rows = []
    unresolved = []
    for name, _w, _h in load_source_list():
        hit = None
        for cand in _candidates(name):
            if cand in index:
                hit = index[cand]
                break
        if hit is None:
            unresolved.append(name)
            rows.append({'canonical': canonical(name), 'sprite': name,
                         'w': _w, 'h': _h, 'bundle': 'unresolved', 'sources': [name]})
            continue
        sprite, w, h, bundle = hit
        key = normalize(sprite)
        existing = next((r for r in rows if r['canonical'] == key), None)
        if existing is not None:
            if name not in existing['sources']:
                existing['sources'].append(name)
            continue
        rows.append({'canonical': key, 'sprite': sprite, 'w': w, 'h': h,
                     'bundle': bundle, 'sources': [name]})
    write_manifest(rows)
    print('manifest -> %s' % MANIFEST)
    print('  清单条目 %d，规范目标 %d，未解析 %d' % (
        len(load_source_list()), len(rows), len(unresolved)))
    if unresolved:
        print('  未解析：%s' % unresolved[:10])
    return rows


# ---------------------------------------------------------------- delivery

def _iter_pngs(src):
    if not os.path.isdir(src):
        raise SystemExit('交付目录不存在：%s' % src)
    for name in sorted(os.listdir(src)):
        path = os.path.join(src, name)
        if os.path.isfile(path) and name.lower().endswith('.png'):
            yield name[:-4], path


def _source_bytes(name):
    """从协作母版 zip 取出同一张图；没有则返回 None。"""
    try:
        with zipfile.ZipFile(SOURCE_ZIP) as z:
            return z.read(SOURCE_TEXTURES + name + '.png')
    except KeyError:
        return None


def _identical_to_source(path, name):
    """交付图是否与 1.3.1 原图完全一致（尺寸相同且逐像素相同）。"""
    data = _source_bytes(name)
    if data is None:
        return False
    wh = _png_size_bytes(data)
    if png_size(path) != wh:
        return False
    if open(path, 'rb').read() == data:
        return True
    try:
        from PIL import Image
    except ImportError:
        return False
    try:
        a = Image.open(io.BytesIO(data)).convert('RGBA')
        b = Image.open(path).convert('RGBA')
        if a.size != b.size:
            return False
        return a.tobytes() == b.tobytes()
    except Exception:
        return False


def audit(src, manifest=None):
    """校验交付目录。返回结果字典。"""
    manifest = manifest if manifest is not None else load_manifest()
    if not manifest:
        raise SystemExit('缺少 manifest：%s\n  先运行 python tools/l10n.py textures manifest' % MANIFEST)

    got = {}
    unknown = []
    bad_size = []
    unchanged = []
    for name, path in _iter_pngs(src):
        key = canonical(name)
        if key not in manifest:
            unknown.append(name)
            continue
        w, h = png_size(path)
        e = manifest[key]
        # 未改动判断要对照「清单里登记的原始条目名」
        # 先于尺寸判断：1.3.7 起有 30 个 sprite 只是 m_Rect 加了透明内边距，
        # 如果交付的还是 1.3.1 原图（哈希未变），即使尺寸对不上现行 manifest，
        # 也属于「未改动、不需要发货」，不能报成尺寸不符。
        src_name = None
        for candidate in e['sources']:
            if _source_bytes(candidate) is not None:
                src_name = candidate
                break
        if src_name and _identical_to_source(path, src_name):
            unchanged.append(name)
            continue
        if (w, h) != (e['w'], e['h']):
            bad_size.append((name, (w, h), (e['w'], e['h'])))
            continue
        got[key] = {'path': path, 'w': w, 'h': h}

    pending = sorted(set(manifest) - set(got) - {canonical(n) for n in unchanged})
    return {'manifest': manifest, 'got': got, 'unknown': unknown,
            'bad_size': bad_size, 'unchanged': unchanged, 'pending': pending}


def print_audit(result):
    m = result['manifest']
    got = result['got']
    unchanged = result['unchanged']
    pending = result['pending']
    print('目标 %d 个；本次有效 %d 个（其中未改动 %d 个不发）' % (
        len(m), len(got), len(unchanged)))
    if result['bad_size']:
        print('尺寸不符 %d 个（对照 1.3.7 现行 sprite，不能按旧 list.tsv 拉伸）：' % len(result['bad_size']))
        for name, got_size, exp in result['bad_size'][:20]:
            print('  %-40s %s -> 应为 %s' % (name, got_size, exp))
    if result['unknown']:
        print('清单外文件 %d 个：%s' % (len(result['unknown']), result['unknown'][:10]))
    if pending:
        print('尚未交付 %d 个：%s%s' % (
            len(pending), pending[:8], ' …' if len(pending) > 8 else ''))


def write_status(manifest, shipped, unchanged):
    """记录每个目标的处理结果，供 report / 后续批次核对。"""
    shipped_set = set(shipped)
    unchanged_set = set(unchanged)
    with io.open(STATUS_TSV, 'w', encoding='utf-8', newline='\n') as f:
        f.write('# canonical\tsprite\tw\th\tstatus\n')
        for key in sorted(manifest):
            e = manifest[key]
            if key in shipped_set:
                state = 'shipped'
            elif key in unchanged_set:
                state = 'unchanged'
            else:
                state = 'pending'
            f.write('%s\t%s\t%d\t%d\t%s\n' % (key, e['sprite'], e['w'], e['h'], state))


def load_status():
    out = {}
    if not os.path.exists(STATUS_TSV):
        return out
    with io.open(STATUS_TSV, encoding='utf-8') as f:
        for line in f:
            line = line.rstrip('\n')
            if not line or line.startswith('#'):
                continue
            p = line.split('\t')
            if len(p) >= 5:
                out[p[0]] = p[4]
    return out


def check(src):
    result = audit(src)
    print_audit(result)
    return 1 if result['bad_size'] or result['unknown'] else 0


def build(src, out_zip=SHIPPED_ZIP):
    """把有效交付打包成发货 zip（未改动的、尺寸不符的一律剔除）。"""
    result = audit(src)
    print_audit(result)
    if result['bad_size'] or result['unknown']:
        print('存在尺寸不符/清单外文件，拒绝生成发货包。')
        return 1
    got = result['got']
    tmp = out_zip + '.tmp'
    if os.path.exists(tmp):
        os.remove(tmp)
    with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('textures/list.tsv',
                   '# name\tw\th\n' + ''.join(
                       '%s\t%d\t%d\n' % (k, v['w'], v['h'])
                       for k, v in sorted(got.items())))
        for key, info in sorted(got.items()):
            z.write(info['path'], 'textures/%s.png' % key)
    os.replace(tmp, out_zip)
    write_status(result['manifest'], got, result['unchanged'])
    print('发货包 -> %s（%d 张，%.2f MB）' % (
        out_zip, len(got), os.path.getsize(out_zip) / 1048576.0))
    print('状态表 -> %s' % STATUS_TSV)
    return 0


# ---------------------------------------------------------------- deploy/report

def deploy(out=DIST_TEXTURES):
    """把发货 zip 解到 dist 插件目录（构建/打包用）。"""
    if not os.path.exists(SHIPPED_ZIP):
        print('没有发货包（%s），跳过贴图部署。' % SHIPPED_ZIP)
        return 0
    os.makedirs(out, exist_ok=True)
    for name in os.listdir(out):
        if name.lower().endswith('.png'):
            os.remove(os.path.join(out, name))
    n = 0
    with zipfile.ZipFile(SHIPPED_ZIP) as z:
        for info in z.infolist():
            if not info.filename.startswith('textures/') or not info.filename.endswith('.png'):
                continue
            base = os.path.basename(info.filename)
            with open(os.path.join(out, base), 'wb') as f:
                f.write(z.read(info))
            n += 1
    print('部署贴图 %d 张 -> %s' % (n, out))
    return 0


def report():
    """不依赖游戏/Pillow：校验发货包与 manifest 的一致性，并报告覆盖率（CI 用）。"""
    manifest = load_manifest()
    if not manifest:
        print('缺少 manifest；先运行 textures manifest')
        return 1
    status = load_status()
    shipped = {}
    if os.path.exists(SHIPPED_ZIP):
        with zipfile.ZipFile(SHIPPED_ZIP) as z:
            for info in z.infolist():
                if info.filename.startswith('textures/') and info.filename.endswith('.png'):
                    name = os.path.basename(info.filename)[:-4]
                    w, h = _png_size_bytes(z.read(info))
                    shipped[name] = (w, h)
    bad = []
    for name, (w, h) in shipped.items():
        e = manifest.get(name)
        if e is None:
            bad.append((name, '不在 manifest'))
        elif (w, h) != (e['w'], e['h']):
            bad.append((name, '%dx%d != %dx%d' % (w, h, e['w'], e['h'])))
    if status:
        shipped_n = sum(1 for v in status.values() if v == 'shipped')
        unchanged_n = sum(1 for v in status.values() if v == 'unchanged')
        pending_n = sum(1 for v in status.values() if v == 'pending')
        print('manifest %d：已发 %d，未改动 %d，待交付 %d' % (
            len(manifest), shipped_n, unchanged_n, pending_n))
        missing = [k for k, v in status.items() if v == 'shipped' and k not in shipped]
        if missing:
            bad.append((missing[0], '状态表记为已发但发货包缺失（共 %d 个）' % len(missing)))
    else:
        print('manifest %d，发货包 %d（没有状态表，先跑一次 textures build）' % (
            len(manifest), len(shipped)))
    mem = sum(v[0] * v[1] * 4 for v in shipped.values()) / 1048576.0
    print('显存估算：%.1f MB（RGBA32，全部加载时）' % mem)
    if bad:
        print('不一致 %d 个：%s' % (len(bad), bad[:10]))
        return 1
    print('发货包与 manifest 一致')
    return 0
