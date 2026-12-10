"""从游戏托管程序集的 #US（用户字符串）堆里提取日文文本。

作用：很多菜单/确认框文案是硬编码在代码里的 ldstr，只有点开菜单才会出现在 dump 里。
这里离线把所有日文字面量抽出来，先翻译，不必逐个菜单手动打开。

只依赖标准库，不加载程序集。
"""
import glob
import io
import os
import re
import struct

from .catalog import load_table
from .paths import BUILD_DIR, resolve_game_dir

JP = re.compile(r'[\u3040-\u30ff\u4e00-\u9fff]')
SKIP_PREFIX = ('Assets/', 'Packages/', 'http://', 'https://', '{', '[')

DEFAULT_ASSEMBLIES = ('Assembly-CSharp.dll', 'Assembly-CSharp-firstpass.dll', 'Com3d2Native.dll')


def _parse_pe_streams(path):
    data = open(path, 'rb').read()
    if data[:2] != b'MZ':
        raise ValueError('not PE')
    pe_off = struct.unpack_from('<I', data, 0x3C)[0]
    if data[pe_off:pe_off + 4] != b'PE\0\0':
        raise ValueError('not PE')
    coff = pe_off + 4
    num_sections = struct.unpack_from('<H', data, coff + 2)[0]
    opt_size = struct.unpack_from('<H', data, coff + 16)[0]
    opt = coff + 20
    magic = struct.unpack_from('<H', data, opt)[0]
    pe64 = magic == 0x20B
    dd_off = opt + (0x70 if pe64 else 0x60)
    cli_rva = struct.unpack_from('<I', data, dd_off + 14 * 8)[0]
    sec_off = opt + opt_size
    sections = []
    for i in range(num_sections):
        base = sec_off + i * 40
        vsize, vaddr, rsize, raddr = struct.unpack_from('<IIII', data, base + 8)
        sections.append((vaddr, max(vsize, rsize), raddr))

    def rva2off(rva):
        for vaddr, size, raddr in sections:
            if vaddr <= rva < vaddr + size:
                return raddr + (rva - vaddr)
        return None

    cli_off = rva2off(cli_rva)
    if cli_off is None:
        raise ValueError('no CLI header')
    meta_rva = struct.unpack_from('<I', data, cli_off + 8)[0]
    meta_off = rva2off(meta_rva)
    if meta_off is None or data[meta_off:meta_off + 4] != b'BSJB':
        raise ValueError('no metadata')
    ver_len = struct.unpack_from('<I', data, meta_off + 12)[0]
    p = meta_off + 16 + ver_len
    _flags, nstreams = struct.unpack_from('<HH', data, p)
    p += 4
    streams = {}
    for _ in range(nstreams):
        s_off, s_size = struct.unpack_from('<II', data, p)
        p += 8
        end = data.index(b'\0', p)
        name = data[p:end].decode('ascii', 'replace')
        p = (end + 1 + 3) & ~3
        streams[name] = (meta_off + s_off, s_size)
    return data, streams


def _read_us(data, off, size):
    p = off
    end = off + size
    out = []
    while p < end:
        b0 = data[p]
        if b0 == 0:
            p += 1
            continue
        if b0 & 0x80 == 0:
            ln = b0
            p += 1
        elif b0 & 0xC0 == 0x80:
            ln = ((b0 & 0x3F) << 8) | data[p + 1]
            p += 2
        else:
            ln = ((b0 & 0x1F) << 24) | (data[p + 1] << 16) | (data[p + 2] << 8) | data[p + 3]
            p += 4
        raw = data[p:p + ln]
        p += ln
        if raw and raw[-1] in (0, 1) and len(raw) % 2 == 1:
            raw = raw[:-1]
        try:
            out.append(raw.decode('utf-16-le'))
        except UnicodeDecodeError:
            pass
    return out


def _plausible(s):
    if not (2 <= len(s) <= 300):
        return False
    if not JP.search(s):
        return False
    if any(ord(c) < 0x20 and c not in '\n\r\t' for c in s):
        return False
    if s.startswith(SKIP_PREFIX):
        return False
    if '\\u' in s or '%s' in s or '%d' in s:
        return False
    return True


def extract_assemblies(game_dir=None, assemblies=None):
    game_dir = game_dir or resolve_game_dir()
    managed = os.path.join(game_dir, 'CRC 3D 3_Data', 'Managed')
    if not os.path.isdir(managed):
        raise SystemExit(
            '找不到游戏程序集目录：%s\n'
            '  用 --game 指定游戏根目录（应包含 "CRC 3D 3.exe" 与 "CRC 3D 3_Data\\Managed"），'
            '或运行 python tools\\l10n.py doctor 自检。' % managed)
    if assemblies:
        paths = [os.path.join(managed, a) for a in assemblies]
    else:
        paths = [os.path.join(managed, a) for a in DEFAULT_ASSEMBLIES]
    strings = set()
    for path in paths:
        if not os.path.exists(path):
            print('  skip missing:', path)
            continue
        try:
            data, streams = _parse_pe_streams(path)
            us_off, us_size = streams.get('#US', (0, 0))
            got = 0
            for s in _read_us(data, us_off, us_size):
                if _plausible(s):
                    strings.add(s)
                    got += 1
            print(f'  {os.path.basename(path)}: {got} JP literal(s)')
        except Exception as e:
            print(f'  {os.path.basename(path)}: failed: {e}')
    return strings


def strings(game_dir=None, missing_only=False, out=None, assemblies=None):
    print('扫描程序集 #US 日文字面量…')
    found = extract_assemblies(game_dir, assemblies)
    missing = sorted(found)
    if missing_only:
        table = load_table()
        missing = [s for s in missing if s not in table]
    missing.sort(key=len)

    out = out or os.path.join(BUILD_DIR, 'code_strings.tsv')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with io.open(out, 'w', encoding='utf-8', newline='\n') as f:
        f.write('# 原文\t译文\n')
        for s in missing:
            f.write(s.replace('\t', '\\t').replace('\r', '\\r').replace('\n', '\\n') + '\t\n')

    print(f'日文字面量 {len(found)} 条，输出 {len(missing)} 条 -> {out}')
    for s in missing[:15]:
        print('  ', repr(s[:110]))
    return missing
