#!/usr/bin/env python3
"""发行包组装（本地与 CI 共用）。

  python build/package.py --write-build-info      # 构建后写入 dist/build-info.json
  python build/package.py --version 2.0.0         # 组装 crc3d3-zh-2.0.0.zip
  python build/package.py --verify-source         # 校验 dist 的 DLL 是否与 src 一致
  python build/package.py --dry-run               # 只打印将要打包的文件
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
DIST = os.path.join(ROOT, 'dist')
PLUGIN_REL = os.path.join('BepInEx', 'plugins', 'Crc3d3ChineseFont')
TRANS_REL = os.path.join('translations', 'zh-CN')
PLUGIN_INFO = os.path.join(ROOT, 'src', 'Plugin', 'PluginInfo.cs')
TEXTURES_ZIP = os.path.join(ROOT, 'textures', 'ui-textures-zh.zip')


def read_version():
    src = open(PLUGIN_INFO, encoding='utf-8').read()
    m = re.search(r'Version\s*=\s*"([^"]+)"', src)
    if not m:
        raise SystemExit('读不到 PluginInfo.Version')
    return m.group(1)


def source_hash():
    files = []
    src_root = os.path.join(ROOT, 'src')
    for dirpath, dirnames, filenames in os.walk(src_root):
        dirnames[:] = [d for d in dirnames if d not in ('bin', 'obj')]
        for fn in filenames:
            if fn.endswith(('.cs', '.csproj', '.config')):
                full = os.path.join(dirpath, fn)
                files.append((os.path.relpath(full, ROOT).replace('\\', '/'), full))

    h = hashlib.sha256()
    for rel, full in sorted(files):
        h.update(rel.encode('utf-8'))
        h.update(b'\0')
        with open(full, 'rb') as f:
            h.update(f.read())
        h.update(b'\0')
    return h.hexdigest()


def write_build_info():
    info = {
        'version': read_version(),
        'sourceSha256': source_hash(),
    }
    path = os.path.join(DIST, PLUGIN_REL, 'build-info.json')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(info, f, ensure_ascii=False, indent=2)
        f.write('\n')
    print('build-info ->', path)
    print('  version    ', info['version'])
    print('  sourceSha256', info['sourceSha256'])
    return info


def verify_source():
    path = os.path.join(DIST, PLUGIN_REL, 'build-info.json')
    if not os.path.exists(path):
        print('缺少 dist/build-info.json；先跑 build/build.ps1', file=sys.stderr)
        return 1
    info = json.load(open(path, encoding='utf-8'))
    actual = source_hash()
    if info.get('sourceSha256') != actual:
        print('dist 里的 DLL 与当前 src 不一致：', file=sys.stderr)
        print('  build-info:', info.get('sourceSha256'), file=sys.stderr)
        print('  当前 src  :', actual, file=sys.stderr)
        print('请重新运行 build/build.ps1 并提交 dist。', file=sys.stderr)
        return 1
    print('source hash OK:', actual)
    return 0


def stage_textures(plugin_dir):
    """把界面贴图发货包解进发行包；没有发货包时只发文本/字体补丁。"""
    if not os.path.exists(TEXTURES_ZIP):
        print('warn: 没有 textures/ui-textures-zh.zip，发行包不含界面贴图')
        return 0
    dst = os.path.join(plugin_dir, 'textures')
    os.makedirs(dst, exist_ok=True)
    n = 0
    with zipfile.ZipFile(TEXTURES_ZIP) as z:
        for info in z.infolist():
            if info.filename.startswith('textures/') and info.filename.endswith('.png'):
                with open(os.path.join(dst, os.path.basename(info.filename)), 'wb') as f:
                    f.write(z.read(info))
                n += 1
    print(f'staged {n} texture file(s) -> {dst}')
    return n


def stage_files(version, stage):
    if os.path.exists(stage):
        shutil.rmtree(stage)
    plugin_dir = os.path.join(stage, PLUGIN_REL)
    os.makedirs(os.path.join(plugin_dir, TRANS_REL), exist_ok=True)

    for name in ('Crc3d3ChineseFont.dll', 'crc3d3.charset.txt', 'build-info.json'):
        src = os.path.join(DIST, PLUGIN_REL, name)
        if not os.path.exists(src):
            raise SystemExit('发行包缺少文件：' + src)
        shutil.copy2(src, os.path.join(plugin_dir, name))

    trans_src = os.path.join(ROOT, 'translations', 'zh-CN')
    files = sorted(f for f in os.listdir(trans_src) if f.endswith('.jsonl'))
    if not files:
        raise SystemExit('没有译文可打包：' + trans_src)
    for f in files:
        shutil.copy2(os.path.join(trans_src, f), os.path.join(plugin_dir, TRANS_REL, f))

    stage_textures(plugin_dir)

    for name in ('install.ps1', 'uninstall.ps1'):
        shutil.copy2(os.path.join(DIST, name), os.path.join(stage, name))
    for name in ('README.md', 'LICENSE', 'THIRD-PARTY-NOTICES.md'):
        shutil.copy2(os.path.join(ROOT, name), os.path.join(stage, name))

    print(f'staged {len(files)} translation file(s) -> {stage}')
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
    print('zip ->', out_zip, os.path.getsize(out_zip), 'bytes')


def main():
    parser = argparse.ArgumentParser(description='CRC3D3 汉化发行包')
    parser.add_argument('--version', default=None)
    parser.add_argument('--out', default=ROOT, help='zip 输出目录')
    parser.add_argument('--stage', default=os.path.join(ROOT, 'build', 'gen', 'package'))
    parser.add_argument('--write-build-info', action='store_true')
    parser.add_argument('--verify-source', action='store_true')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()

    if args.write_build_info:
        write_build_info()
        return 0
    if args.verify_source:
        return verify_source()

    version = args.version or read_version()
    name = f'crc3d3-zh-{version}'
    stage = os.path.join(args.stage, name)

    if os.path.exists(stage):
        shutil.rmtree(stage)
    stage_files(version, stage)
    out_zip = os.path.join(args.out, name + '.zip')

    if args.dry_run:
        for dirpath, _dirnames, filenames in os.walk(stage):
            for fn in sorted(filenames):
                full = os.path.join(dirpath, fn)
                print(os.path.relpath(full, os.path.dirname(stage)))
        print('(dry-run) 未生成 zip')
        return 0

    make_zip(stage, out_zip)
    return 0


if __name__ == '__main__':
    sys.exit(main())
