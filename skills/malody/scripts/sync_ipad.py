#!/usr/bin/env python3
r"""Malody V iOS 局域网快传（SMB）探测、实谱标尺扫描与曲包推送工具（Windows）。

仅依赖 Python 标准库。官方文档协议：\\<IP>\Malody，用户名 Malody，密码留空。
用法：
    uv run --no-project python sync_ipad.py probe --ip 192.168.1.4
    uv run --no-project python sync_ipad.py scan --ip 192.168.1.4 --filter 3dan
    uv run --no-project python sync_ipad.py push --ip 192.168.1.4 --src ./chart.mcz --name Jay_Chou_-_Uncle_Joker --clean-old-mc
"""

import argparse
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import zipfile

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
import validate_mcz  # noqa: E402


def tcp_445_open(ip, timeout=2.0):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect((ip, 445))
        return True
    except OSError:
        return False
    finally:
        s.close()


def mount_smb(ip):
    share = rf"\\{ip}\Malody"
    if not tcp_445_open(ip):
        raise SystemExit(
            f"连接失败：{ip}:445（SMB）未响应。\n"
            "请确认 iPad 亮屏停留在 Malody「导入 → 导入谱面 → 局域网快传（工作中）」界面且与本机同网段。"
        )
    if not os.path.isdir(os.path.join(share, "chart")):
        subprocess.run(["net", "use", share, "/delete", "/y"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        r = subprocess.run(["net", "use", share, "", "/user:Malody"], capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit(f"SMB 挂载失败（exit={r.returncode}）：{r.stdout} {r.stderr}")
    return share


def cmd_probe(args):
    ok = tcp_445_open(args.ip, args.timeout)
    print(f"SMB {args.ip}:445 -> {'OPEN（可连接）' if ok else 'CLOSED（未开启或已休眠）'}")
    sys.exit(0 if ok else 1)


def cmd_scan(args):
    share = mount_smb(args.ip)
    chart_bin = os.path.join(share, "chart.bin")
    if not os.path.exists(chart_bin):
        raise SystemExit(f"未找到 {chart_bin}")

    with tempfile.TemporaryDirectory() as tmp:
        local_cb = os.path.join(tmp, "chart.bin")
        shutil.copy2(chart_bin, local_cb)
        raw = open(local_cb, "rb").read().decode("utf-8", errors="ignore")

    paths = sorted(set(re.findall(r'Documents/chart/([^\x00-\x1f"\\]+?\.mc)', raw)))
    if args.filter:
        kw = args.filter.lower()
        paths = [p for p in paths if kw in p.lower()]

    print(f"在平板 chart.bin 中匹配到 {len(paths)} 个 .mc（最多分析前 {args.limit} 个）：\n")
    hdr = f"{'Title':24s} | {'Version':22s} | {'BPM':5s} | {'NPS':5s} {'P80':4s} {'P95':4s} {'Pk':4s} | {'2K%':4s} {'3K%':4s} {'LN%':4s} | {'dt10':4s} | {'jkF':3s} {'CJ':3s}"
    print(hdr)
    print("-" * len(hdr))
    shown = 0
    for relp in paths:
        if shown >= args.limit:
            break
        fp = os.path.join(share, "chart", relp.replace("/", "\\"))
        if not os.path.exists(fp):
            continue
        try:
            r = validate_mcz.analyze_chart(fp)
        except Exception:
            continue
        if r.get("keys") != 4 or "total_notes" not in r:
            continue
        shown += 1
        cp = r["chord_pct"]
        print(
            f"{str(r['title'])[:24]:24s} | {str(r['version'])[:22]:22s} | {r['bpm']:5.1f} | "
            f"{r['avg_nps']:5.2f} {r['p80']:4.1f} {r['p95']:4.1f} {r['peak2']:4.1f} | "
            f"{cp.get(2,0):4.1f} {cp.get(3,0):4.1f} {r['ln_pct']:4.1f} | "
            f"{r['dt10']:4.0f} | {r['jk_fast']:3d} {r['cj']:3d}"
        )


def cmd_push(args):
    if not args.name.isascii() or any(ch in args.name for ch in r'\/:*?"<>|'):
        raise SystemExit(f"错误：目标目录名 --name 必须为纯 ASCII 合法目录名，实际为: {args.name!r}")

    # 推送前先校验本地谱面
    res = validate_mcz.analyze_chart(args.src)
    if res["errors"]:
        print("推送中止：本地谱面未通过格式校验：")
        for e in res["errors"]:
            print("  -", e)
        sys.exit(1)

    share = mount_smb(args.ip)
    dst_dir = os.path.join(share, "chart", args.name)
    os.makedirs(dst_dir, exist_ok=True)

    if args.clean_old_mc:
        for fn in os.listdir(dst_dir):
            if fn.lower().endswith(".mc"):
                os.remove(os.path.join(dst_dir, fn))
                print(f"已清理旧谱面文件: {fn}")

    if os.path.isdir(args.src):
        for fn in os.listdir(args.src):
            sp = os.path.join(args.src, fn)
            if os.path.isfile(sp):
                if not fn.isascii():
                    raise SystemExit(f"拒绝推送非 ASCII 文件名（易乱码）: {fn}")
                shutil.copy2(sp, os.path.join(dst_dir, fn))
    elif zipfile.is_zipfile(args.src):
        with zipfile.ZipFile(args.src, "r") as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                if not info.filename.isascii() or "/" in info.filename or "\\" in info.filename:
                    raise SystemExit(f"拒绝解压非法或非 ASCII 条目: {info.filename}")
                with zf.open(info) as src_f, open(os.path.join(dst_dir, info.filename), "wb") as dst_f:
                    shutil.copyfileobj(src_f, dst_f)
    else:
        fn = os.path.basename(args.src)
        if not fn.isascii():
            raise SystemExit(f"拒绝推送非 ASCII 文件名: {fn}")
        shutil.copy2(args.src, os.path.join(dst_dir, fn))

    print(f"\n已推送到平板目录: {dst_dir}")
    for fn in sorted(os.listdir(dst_dir)):
        fp = os.path.join(dst_dir, fn)
        print(f"  {fn:32s} {os.path.getsize(fp):>10d} bytes")
    print("\n请在平板 Malody 局域网快传界面点击「结束（Finish）」以自动刷新曲库。")


def main():
    parser = argparse.ArgumentParser(description="Malody V iOS SMB 局域网快传助手")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_probe = sub.add_parser("probe", help="快速探测平板 TCP 445（SMB）是否开启")
    p_probe.add_argument("--ip", required=True)
    p_probe.add_argument("--timeout", type=float, default=2.0)
    p_probe.set_defaults(func=cmd_probe)

    p_scan = sub.add_parser("scan", help="扫描平板 chart.bin 并输出 4K 实谱标尺")
    p_scan.add_argument("--ip", required=True)
    p_scan.add_argument("--filter", default="", help="按路径关键字过滤（如 3dan、_song_50）")
    p_scan.add_argument("--limit", type=int, default=25, help="最多分析条数")
    p_scan.set_defaults(func=cmd_scan)

    p_push = sub.add_parser("push", help="校验并将 .mcz / 目录 / .mc 推送到平板 chart/<name>")
    p_push.add_argument("--ip", required=True)
    p_push.add_argument("--src", required=True, help="本地 .mcz、谱面目录或单个 .mc")
    p_push.add_argument("--name", required=True, help="平板 chart/ 下的纯 ASCII 目录名（如 Jay_Chou_-_Uncle_Joker）")
    p_push.add_argument("--clean-old-mc", action="store_true", help="推送前清理目标目录内旧 .mc，避免改名后残留重复难度")
    p_push.set_defaults(func=cmd_push)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
