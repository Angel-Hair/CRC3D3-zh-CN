#!/usr/bin/env python3
"""发行包组装（本地与 CI 共用）。

产物有两个，互不依赖，各发一个 zip：

  crc   主游戏        crc3d3-zh-<ver>.zip
  kces  角色编辑器    crc3d3-kces-zh-<ver>.zip

  python build/package.py --write-build-info            # 构建后写两份 build-info.json
  python build/package.py --verify-source               # 校验 dist 与 src 是否一致
  python build/package.py --product kces                # 只打编辑器包
  python build/package.py --dry-run                     # 只打印将要打包的文件

两个产物共用 src/Shared/，所以改共享代码会让两份源码哈希同时变——这是有意的，
CI 靠它抓"改了源码忘了提交 dist"。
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
        'scripts_from': 'dist',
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
        'scripts_from': os.path.join('dist', 'kces'),
    },
}

TEXTURES_ZIP = os.path.join(ROOT, 'textures', 'ui-textures-zh.zip')
TRANS_SRC = os.path.join(ROOT, 'translations', 'zh-CN')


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


def write_build_info(products):
    for product in products:
        info = {'product': product, 'version': read_version(product), 'sourceSha256': source_hash(product)}
        path = os.path.join(ROOT, PRODUCTS[product]['dist_rel'], 'build-info.json')
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            json.dump(info, f, ensure_ascii=False, indent=2)
            f.write('\n')
        print('build-info ->', os.path.relpath(path, ROOT))
        print('  version     ', info['version'])
        print('  sourceSha256', info['sourceSha256'])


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

    scripts = os.path.join(ROOT, cfg['scripts_from'])
    for name in ('install.ps1', 'uninstall.ps1'):
        path = os.path.join(scripts, name)
        if not os.path.exists(path):
            raise SystemExit('发行包缺少安装脚本：' + path)
        shutil.copy2(path, os.path.join(stage, name))

    shutil.copy2(os.path.join(ROOT, cfg['readme']), os.path.join(stage, 'README.md'))
    for name in ('LICENSE', 'THIRD-PARTY-NOTICES.md'):
        shutil.copy2(os.path.join(ROOT, name), os.path.join(stage, name))

    print('%s: staged %d translation file(s) -> %s' % (product, len(trans), os.path.relpath(stage, ROOT)))
    return stage


def make_zip(stage, out_zip):
    os.makedirs(os.path.dirname(out_zip) or '.', exist_ok=True)
    if os.path.exists(out_zip):
        os.remove(out_zip)
    with zipfile.ZipFile(out_zip, 'w', zipfile.ZIP_DEFLATED) as z:
        for dirpath, _dirnames, filenames in os.walk(stage):
            for fn in sorted(filenames):
                full = os.path.join(dirpath, fn)
                rel = os.path.relpath(full, os.path.dirname(stage))
                z.write(full, rel)
    print('zip ->', os.path.relpath(out_zip, ROOT), os.path.getsize(out_zip), 'bytes')


def main():
    parser = argparse.ArgumentParser(description='CRC3D3 汉化发行包')
    parser.add_argument('--product', default='all', choices=['all', 'crc', 'kces'])
    parser.add_argument('--version', default=None)
    parser.add_argument('--out', default=ROOT, help='zip 输出目录')
    parser.add_argument('--stage', default=os.path.join(ROOT, 'build', 'gen', 'package'))
    parser.add_argument('--write-build-info', action='store_true')
    parser.add_argument('--verify-source', action='store_true')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()

    products = list(PRODUCTS) if args.product == 'all' else [args.product]

    if args.write_build_info:
        write_build_info(products)
        return 0
    if args.verify_source:
        return verify_source(products)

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
                    print(' ', os.path.relpath(full, os.path.dirname(stage)))
            print('(dry-run) 未生成 zip')
            continue
        make_zip(stage, out_zip)
    return 0


if __name__ == '__main__':
    sys.exit(main())
