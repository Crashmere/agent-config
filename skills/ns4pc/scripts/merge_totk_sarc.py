#!/usr/bin/env python3
r"""基于原版 v1.2.1 romfs.bin 与 ZsDic.pack.zs，对两个《王国之泪》Mod 执行无损 3-way SARC 合并。

依赖 Python 3.14 标准库 `compression.zstd`，无需安装任何第三方包。

用法示例:
    # 仅审计两个 Mod 之间的文件重叠与 .pack.zs 内部 3-way 冲突（不写盘）
    uv run --no-project --python 3.14 python scripts/merge_totk_sarc.py \
        --base-mod "D:\mods\SageWheel 1.3.3" \
        --overlay-mod "D:\mods\Better Sages Mod" \
        --dry-run

    # 执行无损 3-way SARC 合并并逐包做 Zstd 回读校验
    uv run --no-project --python 3.14 python scripts/merge_totk_sarc.py \
        --base-mod "D:\mods\SageWheel 1.3.3" \
        --overlay-mod "D:\mods\Better Sages Mod" \
        --output "C:\Users\Administrator\Documents\Switch\totk-pc-recomp\game\mods\SageWheel + Better Sages (Merged)"
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import struct
import sys
from pathlib import Path

try:
    from compression import zstd
except ImportError as exc:  # pragma: no cover
    print(
        "错误：当前 Python 版本不支持标准库 `compression.zstd`，请使用 Python 3.14+ 运行：\n"
        "  uv run --no-project --python 3.14 python scripts/merge_totk_sarc.py ...",
        file=sys.stderr,
    )
    raise SystemExit(2) from exc

DEFAULT_ROMFS_DIR = (
    Path.home() / "Documents" / "Switch" / "totk-pc-recomp" / "game" / "romfs"
)


def sarc_hash(name: str, key: int = 0x65) -> int:
    h = 0
    for b in name.encode("utf-8"):
        h = (h * key + b) & 0xFFFFFFFF
    return h


def align_up(value: int, alignment: int) -> int:
    return (value + alignment - 1) & ~(alignment - 1)


def read_sarc(data: bytes) -> tuple[dict[str, bytes], int, int]:
    if data[:4] != b"SARC":
        raise ValueError(f"非法 SARC 文件头: {data[:4]!r}")
    hdr_len, bom, _fsize, data_off, ver = struct.unpack_from("<HHIIH", data, 4)
    if bom != 0xFEFF:
        raise ValueError(f"仅支持小端序 SARC（BOM=0xFEFF），实际为 {bom:#06x}")

    sfat_off = hdr_len
    if data[sfat_off : sfat_off + 4] != b"SFAT":
        raise ValueError("缺少 SFAT 区块")
    sfat_hdr_len, node_count, hash_key = struct.unpack_from("<HHI", data, sfat_off + 4)

    nodes: list[tuple[int, int, int, int]] = []
    pos = sfat_off + sfat_hdr_len
    for _ in range(node_count):
        nodes.append(struct.unpack_from("<IIII", data, pos))
        pos += 16

    sfnt_off = pos
    if data[sfnt_off : sfnt_off + 4] != b"SFNT":
        raise ValueError("缺少 SFNT 区块")
    sfnt_hdr_len = struct.unpack_from("<H", data, sfnt_off + 4)[0]
    str_base = sfnt_off + sfnt_hdr_len

    files: dict[str, bytes] = {}
    for _nh, fattr, dstart, dend in nodes:
        if not (fattr & 0x01000000):
            raise ValueError("不支持无文件名哈希条目的 SARC 归档")
        name_off = (fattr & 0xFFFF) * 4
        end = data.index(b"\x00", str_base + name_off)
        name = data[str_base + name_off : end].decode("utf-8")
        files[name] = data[data_off + dstart : data_off + dend]
    return files, hash_key, ver


def get_alignment(name: str, content: bytes) -> int:
    if name.endswith(
        (".bgyml", ".byml", ".ainb", ".bphcl", ".bphnm", ".bphsc", ".bphsh")
    ):
        return 8
    if name.endswith((".bfres", ".bntx", ".bars", ".baev")):
        return 0x2000
    if len(content) >= 4 and content[:4] in (b"SARC", b"FRES", b"BNTX"):
        return 0x80
    return 0x10


def write_sarc(files: dict[str, bytes], hash_key: int = 0x65, ver: int = 0x0100) -> bytes:
    items = sorted(
        ((sarc_hash(k, hash_key), k, v) for k, v in files.items()),
        key=lambda x: x[0],
    )
    sfnt_strs = bytearray()
    name_offs: list[int] = []
    for _, k, _ in items:
        name_offs.append(len(sfnt_strs) // 4)
        enc = k.encode("utf-8") + b"\x00"
        pad = align_up(len(enc), 4) - len(enc)
        sfnt_strs.extend(enc + b"\x00" * pad)

    sfat_len = 12 + 16 * len(items)
    sfnt_len = 8 + len(sfnt_strs)
    data_off = align_up(20 + sfat_len + sfnt_len, 0x80)

    data_buf = bytearray()
    sfat_nodes: list[tuple[int, int, int, int]] = []
    for (nh, k, content), noff in zip(items, name_offs):
        al = get_alignment(k, content)
        cur = data_off + len(data_buf)
        pad = align_up(cur, al) - cur
        if pad:
            data_buf.extend(b"\x00" * pad)
        start = len(data_buf)
        data_buf.extend(content)
        end = len(data_buf)
        sfat_nodes.append((nh, 0x01000000 | noff, start, end))

    fsize = data_off + len(data_buf)
    out = bytearray()
    out.extend(b"SARC")
    out.extend(struct.pack("<HHIIHH", 20, 0xFEFF, fsize, data_off, ver, 0))
    out.extend(b"SFAT")
    out.extend(struct.pack("<HHI", 12, len(items), hash_key))
    for node in sfat_nodes:
        out.extend(struct.pack("<IIII", *node))
    out.extend(b"SFNT")
    out.extend(struct.pack("<HH", 8, 0))
    out.extend(sfnt_strs)
    out.extend(b"\x00" * (data_off - len(out)))
    out.extend(data_buf)
    if len(out) != fsize:
        raise RuntimeError(f"SARC 封装长度校验失败: {len(out)} != {fsize}")
    return bytes(out)


class VanillaRomFS:
    """读取 totk-pc-recomp 解包生成的 romfs.bin 与 index.json。"""

    def __init__(self, romfs_dir: Path):
        self.romfs_dir = romfs_dir
        idx_path = romfs_dir / "index.json"
        bin_path = romfs_dir / "romfs.bin"
        if not idx_path.is_file() or not bin_path.is_file():
            raise FileNotFoundError(
                f"未在 {romfs_dir} 找到 index.json 与 romfs.bin，请通过 --romfs 指定正确目录"
            )
        idx = json.loads(idx_path.read_text(encoding="utf-8"))
        self.lookup: dict[str, dict] = {e["path"]: e for e in idx["files"]}
        self.lookup_lower: dict[str, str] = {
            e["path"].lower(): e["path"] for e in idx["files"]
        }
        self.bin_path = bin_path

        zsdic_raw = zstd.decompress(self.read("Pack/ZsDic.pack.zs"))
        zsdics, _, _ = read_sarc(zsdic_raw)
        self.pack_dict = zstd.ZstdDict(zsdics["pack.zsdic"])

    def resolve_path(self, rel_posix: str) -> str | None:
        if rel_posix in self.lookup:
            return rel_posix
        return self.lookup_lower.get(rel_posix.lower())

    def read(self, rel_posix: str) -> bytes:
        key = self.resolve_path(rel_posix)
        if key is None:
            raise KeyError(f"原版 romfs 中不存在: {rel_posix}")
        entry = self.lookup[key]
        with self.bin_path.open("rb") as f:
            f.seek(entry["offset"])
            return f.read(entry["size"])

    def load_pack(self, raw: bytes) -> tuple[dict[str, bytes], int, int]:
        return read_sarc(zstd.decompress(raw, zstd_dict=self.pack_dict))

    def save_pack(self, files: dict[str, bytes], hash_key: int, ver: int) -> bytes:
        raw_sarc = write_sarc(files, hash_key, ver)
        comp = zstd.compress(raw_sarc, level=6, zstd_dict=self.pack_dict)
        verified, _, _ = read_sarc(zstd.decompress(comp, zstd_dict=self.pack_dict))
        if verified != files:
            raise RuntimeError("Zstd + SARC 回读校验不一致")
        return comp


def normalize_mod_root(mod_dir: Path) -> Path:
    """兼容直接含 romfs/exefs 或嵌套 contents/<TitleID>/ 的常见 Mod 解包结构。"""
    for sub in ("romfs", "exefs", "cheats"):
        if (mod_dir / sub).is_dir():
            return mod_dir
    contents = mod_dir / "contents"
    if contents.is_dir():
        children = [p for p in contents.iterdir() if p.is_dir()]
        if len(children) == 1:
            return children[0]
    return mod_dir


def collect_rel_files(root: Path) -> dict[str, Path]:
    result: dict[str, Path] = {}
    if not root.is_dir():
        return result
    for p in sorted(root.rglob("*")):
        if p.is_file():
            rel = p.relative_to(root).as_posix()
            result[rel.lower()] = p
    return result


def find_extra_variant_targets(
    base_files: dict[str, Path],
    overlay_rel_posix: str,
    variant_subdirs: list[str],
) -> list[str]:
    """按显式指定的变体子目录名（如 SageWheel_v110）定位同目录变体副本。"""
    if not variant_subdirs:
        return []
    parent = Path(overlay_rel_posix).parent.as_posix().lower()
    fname = Path(overlay_rel_posix).name.lower()
    matches: list[str] = []
    for subdir in variant_subdirs:
        cand = f"{parent}/{subdir.lower()}/{fname}"
        if cand != overlay_rel_posix.lower() and cand in base_files:
            matches.append(cand)
    return matches


def main() -> int:
    parser = argparse.ArgumentParser(
        description="基于原版 v1.2.1 romfs.bin 与 ZsDic.pack.zs 执行《王国之泪》Mod 无损 3-way SARC 合并。"
    )
    parser.add_argument(
        "--romfs",
        type=Path,
        default=DEFAULT_ROMFS_DIR,
        help=f"含 romfs.bin 与 index.json 的原版 romfs 目录（默认：{DEFAULT_ROMFS_DIR}）",
    )
    parser.add_argument("--base-mod", type=Path, required=True, help="基础 Mod 目录（Mod A，保留其 exefs 与基础结构）")
    parser.add_argument("--overlay-mod", type=Path, required=True, help="叠加 Mod 目录（Mod B，合入其增量改动）")
    parser.add_argument("--output", type=Path, help="合并输出 Mod 目录（--dry-run 模式下可省略）")
    parser.add_argument("--dry-run", action="store_true", help="仅做 3-way 冲突审计，不写入磁盘")
    parser.add_argument(
        "--prefer",
        choices=("error", "base", "overlay"),
        default="error",
        help="SARC 内同一子文件同时被两个 Mod 修改时的处理策略（默认 error 直接报错）",
    )
    parser.add_argument(
        "--variant-subdir",
        action="append",
        default=[],
        help="附加合并基础 Mod 同目录下的指定变体子目录（可重复传入，例如 --variant-subdir SageWheel_v110）",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="允许覆盖已存在的 --output 目录",
    )
    args = parser.parse_args()

    if not args.dry_run and not args.output:
        parser.error("非 --dry-run 模式必须指定 --output")

    base_root = normalize_mod_root(args.base_mod.resolve())
    overlay_root = normalize_mod_root(args.overlay_mod.resolve())
    vanilla = VanillaRomFS(args.romfs.resolve())

    base_files = collect_rel_files(base_root)
    overlay_files = collect_rel_files(overlay_root)

    # 识别冲突项与仅存在于 overlay 的增量项
    pack_jobs: list[tuple[str, str, Path, Path]] = []  # (base_rel_low, van_rel, base_path, overlay_path)
    non_pack_conflicts: list[str] = []
    copy_only: list[tuple[str, Path]] = []

    for rel_low, ov_path in overlay_files.items():
        rel_actual = ov_path.relative_to(overlay_root).as_posix()
        is_romfs = rel_low.startswith("romfs/")
        romfs_rel = rel_actual[len("romfs/") :] if is_romfs else ""

        if rel_low in base_files:
            if is_romfs and rel_low.endswith(".pack.zs") and vanilla.resolve_path(romfs_rel):
                pack_jobs.append((rel_low, romfs_rel, base_files[rel_low], ov_path))
                for extra_low in find_extra_variant_targets(
                    base_files, rel_low, args.variant_subdir
                ):
                    pack_jobs.append((extra_low, romfs_rel, base_files[extra_low], ov_path))
            else:
                non_pack_conflicts.append(rel_actual)
        else:
            copy_only.append((rel_actual, ov_path))
            if is_romfs and rel_low.endswith(".pack.zs") and vanilla.resolve_path(romfs_rel):
                for extra_low in find_extra_variant_targets(
                    base_files, rel_low, args.variant_subdir
                ):
                    pack_jobs.append((extra_low, romfs_rel, base_files[extra_low], ov_path))

    print(f"Base Mod   : {base_root}")
    print(f"Overlay Mod: {overlay_root}")
    print(f"SARC 合并目标数: {len(pack_jobs)}")
    print(f"直接拷贝增量文件数: {len(copy_only)}")
    print(f"非 .pack.zs 冲突文件数: {len(non_pack_conflicts)}")
    for rel in non_pack_conflicts:
        print(f"  [非 SARC 冲突] {rel}")

    if non_pack_conflicts and args.prefer == "error":
        print("错误：存在无法自动 3-way 合并的非 .pack.zs 同路径冲突，请先人工处理或指定 --prefer。", file=sys.stderr)
        return 1

    merged_payloads: dict[str, bytes] = {}
    hard_conflicts = 0
    for base_rel_low, van_rel, base_path, ov_path in pack_jobs:
        van_files, _, _ = vanilla.load_pack(vanilla.read(van_rel))
        base_pack, hk, ver = vanilla.load_pack(base_path.read_bytes())
        ov_pack, _, _ = vanilla.load_pack(ov_path.read_bytes())

        base_changed = {
            k for k in (set(base_pack) | set(van_files)) if base_pack.get(k) != van_files.get(k)
        }
        ov_changed = {
            k: ov_pack.get(k)
            for k in (set(ov_pack) | set(van_files))
            if ov_pack.get(k) != van_files.get(k)
        }
        overlap = sorted(base_changed & set(ov_changed))

        status = f"baseΔ={len(base_changed)}, overlayΔ={len(ov_changed)}, overlap={len(overlap)}"
        print(f"  [SARC] {base_rel_low} -> {status}")
        if overlap:
            for k in overlap:
                print(f"    ! 同键冲突: {k}")
            if args.prefer == "error":
                hard_conflicts += 1
                continue

        merged = dict(base_pack)
        for k, v in ov_changed.items():
            if k in base_changed and args.prefer == "base":
                continue
            if v is None:
                merged.pop(k, None)
            else:
                merged[k] = v

        if not args.dry_run:
            merged_payloads[base_rel_low] = vanilla.save_pack(merged, hk, ver)

    if hard_conflicts:
        print(f"\n中止：共有 {hard_conflicts} 个 SARC 包存在内部同键冲突。", file=sys.stderr)
        return 1

    if args.dry_run:
        print("\n审计完成（dry-run，未写入磁盘）。")
        return 0

    out_root = args.output.resolve()
    if out_root.exists():
        if not args.overwrite:
            print(f"错误：输出目录已存在（请加 --overwrite 覆盖）: {out_root}", file=sys.stderr)
            return 1
        shutil.rmtree(out_root)

    shutil.copytree(base_root, out_root)

    # 写回合并且已通过 Zstd 回读校验的 SARC 包
    for base_rel_low, payload in merged_payloads.items():
        actual_rel = base_files[base_rel_low].relative_to(base_root)
        target = out_root / actual_rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)

    # 拷贝无冲突增量文件
    for rel_actual, src_path in copy_only:
        dst_path = out_root / Path(rel_actual)
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_path, dst_path)

    # 若指定 --prefer overlay，覆盖非 SARC 冲突文件
    if args.prefer == "overlay":
        for rel_actual in non_pack_conflicts:
            src_path = overlay_root / Path(rel_actual)
            dst_path = out_root / Path(rel_actual)
            dst_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_path, dst_path)

    print(f"\n合并完成并全部通过 Zstd + SARC 回读校验：{out_root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
