#!/usr/bin/env python3
"""发行包组装（本地与 CI 共用）。

产物有两个，互不依赖，各发一个 zip；每个包都内置同一份 BepInEx 5.4.23.6 运行时：

  crc   主游戏        crc3d3-zh-<ver>.zip
  kces  角色编辑器    crc3d3-kces-zh-<ver>.zip

  python build/package.py --write-build-info            # 构建后写两份 build-info.json
  python build/package.py --verify-source               # 校验 dist 与 src 是否一致
  python build/package.py --verify-bepinex              # 校验 vendor BepInEx 原件/配置
  python build/package.py --product kces                # 只打编辑器包
  python build/package.py --dry-run                     # 只打印将要打包的文件

两个产物共用 src/Shared/，所以改共享代码会让两份源码哈希同时变——这是有意的，
CI 靠它抓"改了源码忘了提交 dist"。

BepInEx 版本、来源和 SHA256 固定在下方 BEPINEX；升级时替换 vendor/bepinex/<版本>/
下的官方原件与预置 cfg，并同步更新这里的版本、哈希和文件清单。
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def rel_display(path):
    """打印用相对路径；跨盘符（--stage/--out 指定到别的盘）时退回绝对路径。"""
    try:
        return os.path.relpath(path, ROOT)
    except ValueError:
        return path


PRODUCTS = {
    'crc': {
        'zip_prefix': 'crc3d3-zh',
        'assembly': 'Crc3d3ChineseFont.dll',
        'info': os.path.join('src', 'Crc', 'Plugin', 'PluginInfo.cs'),
        'src_dirs': ('Shared', 'Crc'),
        'dist_rel': os.path.join('dist', 'BepInEx', 'plugins', 'Crc3d3ChineseFont'),
        'plugin_rel': os.path.join('BepInEx', 'plugins', 'Crc3d3ChineseFont'),
        'charset': 'crc3d3.charset.txt',
        'translation_prefix': None,      # 全部译文
        'translation_exclude': 'kces_',  # 角色编辑器那批只发给编辑器
        'textures': True,
        'readme': 'README.md',
        'doorstop_ignore_disable': False,
    },
    'kces': {
        'zip_prefix': 'crc3d3-kces-zh',
        'assembly': 'Crc3d3KcesZh.dll',
        'info': os.path.join('src', 'Kces', 'Plugin', 'KcesInfo.cs'),
        'src_dirs': ('Shared', 'Kces'),
        'dist_rel': os.path.join('dist', 'kces', 'BepInEx', 'plugins', 'Crc3d3KcesZh'),
        'plugin_rel': os.path.join('BepInEx', 'plugins', 'Crc3d3KcesZh'),
        'charset': None,
        'translation_prefix': 'kces_',   # 只要编辑器那批
        'translation_exclude': None,
        'textures': False,
        'readme': os.path.join('docs', 'kces-readme.md'),
        'doorstop_ignore_disable': True,
    },
}

TEXTURES_ZIP = os.path.join(ROOT, 'textures', 'ui-textures-zh.zip')
TRANS_SRC = os.path.join(ROOT, 'translations', 'zh-CN')

# 内置 BepInEx 运行时。只带运行必需的 15 个文件（官方 win_x64 zip 里的 XML 文档与
# changelog 不发）；BepInEx 5.4.23.6 本体为 MIT，附带的 Doorstop（winhttp.dll）为
# LGPL-2.1，相关声明与许可全文见根目录 THIRD-PARTY-NOTICES.md。
BEPINEX = {
    'version': '5.4.23.6',
    'archive': os.path.join(ROOT, 'vendor', 'bepinex', '5.4.23.6',
                            'BepInEx_win_x64_5.4.23.6.zip'),
    'sha256': '6c57a714a892efb4e9e1fef63d608a3391f30ec984031c465404e4ee381a0755',
    'config': os.path.join(ROOT, 'vendor', 'bepinex', '5.4.23.6', 'BepInEx.cfg'),
    'files': (
        '.doorstop_version',
        'doorstop_config.ini',
        'winhttp.dll',
        'BepInEx/core/0Harmony.dll',
        'BepInEx/core/0Harmony20.dll',
        'BepInEx/core/BepInEx.dll',
        'BepInEx/core/BepInEx.Harmony.dll',
        'BepInEx/core/BepInEx.Preloader.dll',
        'BepInEx/core/HarmonyXInterop.dll',
        'BepInEx/core/Mono.Cecil.dll',
        'BepInEx/core/Mono.Cecil.Mdb.dll',
        'BepInEx/core/Mono.Cecil.Pdb.dll',
        'BepInEx/core/Mono.Cecil.Rocks.dll',
        'BepInEx/core/MonoMod.RuntimeDetour.dll',
        'BepInEx/core/MonoMod.Utils.dll',
    ),
}


def read_version(product):
    src = open(os.path.join(ROOT, PRODUCTS[product]['info']), encoding='utf-8').read()
    m = re.search(r'Version\s*=\s*"([^"]+)"', src)
    if not m:
        raise SystemExit('读不到版本号：' + PRODUCTS[product]['info'])
    return m.group(1)


def source_hash(product):
    """共享目录 + 本产物目录 + 两个 csproj 一起算，任一变动都会反映出来。"""
    files = []
    for sub in PRODUCTS[product]['src_dirs']:
        for dirpath, dirnames, filenames in os.walk(os.path.join(ROOT, 'src', sub)):
            dirnames[:] = [d for d in dirnames if d not in ('bin', 'obj')]
            for fn in filenames:
                if fn.endswith(('.cs', '.csproj', '.config')):
                    full = os.path.join(dirpath, fn)
                    files.append((os.path.relpath(full, ROOT).replace('\\', '/'), full))
    for fn in os.listdir(os.path.join(ROOT, 'src')):
        if fn.endswith('.csproj'):
            full = os.path.join(ROOT, 'src', fn)
            files.append((os.path.relpath(full, ROOT).replace('\\', '/'), full))

    h = hashlib.sha256()
    for rel, full in sorted(files):
        h.update(rel.encode('utf-8'))
        h.update(b'\0')
        with open(full, 'rb') as f:
            h.update(f.read())
        h.update(b'\0')
    return h.hexdigest()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def ini_values(text, section_name, key_name):
    """返回指定节、指定键的所有取值（跳过注释）。"""
    values = []
    section = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith('#'):
            continue
        if line.startswith('[') and line.endswith(']'):
            section = line[1:-1].strip()
            continue
        if section != section_name or '=' not in line:
            continue
        key, value = line.split('=', 1)
        if key.strip() == key_name:
            values.append(value.strip())
    return values


def config_hide_manager_values(text):
    """返回 [Chainloader] HideManagerGameObject 的所有取值，用于校验预置 cfg。"""
    return ini_values(text, 'Chainloader', 'HideManagerGameObject')


def set_ini_value(text, section_name, key_name, new_value):
    """只改指定节里的指定键，保留注释、空行与行尾格式。"""
    lines = text.splitlines(True)
    section = None
    changed = False
    for i, raw in enumerate(lines):
        body = raw.rstrip('\r\n')
        line = body.strip()
        if not line or line.startswith('#'):
            continue
        if line.startswith('[') and line.endswith(']'):
            section = line[1:-1].strip()
            continue
        if section != section_name or '=' not in line:
            continue
        key, _value = body.split('=', 1)
        if key.strip() != key_name:
            continue
        lines[i] = key.strip() + ' = ' + new_value + raw[len(body):]
        changed = True
    if not changed:
        raise SystemExit('doorstop_config.ini 缺少 [%s] %s' % (section_name, key_name))
    return ''.join(lines)


def configure_doorstop_ignore_disable(stage):
    """编辑器从游戏内启动时会继承 DOORSTOP_DISABLE，需让它的 Doorstop 忽略该开关。"""
    path = os.path.join(stage, 'doorstop_config.ini')
    with open(path, encoding='utf-8-sig', newline='') as f:
        text = f.read()
    if ini_values(text, 'General', 'ignore_disable_switch') == ['true']:
        return
    text = set_ini_value(text, 'General', 'ignore_disable_switch', 'true')
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(text)


def verify_bepinex(verbose=True):
    """校验随仓库固定的官方 BepInEx 原件与预置配置。返回进程退出码。"""
    errors = []
    archive = BEPINEX['archive']
    config = BEPINEX['config']
    if not os.path.isfile(archive):
        errors.append('缺少 BepInEx 原件：%s' % os.path.relpath(archive, ROOT))
    if not os.path.isfile(config):
        errors.append('缺少预置配置：%s' % os.path.relpath(config, ROOT))
    if not errors:
        actual = sha256_file(archive)
        if actual != BEPINEX['sha256']:
            errors.append('BepInEx 原件 SHA256 不符：%s（期望 %s）'
                          % (actual, BEPINEX['sha256']))
        try:
            with zipfile.ZipFile(archive) as z:
                names = set(z.namelist())
                missing = [name for name in BEPINEX['files'] if name not in names]
                if missing:
                    errors.append('BepInEx 原件缺少运行时文件：%s' % ', '.join(missing))
        except zipfile.BadZipFile:
            errors.append('BepInEx 原件不是有效 zip：%s' % os.path.relpath(archive, ROOT))

        values = config_hide_manager_values(
            open(config, encoding='utf-8-sig').read())
        if values != ['true']:
            errors.append('预置 BepInEx.cfg 必须且只能包含 '
                          '[Chainloader] HideManagerGameObject = true，实际：%r' % (values,))

    if errors:
        for err in errors:
            print(err, file=sys.stderr)
        return 1
    if verbose:
        print('BepInEx %s OK: %s' % (BEPINEX['version'], os.path.relpath(archive, ROOT)))
        print('  sha256 %s' % BEPINEX['sha256'])
        print('  preset cfg: HideManagerGameObject = true')
    return 0


def stage_bepinex(stage):
    """把官方运行时白名单文件与预置 cfg 放进发行包暂存目录。"""
    if verify_bepinex(verbose=False):
        raise SystemExit('BepInEx 原件校验失败，拒绝打包')
    with zipfile.ZipFile(BEPINEX['archive']) as z:
        for rel in BEPINEX['files']:
            dst = os.path.join(stage, *rel.split('/'))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, 'wb') as f:
                f.write(z.read(rel))
    cfg_dst = os.path.join(stage, 'BepInEx', 'config', 'BepInEx.cfg')
    os.makedirs(os.path.dirname(cfg_dst), exist_ok=True)
    shutil.copyfile(BEPINEX['config'], cfg_dst)


def verify_package(stage, product):
    """打包暂存目录自检：必需文件齐全，无非运行时文件，预置 cfg 与许可声明有效。"""
    cfg = PRODUCTS[product]
    plugin_dir = os.path.join(stage, cfg['plugin_rel'])
    required = list(BEPINEX['files']) + [
        'BepInEx/config/BepInEx.cfg',
        os.path.join(cfg['plugin_rel'], cfg['assembly']).replace(os.sep, '/'),
        os.path.join(cfg['plugin_rel'], 'build-info.json').replace(os.sep, '/'),
        'README.md',
        'LICENSE',
        'THIRD-PARTY-NOTICES.md',
    ]
    if cfg['charset']:
        required.append(os.path.join(cfg['plugin_rel'], cfg['charset']).replace(os.sep, '/'))
    missing = [rel for rel in required
               if not os.path.isfile(os.path.join(stage, *rel.split('/')))]
    if missing:
        raise SystemExit('%s 发行包自检失败，缺少：%s' % (product, ', '.join(missing)))

    values = config_hide_manager_values(
        open(os.path.join(stage, 'BepInEx', 'config', 'BepInEx.cfg'),
             encoding='utf-8-sig').read())
    if values != ['true']:
        raise SystemExit('%s 发行包的 BepInEx.cfg 未预设 HideManagerGameObject=true：%r'
                         % (product, values))

    wanted_doorstop = 'true' if cfg['doorstop_ignore_disable'] else 'false'
    doorstop_values = ini_values(
        open(os.path.join(stage, 'doorstop_config.ini'), encoding='utf-8-sig').read(),
        'General', 'ignore_disable_switch')
    if doorstop_values != [wanted_doorstop]:
        raise SystemExit('%s 发行包的 doorstop_config.ini ignore_disable_switch 应为 %s：%r'
                         % (product, wanted_doorstop, doorstop_values))

    forbidden = []
    for dirpath, _dirnames, filenames in os.walk(stage):
        for fn in filenames:
            rel = os.path.relpath(os.path.join(dirpath, fn), stage).replace(os.sep, '/')
            low = rel.lower()
            if fn.lower() in ('install.ps1', 'uninstall.ps1'):
                forbidden.append(rel)
            if low.startswith('bepinex/') and fn.lower().endswith('.xml'):
                forbidden.append(rel)
            if low in ('bepinex/changelog.txt', 'changelog.txt'):
                forbidden.append(rel)
    if forbidden:
        raise SystemExit('%s 发行包混入了非运行时文件：%s' % (product, ', '.join(forbidden)))

    notice = open(os.path.join(stage, 'THIRD-PARTY-NOTICES.md'), encoding='utf-8').read()
    for marker in ('BepInEx', 'MIT License', 'UnityDoorstop', 'LGPL-2.1',
                   'HarmonyX', 'MonoMod', 'Mono.Cecil', '1c3ece1'):
        if marker not in notice:
            raise SystemExit('%s 发行包的 THIRD-PARTY-NOTICES.md 缺少声明：%s'
                             % (product, marker))
    trans_dir = os.path.join(plugin_dir, 'translations', 'zh-CN')
    if not any(name.endswith('.jsonl') for name in os.listdir(trans_dir)):
        raise SystemExit('%s 发行包缺少译文：%s' % (product, trans_dir))


def write_build_info(products):
    for product in products:
        info = {
            'product': product,
            'version': read_version(product),
            'sourceSha256': source_hash(product),
            'bepinex': {'version': BEPINEX['version'], 'sha256': BEPINEX['sha256']},
        }
        path = os.path.join(ROOT, PRODUCTS[product]['dist_rel'], 'build-info.json')
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            json.dump(info, f, ensure_ascii=False, indent=2)
            f.write('\n')
        print('build-info ->', os.path.relpath(path, ROOT))
        print('  version     ', info['version'])
        print('  sourceSha256', info['sourceSha256'])
        print('  bepinex     ', '%s (%s)' % (BEPINEX['version'], BEPINEX['sha256']))


def verify_source(products):
    failed = 0
    for product in products:
        path = os.path.join(ROOT, PRODUCTS[product]['dist_rel'], 'build-info.json')
        if not os.path.exists(path):
            print('缺少 %s；先跑 build/build.ps1' % os.path.relpath(path, ROOT), file=sys.stderr)
            failed += 1
            continue
        info = json.load(open(path, encoding='utf-8'))
        actual = source_hash(product)
        if info.get('sourceSha256') != actual:
            print('%s：dist 里的 DLL 与当前 src 不一致' % product, file=sys.stderr)
            print('  build-info:', info.get('sourceSha256'), file=sys.stderr)
            print('  当前 src  :', actual, file=sys.stderr)
            print('请重新运行 build/build.ps1 并提交 dist。', file=sys.stderr)
            failed += 1
        else:
            print('%s source hash OK: %s' % (product, actual))
    return 1 if failed else 0


def pick_translations(product):
    cfg = PRODUCTS[product]
    names = sorted(f for f in os.listdir(TRANS_SRC) if f.endswith('.jsonl'))
    if cfg['translation_prefix']:
        names = [f for f in names if f.startswith(cfg['translation_prefix'])]
    if cfg['translation_exclude']:
        names = [f for f in names if not f.startswith(cfg['translation_exclude'])]
    if not names:
        raise SystemExit('%s 没有可打包的译文：%s' % (product, TRANS_SRC))
    return names


def stage_textures(plugin_dir):
    if not os.path.exists(TEXTURES_ZIP):
        print('warn: 没有 textures/ui-textures-zh.zip，发行包不含界面贴图')
        return
    dst = os.path.join(plugin_dir, 'textures')
    os.makedirs(dst, exist_ok=True)
    n = 0
    with zipfile.ZipFile(TEXTURES_ZIP) as z:
        for info in z.infolist():
            if info.filename.startswith('textures/') and info.filename.endswith('.png'):
                with open(os.path.join(dst, os.path.basename(info.filename)), 'wb') as f:
                    f.write(z.read(info))
                n += 1
    print('staged %d texture file(s)' % n)


def stage_files(product, version, stage):
    cfg = PRODUCTS[product]
    if os.path.exists(stage):
        shutil.rmtree(stage)
    plugin_dir = os.path.join(stage, cfg['plugin_rel'])
    os.makedirs(os.path.join(plugin_dir, 'translations', 'zh-CN'), exist_ok=True)

    stage_bepinex(stage)
    if cfg['doorstop_ignore_disable']:
        configure_doorstop_ignore_disable(stage)

    names = [cfg['assembly'], 'build-info.json']
    if cfg['charset']:
        names.append(cfg['charset'])
    for name in names:
        src = os.path.join(ROOT, cfg['dist_rel'], name)
        if not os.path.exists(src):
            raise SystemExit('发行包缺少文件：' + src)
        shutil.copy2(src, os.path.join(plugin_dir, name))

    trans = pick_translations(product)
    for name in trans:
        shutil.copy2(os.path.join(TRANS_SRC, name), os.path.join(plugin_dir, 'translations', 'zh-CN', name))

    if cfg['textures']:
        stage_textures(plugin_dir)

    shutil.copy2(os.path.join(ROOT, cfg['readme']), os.path.join(stage, 'README.md'))
    for name in ('LICENSE', 'THIRD-PARTY-NOTICES.md'):
        shutil.copy2(os.path.join(ROOT, name), os.path.join(stage, name))

    verify_package(stage, product)
    print('%s: staged %d translation file(s) -> %s' % (product, len(trans), rel_display(stage)))
    return stage


def make_zip(stage, out_zip):
    os.makedirs(os.path.dirname(out_zip) or '.', exist_ok=True)
    if os.path.exists(out_zip):
        os.remove(out_zip)
    with zipfile.ZipFile(out_zip, 'w', zipfile.ZIP_DEFLATED) as z:
        for dirpath, _dirnames, filenames in os.walk(stage):
            for fn in sorted(filenames):
                full = os.path.join(dirpath, fn)
                rel = os.path.relpath(full, stage).replace(os.sep, '/')
                z.write(full, rel)
    print('zip ->', rel_display(out_zip), os.path.getsize(out_zip), 'bytes')


def main():
    parser = argparse.ArgumentParser(description='CRC3D3 汉化发行包')
    parser.add_argument('--product', default='all', choices=['all', 'crc', 'kces'])
    parser.add_argument('--version', default=None)
    parser.add_argument('--out', default=ROOT, help='zip 输出目录')
    parser.add_argument('--stage', default=os.path.join(ROOT, 'build', 'gen', 'package'))
    parser.add_argument('--write-build-info', action='store_true')
    parser.add_argument('--verify-source', action='store_true')
    parser.add_argument('--verify-bepinex', action='store_true')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()

    products = list(PRODUCTS) if args.product == 'all' else [args.product]

    if args.write_build_info:
        write_build_info(products)
        return 0
    if args.verify_source:
        return verify_source(products)
    if args.verify_bepinex:
        return verify_bepinex()

    for product in products:
        cfg = PRODUCTS[product]
        version = args.version or read_version(product)
        name = '%s-%s' % (cfg['zip_prefix'], version)
        stage = os.path.join(args.stage, name)
        stage_files(product, version, stage)
        out_zip = os.path.join(args.out, name + '.zip')

        if args.dry_run:
            for dirpath, _dirnames, filenames in os.walk(stage):
                for fn in sorted(filenames):
                    full = os.path.join(dirpath, fn)
                    print(' ', os.path.relpath(full, stage).replace(os.sep, '/'))
            print('(dry-run) 未生成 zip')
            continue
        make_zip(stage, out_zip)
    return 0


if __name__ == '__main__':
    sys.exit(main())
