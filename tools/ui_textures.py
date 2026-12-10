#!/usr/bin/env python3
"""界面贴图协作工具：校验嵌字图尺寸，并按当前版本的 sprite 名输出补丁用图。

背景：`textures/ui-textures.zip` 是 1.3.1 导出的 500 张待嵌字图，嵌字志愿者按
`list.tsv` 里的名字交图。1.3.7 把 10 张 `gacha_*` 改名为 `capsuletoy_*`（图像未变），
所以收图后要按新名字重新输出，否则插件按名字找不到。

用法：
  python tools/ui_textures.py check   --src "D:\\incoming"
  python tools/ui_textures.py prepare --src "D:\\incoming" --out build/gen/ui_preview/textures
  python tools/ui_textures.py list
"""
import argparse
import io
import os
import sys
import zipfile

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ZIP = os.path.join(ROOT, 'textures', 'ui-textures.zip')
LIST_IN_ZIP = 'crc3d3-zh-ui-textures/list.tsv'

# 1.3.7 把扭蛋机（gacha）改名为扭蛋玩具（capsuletoy），图像逐像素相同。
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


def load_expected():
    with zipfile.ZipFile(ZIP) as z:
        lines = z.read(LIST_IN_ZIP).decode('utf-8-sig').splitlines()
    out = {}
    for line in lines:
        if not line.strip() or line.startswith('#'):
            continue
        name, w, h = line.split('\t')
        out[name] = (int(w), int(h))
    return out


def iter_png(src):
    for name in sorted(os.listdir(src)):
        path = os.path.join(src, name)
        if os.path.isfile(path) and name.lower().endswith('.png'):
            yield name[:-4], path


def check(src):
    exp = load_expected()
    got = {n: Image.open(p).size for n, p in iter_png(src)}
    same, diff, extra = [], [], []
    for name, size in got.items():
        if name not in exp:
            extra.append(name)
        elif size == exp[name]:
            same.append(name)
        else:
            diff.append((name, size, exp[name]))
    missing = [n for n in exp if n not in got]

    print('原图清单 %d 张，收到 %d 张' % (len(exp), len(got)))
    print('  尺寸正确   %d' % len(same))
    print('  尺寸不符   %d' % len(diff))
    for name, got_size, exp_size in diff:
        print('    %-40s %s -> 应为 %s' % (name, got_size, exp_size))
    print('  清单外文件 %d %s' % (len(extra), extra[:10]))
    print('  尚未收到   %d' % len(missing))
    return len(diff), len(extra)


def prepare(src, out, stretch=True):
    exp = load_expected()
    os.makedirs(out, exist_ok=True)
    done = renamed = stretched = skipped = 0
    for name, path in iter_png(src):
        if name not in exp:
            skipped += 1
            continue
        target = RENAMES.get(name, name)
        w, h = exp[name]
        im = Image.open(path)
        im.load()
        if im.size != (w, h):
            if not stretch:
                print('  尺寸不符且未开启拉伸：%s %s' % (name, im.size))
                skipped += 1
                continue
            im = im.resize((w, h), Image.LANCZOS)
            stretched += 1
        if im.mode != 'RGBA':
            im = im.convert('RGBA')
        im.save(os.path.join(out, target + '.png'), 'PNG')
        done += 1
        if target != name:
            renamed += 1
    print('输出 %d 张 -> %s' % (done, out))
    print('  按 1.3.7 改名 %d 张，拉伸 %d 张，跳过 %d 张' % (renamed, stretched, skipped))
    return done


def main(argv=None):
    ap = argparse.ArgumentParser(description='界面贴图尺寸校验与补丁输出')
    sub = ap.add_subparsers(dest='cmd', required=True)

    p = sub.add_parser('list', help='列出清单和 1.3.7 改名对照')
    p = sub.add_parser('check', help='校验嵌字图尺寸')
    p.add_argument('--src', required=True)
    p = sub.add_parser('prepare', help='按清单尺寸/新名字输出补丁用图')
    p.add_argument('--src', required=True)
    p.add_argument('--out', required=True)
    p.add_argument('--no-stretch', action='store_true', help='尺寸不符时跳过而不是拉伸')

    args = ap.parse_args(argv)
    if args.cmd == 'list':
        exp = load_expected()
        print('清单 %d 张，其中 1.3.7 改名 %d 张：' % (len(exp), len(RENAMES)))
        for old, new in sorted(RENAMES.items()):
            print('  %-36s -> %s' % (old, new))
        return 0
    if args.cmd == 'check':
        diff, extra = check(args.src)
        return 0 if diff == 0 and extra == 0 else 1
    prepare(args.src, args.out, stretch=not args.no_stretch)
    return 0


if __name__ == '__main__':
    sys.exit(main())
