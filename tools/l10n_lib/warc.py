"""script.arc 的 warc 容器解析。"""
import struct
import zlib


def parse_warc(path):
    data = open(path, 'rb').read()
    if data[:4] != b'warc':
        raise SystemExit('不是 warc 归档: ' + path)
    entries_end = 0x1C + struct.unpack_from('<Q', data, 20)[0]
    pos = 0x1C
    while pos + 16 <= entries_end:
        _idx, _resv, _raw, comp = struct.unpack_from('<IIII', data, pos)
        if comp == 0 or pos + 16 + comp > entries_end:
            break
        yield zlib.decompress(data[pos + 16:pos + 16 + comp])
        pos += 16 + comp


def entries(path):
    return list(parse_warc(path))
