#!/usr/bin/env python3
"""对比合并版 XCI 的 HFS0 secure 分区与外部 NSP，排查重复或过时的更新/DLC。

用法:
    uv run --no-project python scripts/inspect_xci_duplicates.py <xci文件> <nsp文件或目录> [...]
"""

import os
import struct
import sys


def read_hfs0(f, offset):
    f.seek(offset)
    if f.read(4) != b"HFS0":
        raise ValueError(f"偏移 {offset:#x} 处不是合法 HFS0 分区")
    num_files, str_tab_size, _ = struct.unpack("<III", f.read(12))
    entries = []
    for _ in range(num_files):
        data_off, data_size, name_off, _hash_size, _pad, _hash = struct.unpack(
            "<QQIIQ32s", f.read(0x40)
        )
        entries.append((data_off, data_size, name_off))
    str_tab = f.read(str_tab_size)
    data_start = offset + 0x10 + num_files * 0x40 + str_tab_size
    result = []
    for data_off, data_size, name_off in entries:
        end = str_tab.find(b"\x00", name_off)
        name = str_tab[name_off:end].decode("utf-8", errors="replace")
        result.append((name, data_start + data_off, data_size))
    return result


def read_pfs0(f, offset=0):
    f.seek(offset)
    if f.read(4) != b"PFS0":
        raise ValueError(f"偏移 {offset:#x} 处不是合法 PFS0 容器")
    num_files, str_tab_size, _ = struct.unpack("<III", f.read(12))
    entries = []
    for _ in range(num_files):
        _data_off, data_size, name_off, _pad = struct.unpack("<QQII", f.read(0x18))
        entries.append((data_size, name_off))
    str_tab = f.read(str_tab_size)
    result = []
    for data_size, name_off in entries:
        end = str_tab.find(b"\x00", name_off)
        name = str_tab[name_off:end].decode("utf-8", errors="replace")
        result.append((name, data_size))
    return result


def load_xci_secure_files(xci_path):
    with open(xci_path, "rb") as f:
        f.seek(0x100)
        if f.read(4) != b"HEAD":
            raise ValueError(f"{xci_path} 不是合法 XCI 文件")
        f.seek(0x130)
        root_off, _root_size = struct.unpack("<QQ", f.read(16))
        for pname, poff, _psize in read_hfs0(f, root_off):
            if pname == "secure":
                files = read_hfs0(f, poff)
                return {n: s for n, _, s in files}
    raise ValueError(f"{xci_path} 中未找到 secure 分区")


def collect_nsps(targets):
    nsps = []
    for target in targets:
        if os.path.isdir(target):
            for root, _, names in os.walk(target):
                for name in sorted(names):
                    if name.lower().endswith(".nsp"):
                        nsps.append(os.path.join(root, name))
        elif os.path.isfile(target) and target.lower().endswith(".nsp"):
            nsps.append(target)
    return nsps


def main():
    if len(sys.argv) < 3:
        print(__doc__.strip(), file=sys.stderr)
        sys.exit(2)

    xci_path = sys.argv[1]
    nsps = collect_nsps(sys.argv[2:])
    if not nsps:
        print("未找到任何待对比的 .nsp 文件。", file=sys.stderr)
        sys.exit(1)

    xci_files = load_xci_secure_files(xci_path)
    cnmt_cnt = sum(1 for n in xci_files if n.endswith(".cnmt.nca"))
    tik_cnt = sum(1 for n in xci_files if n.endswith(".tik"))
    print(f"XCI: {xci_path}")
    print(f"  secure 文件数: {len(xci_files)} (cnmt.nca={cnmt_cnt}, tik={tik_cnt})\n")

    for nsp_path in nsps:
        with open(nsp_path, "rb") as f:
            entries = read_pfs0(f, 0)
        ncas = [(n, s) for n, s in entries if n.endswith(".nca")]
        matched = sum(1 for n, s in ncas if xci_files.get(n) == s)
        size_gb = os.path.getsize(nsp_path) / (1024 ** 3)
        status = "完全重复（可清理）" if (ncas and matched == len(ncas)) else "内容不同（请核对版本）"
        print(f"NSP: {nsp_path} ({size_gb:.3f} GB)")
        print(f"  NCA 匹配: {matched}/{len(ncas)} -> {status}")


if __name__ == "__main__":
    main()
