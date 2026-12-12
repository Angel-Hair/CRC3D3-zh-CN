"""KCES / KCES2 的 `.menuassets` 解码（纯字节逻辑，不依赖 Unity）。

## 格式

`.menuassets` 是 **MessagePack-CSharp 的 LZ4BlockArray + indexed array**：

```
LZ4BlockArray = fixarray(N+1)
                  [0] ext8(type=98)，载荷是各块解压后字节数的 MessagePack 整数序列
                  [1..N] bin，各块的 LZ4 block
串联解压后 = 一份 MessagePack 文档：

MenuAssets = [ fileName, [Menu, ...] ]
Menu       = indexed array，宽度 21/22/26/27/28/30/31/32，槽位不随宽度位移
```

单块压缩是 ext8(type=99)，未压缩的文件直接是普通 MessagePack 数组——两种都要认。

槽位表见 `SLOTS`。对本产线有用的只有三个：`itemName`（下拉/底部条显示的名字）、
`infoText`（说明栏）、`categoryText`（分类枚举名，用于切批与术语分组）。

## 为什么值得单独成模块

这个格式一度被判断成"二进制切不出干净条目、只能实机 dump"。真正的原因是**读法**：
把 TextAsset 的 `m_Script` 当 str 再 `encode('utf-8', 'replace')`，LZ4 块里所有非 UTF-8
字节都会被替换成 `?`，于是文件头 `9a c7 1b 62`（array + ext98）变成 `3f 3f 1b 62`。
正确做法是 `encode('utf-8', 'surrogateescape')` 原样往返，`normalize_bytes()` 就是这个。

格式依据 MeidoSerialization（BSD-3-Clause）：
`service/KCES/menuassets.go` 给出 Menu 槽位语义，`serialization/KCES/msgpack/msgpack.go`
给出 ext98/ext99 的线格式。这里只实现了"读"，写回不在此模块范围内。
"""
import struct

SLOT_LZ4_ARRAY = 98
SLOT_LZ4_BLOCK = 99

#: Menu 的 indexed array 槽位；`None` 表示该位在 C# 侧没有成员（Key(24)）
SLOTS = (
    'version', 'guid', 'id', 'fileName', 'itemName', 'iconFileName', 'infoText',
    'priority', 'parentId', 'isMan', 'isDiff', 'isDelete', 'commandList',
    'categoryText', 'colorSetText', 'defineTagNames', 'preMulTexDatas',
    'colvariFileNameExp', 'colvariInfo', 'srcFileHashCRC32', 'defineFirst',
    'partsVer', 'isRecommendMan', 'targetBodyType', None, 'attribute', 'hideInEdit',
    'toeLockSlotId', 'exportModelFormTextureName', 'isHarayureAvailable',
    'skirt_phys', 'hairMake',
)

_EXT_MARKERS = (0xd4, 0xd5, 0xd6, 0xd7, 0xd8, 0xc7, 0xc8, 0xc9)
_FIXEXT_SIZES = {0xd4: 1, 0xd5: 2, 0xd6: 4, 0xd7: 8, 0xd8: 16}


class MenuAssetsError(ValueError):
    """`.menuassets` 结构与预期不符。"""


def normalize_bytes(raw):
    """把 UnityPy 读出来的 `m_Script` 收敛成原始字节。

    UnityPy 把 TextAsset 的载荷按 UTF-8 解码成 str，非法字节用 surrogate 表示；
    必须用 surrogateescape 才能逐字节还原。用 replace 会把二进制变成 `?`，
    再用任何解析器都读不出来——这是本模块存在的第一条理由。
    """
    if isinstance(raw, str):
        return raw.encode('utf-8', 'surrogateescape')
    return bytes(raw)


# ---------------------------------------------------------------- 基础读取


def _read_int(buf, pos):
    if pos >= len(buf):
        raise MenuAssetsError('整数读取越界 @%d' % pos)
    b = buf[pos]
    if b <= 0x7f:
        return b, pos + 1
    if b >= 0xe0:
        return b - 256, pos + 1
    if b == 0xcc:
        return buf[pos + 1], pos + 2
    if b == 0xcd:
        return struct.unpack_from('>H', buf, pos + 1)[0], pos + 3
    if b == 0xce:
        return struct.unpack_from('>I', buf, pos + 1)[0], pos + 5
    if b == 0xcf:
        return struct.unpack_from('>Q', buf, pos + 1)[0], pos + 9
    if b == 0xd0:
        return struct.unpack_from('>b', buf, pos + 1)[0], pos + 2
    if b == 0xd1:
        return struct.unpack_from('>h', buf, pos + 1)[0], pos + 3
    if b == 0xd2:
        return struct.unpack_from('>i', buf, pos + 1)[0], pos + 5
    if b == 0xd3:
        return struct.unpack_from('>q', buf, pos + 1)[0], pos + 9
    raise MenuAssetsError('不是整数 @%d: 0x%02x' % (pos, b))


def _read_array_header(buf, pos):
    if pos >= len(buf):
        raise MenuAssetsError('数组头读取越界 @%d' % pos)
    b = buf[pos]
    if 0x90 <= b <= 0x9f:
        return b & 0x0f, pos + 1
    if b == 0xdc:
        return struct.unpack_from('>H', buf, pos + 1)[0], pos + 3
    if b == 0xdd:
        return struct.unpack_from('>I', buf, pos + 1)[0], pos + 5
    raise MenuAssetsError('不是数组 @%d: 0x%02x' % (pos, b))


def _read_ext(buf, pos):
    if pos >= len(buf):
        raise MenuAssetsError('ext 读取越界 @%d' % pos)
    b = buf[pos]
    if b in _FIXEXT_SIZES:
        size, ext_type, start = _FIXEXT_SIZES[b], buf[pos + 1], pos + 2
    elif b == 0xc7:
        size, ext_type, start = buf[pos + 1], buf[pos + 2], pos + 3
    elif b == 0xc8:
        size = struct.unpack_from('>H', buf, pos + 1)[0]
        ext_type, start = buf[pos + 3], pos + 4
    elif b == 0xc9:
        size = struct.unpack_from('>I', buf, pos + 1)[0]
        ext_type, start = buf[pos + 5], pos + 6
    else:
        raise MenuAssetsError('不是 ext @%d: 0x%02x' % (pos, b))
    end = start + size
    if end > len(buf):
        raise MenuAssetsError('ext 载荷越界 @%d（需要 %d 字节）' % (pos, size))
    return ext_type, buf[start:end], end


def _read_bin(buf, pos):
    if pos >= len(buf):
        raise MenuAssetsError('bin 读取越界 @%d' % pos)
    b = buf[pos]
    if b == 0xc4:
        size, start = buf[pos + 1], pos + 2
    elif b == 0xc5:
        size, start = struct.unpack_from('>H', buf, pos + 1)[0], pos + 3
    elif b == 0xc6:
        size, start = struct.unpack_from('>I', buf, pos + 1)[0], pos + 5
    else:
        raise MenuAssetsError('不是 bin @%d: 0x%02x' % (pos, b))
    end = start + size
    if end > len(buf):
        raise MenuAssetsError('bin 载荷越界 @%d（需要 %d 字节）' % (pos, size))
    return buf[start:end], end


# ---------------------------------------------------------------- 解压


def decompress(data):
    """按 ext98 / ext99 / 未压缩三种形态取出 MessagePack 字节。

    返回的字节仍可能是**未解压**的普通 MessagePack 数组（游戏对不可压缩的小文件
    就是这么写的），交由 `decode()` 继续处理。
    """
    import lz4.block

    if not data:
        return data

    b0 = data[0]

    # 单块：ext99，载荷 = 一个 MessagePack 解压字节数 + LZ4 数据
    if b0 in _EXT_MARKERS:
        ext_type, payload, end = _read_ext(data, 0)
        if end != len(data):
            raise MenuAssetsError('LZ4Block 尾部多出 %d 字节' % (len(data) - end))
        if ext_type != SLOT_LZ4_BLOCK:
            return data
        size, consumed = _read_int(payload, 0)
        return lz4.block.decompress(payload[consumed:], uncompressed_size=size)

    # 多块：array(N+1) + ext98(各块解压大小) + N 个 bin
    if 0x90 <= b0 <= 0x9f or b0 in (0xdc, 0xdd):
        count, pos = _read_array_header(data, 0)
        if count < 2 or pos >= len(data) or data[pos] not in _EXT_MARKERS:
            return data
        ext_type, payload, pos = _read_ext(data, pos)
        if ext_type != SLOT_LZ4_ARRAY:
            return data

        sizes = []
        pp = 0
        while pp < len(payload):
            value, pp = _read_int(payload, pp)
            sizes.append(value)
        if len(sizes) != count - 1:
            raise MenuAssetsError('ext98 声明 %d 块，数组却给了 %d 块'
                                  % (len(sizes), count - 1))

        out = bytearray()
        for i, size in enumerate(sizes):
            chunk, pos = _read_bin(data, pos)
            out += lz4.block.decompress(chunk, uncompressed_size=size)
        if pos != len(data):
            raise MenuAssetsError('LZ4BlockArray 尾部多出 %d 字节' % (len(data) - pos))
        return bytes(out)

    return data


# ---------------------------------------------------------------- 解析


def menu_dict(array):
    """按 `SLOTS` 把一条 Menu 的 indexed array 映射成 dict，附带 `_width`。"""
    if not isinstance(array, (list, tuple)):
        raise MenuAssetsError('Menu 不是数组：%r' % (type(array),))
    width = len(array)
    out = {'_width': width}
    for i, value in enumerate(array):
        key = SLOTS[i] if i < len(SLOTS) else 'slot%d' % i
        if key is not None:
            out[key] = value
    return out


def decode(data):
    """`.menuassets` 字节 -> ``{'fileName': str|None, 'menus': [dict, ...]}``。"""
    import msgpack

    raw = normalize_bytes(data)
    try:
        doc = msgpack.unpackb(decompress(raw), raw=False, strict_map_key=False)
    except MenuAssetsError:
        raise
    except Exception as e:                      # msgpack 的异常类型随版本变动
        raise MenuAssetsError('MessagePack 解析失败：%s' % e)

    if not isinstance(doc, (list, tuple)) or len(doc) < 2:
        raise MenuAssetsError('MenuAssets 结构应为 [fileName, [Menu...]]')
    menus = doc[1]
    if not isinstance(menus, (list, tuple)):
        raise MenuAssetsError('MenuAssets[1] 不是数组')
    return {
        'fileName': doc[0],
        'menus': [menu_dict(m) for m in menus if isinstance(m, (list, tuple))],
    }


def strings(doc):
    """从解码结果里取本产线关心的三类文本：``[(text, kind, category, fileName), ...]``。"""
    out = []
    for menu in doc.get('menus') or []:
        category = menu.get('categoryText') or ''
        menu_file = menu.get('fileName') or ''
        for kind, key in (('name', 'itemName'), ('info', 'infoText')):
            value = menu.get(key)
            if isinstance(value, str) and value.strip():
                out.append((value, kind, category, menu_file))
    return out
