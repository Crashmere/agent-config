#!/usr/bin/env python3
r"""Malody V iOS 局域网快传（SMB）探测、浏览、实谱标尺扫描与曲包推送工具。

推荐通过 uv 隔离按需加载 pysmb（零全局污染，绕开 Windows 11 24H2 SMB 签名/空密码
Access Denied 阻断与 PowerShell 吞 "" 引号问题）；若未加载 pysmb，自动回退 Windows SMB。

协议参数：\\<IP>\Malody，用户名 Malody，密码留空（NTLMv2 Direct TCP 445）。
用法：
    uv run --no-project --with pysmb python sync_ipad.py probe --ip 192.168.1.4
    uv run --no-project --with pysmb python sync_ipad.py probe --ip auto
    uv run --no-project --with pysmb python sync_ipad.py ls --ip 192.168.1.4 --path /chart/Jay_Chou_Pack
    uv run --no-project --with pysmb python sync_ipad.py scan --ip 192.168.1.4 --filter 3dan
    uv run --no-project --with pysmb python sync_ipad.py push --ip 192.168.1.4 --src ./chart.mcz --name Jay_Chou_-_Uncle_Joker --clean-old-mc
"""

import argparse
import io
import os
import re
import socket
import subprocess
import sys
import tempfile
import zipfile

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
import validate_mcz  # noqa: E402

try:
    from smb.SMBConnection import SMBConnection
except ImportError:
    SMBConnection = None

# 常见代理/虚拟/链路本地前缀，禁止作为局域网探测网段
IGNORED_PREFIXES = ("127.", "169.254.", "172.19.", "198.18.", "100.64.")
DEFAULT_KNOWN_IP = "192.168.1.4"


def _local_lan_ipv4s():
    """提取本机物理局域网 IPv4（跳过回环、APIPA 与常见代理 TUN 接口）。"""
    ips = []
    if os.name == "nt":
        try:
            out = subprocess.check_output(["ipconfig"], text=True, errors="ignore")
            ips = re.findall(r"IPv4[^:]*:\s*(\d+\.\d+\.\d+\.\d+)", out)
        except Exception:
            pass
    if not ips:
        try:
            host_ips = socket.gethostbyname_ex(socket.gethostname())[2]
            ips.extend(host_ips)
        except Exception:
            pass
    return [ip for ip in dict.fromkeys(ips) if not ip.startswith(IGNORED_PREFIXES)]


def _bind_ip_for_target(target_ip):
    """若本机有与 target_ip 同 /24 的物理局域网 IP，返回它以绕开代理 tun0 路由。"""
    prefix = ".".join(target_ip.split(".")[:3]) + "."
    for lip in _local_lan_ipv4s():
        if lip.startswith(prefix):
            return lip
    return None


def _smb_negotiate_probe(ip, timeout=2.0):
    """真实发送 SMB2 Negotiate 报文，验证目标确有 SMB 服务响应（杜绝 tun0 假握手）。"""
    neg = (
        b"\xfeSMB" + b"\x40\x00" + b"\x00\x00" + b"\x00\x00\x00\x00"
        + b"\x00\x00" + b"\x01\x00" + b"\x00\x00\x00\x00" + b"\x00\x00\x00\x00"
        + b"\x00" * 8 + b"\x00" * 4 + b"\x00" * 4 + b"\x00" * 8 + b"\x00" * 16
        + b"\x24\x00" + b"\x03\x00" + b"\x01\x00" + b"\x00\x00"
        + b"\x00" * 4 + b"\x00" * 16 + b"\x00" * 8
        + b"\x02\x02" + b"\x10\x02" + b"\x00\x03"
    )
    pkt = b"\x00" + len(neg).to_bytes(3, "big") + neg
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        bind_ip = _bind_ip_for_target(ip)
        if bind_ip:
            s.bind((bind_ip, 0))
        s.connect((ip, 445))
        s.sendall(pkt)
        resp = s.recv(128)
        return len(resp) >= 8 and resp[4:8] in (b"\xfeSMB", b"\xffSMB")
    except OSError:
        return False
    finally:
        s.close()


def tcp_445_open(ip, timeout=2.0):
    """探测目标 IP 的 SMB 445 是否真实可达（兼容旧调用名，已防 tun0 假阳性）。"""
    return _smb_negotiate_probe(ip, timeout=timeout)


def _has_malody_share(ip, timeout=2.0):
    """若 pysmb 可用，进一步验证目标主机确实暴露了 Malody 共享（排除路由器等误判）。"""
    if SMBConnection is None:
        return True
    c = SMBConnection("Malody", "", "PC", "IPAD", use_ntlm_v2=True, is_direct_tcp=True)
    try:
        if not c.connect(ip, 445, timeout=timeout):
            return False
        shares = [s.name for s in c.listShares(timeout=timeout)]
        return any(name.lower() == "malody" for name in shares)
    except Exception:
        return False
    finally:
        try:
            c.close()
        except Exception:
            pass


def _candidate_lan_ips():
    """按优先级收集低噪声局域网候选 IP：net use 缓存 → 常用 IP → 物理网段 ARP 邻居。"""
    candidates = []
    local_ips = set(_local_lan_ipv4s())
    local_prefixes = {".".join(ip.split(".")[:3]) + "." for ip in local_ips}

    # 1. Windows net use 已记录的 Malody 共享 IP
    if os.name == "nt":
        try:
            out = subprocess.check_output(["net", "use"], text=True, errors="ignore")
            for m in re.finditer(r"\\\\(\d+\.\d+\.\d+\.\d+)\\Malody\b", out, re.I):
                candidates.append(m.group(1))
        except Exception:
            pass

    # 2. 已知常用平板 IP（仅当与本机物理网卡同 /24）
    if any(DEFAULT_KNOWN_IP.startswith(p) for p in local_prefixes):
        candidates.append(DEFAULT_KNOWN_IP)

    # 3. 本机物理局域网接口的动态 ARP 邻居（跳过路由器 .1 与本机，绝不扫 tun0）
    try:
        out = subprocess.check_output(["arp", "-a"], text=True, errors="ignore")
        current_iface_ok = False
        for line in out.splitlines():
            m_if = re.search(r"Interface:\s*(\d+\.\d+\.\d+\.\d+)", line, re.I)
            if m_if:
                iface_ip = m_if.group(1)
                current_iface_ok = not iface_ip.startswith(IGNORED_PREFIXES)
                continue
            if os.name == "nt" and not current_iface_ok:
                continue
            m = re.search(r"(\d+\.\d+\.\d+\.\d+)\s+([0-9a-f:-]{11,})\s+dynamic", line, re.I)
            if not m:
                continue
            ip = m.group(1)
            if ip in local_ips or ip.startswith(IGNORED_PREFIXES) or ip.endswith(".1") or ip.endswith(".255"):
                continue
            if local_prefixes and not any(ip.startswith(p) for p in local_prefixes):
                continue
            candidates.append(ip)
    except Exception:
        pass

    return list(dict.fromkeys(candidates))


def resolve_ipad_ip(ip_arg, timeout=2.0):
    """解析目标 IP；传 'auto' 或省略时自动按安全候选顺序定位 Malody 平板。"""
    if ip_arg and ip_arg.lower() != "auto":
        return ip_arg
    cands = _candidate_lan_ips()
    for ip in cands:
        if _smb_negotiate_probe(ip, timeout=timeout) and _has_malody_share(ip, timeout=timeout):
            return ip
    raise SystemExit(
        f"未在局域网候选地址 {cands} 中找到可连接的 Malody SMB 服务。\n"
        "请确认 iPad 亮屏停留在「导入 → 导入谱面 → 局域网快传（工作中）」界面，或显式传入 --ip <平板IP>。"
    )


def _norm_smb_path(rel_path):
    p = rel_path.replace("\\", "/").strip("/")
    return "/" + p if p else "/"


class PySmbClient:
    """基于 pysmb（NTLMv2 Direct TCP 445）的直连客户端，绕开 Windows SMB 客户端策略限制。"""

    def __init__(self, ip, timeout=5.0):
        self.ip = ip
        self.timeout = timeout
        if not _smb_negotiate_probe(ip, timeout=min(timeout, 2.0)):
            raise SystemExit(
                f"连接失败：{ip}:445（SMB）未响应。\n"
                "请确认 iPad 亮屏停留在 Malody「导入 → 导入谱面 → 局域网快传（工作中）」界面且与本机同网段。"
            )
        self.conn = SMBConnection("Malody", "", "PC", "IPAD", use_ntlm_v2=True, is_direct_tcp=True)
        try:
            ok = self.conn.connect(ip, 445, timeout=timeout)
        except Exception as exc:
            raise SystemExit(f"pysmb 连接 {ip}:445 失败：{exc}") from exc
        if not ok:
            raise SystemExit(f"pysmb 认证 {ip}:445（user='Malody', pw=''）失败。")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()

    def close(self):
        try:
            self.conn.close()
        except Exception:
            pass

    def listdir(self, rel_path="/"):
        path = _norm_smb_path(rel_path)
        items = []
        for entry in self.conn.listPath("Malody", path, timeout=max(self.timeout, 10.0)):
            if entry.filename in (".", ".."):
                continue
            items.append((entry.filename, bool(entry.isDirectory), int(entry.file_size)))
        return sorted(items, key=lambda x: x[0])

    def exists(self, rel_path):
        try:
            self.conn.getAttributes("Malody", _norm_smb_path(rel_path), timeout=self.timeout)
            return True
        except Exception:
            return False

    def ensure_dir(self, rel_path):
        path = _norm_smb_path(rel_path)
        if not self.exists(path):
            self.conn.createDirectory("Malody", path, timeout=self.timeout)

    def read_bytes(self, rel_path):
        buf = io.BytesIO()
        self.conn.retrieveFile("Malody", _norm_smb_path(rel_path), buf, timeout=30.0)
        return buf.getvalue()

    def write_bytes(self, rel_path, data):
        path = _norm_smb_path(rel_path)
        self.conn.storeFile("Malody", path, io.BytesIO(data), timeout=30.0)
        attr = self.conn.getAttributes("Malody", path, timeout=self.timeout)
        if int(attr.file_size) != len(data):
            raise SystemExit(f"远程校验失败：{path} 远端 {attr.file_size} bytes != 本地 {len(data)} bytes")

    def delete_file(self, rel_path):
        self.conn.deleteFiles("Malody", _norm_smb_path(rel_path), delete_matching_folders=False, timeout=self.timeout)

    def display_path(self, rel_path):
        clean = rel_path.replace("/", "\\").strip("\\")
        return rf"\\{self.ip}\Malody\{clean}" if clean else rf"\\{self.ip}\Malody"


class WindowsSmbClient:
    """Windows 原生 UNC / net use 回退通道（未安装 pysmb 时使用）。"""

    def __init__(self, ip, timeout=5.0):
        self.ip = ip
        self.share = mount_smb(ip, timeout=min(timeout, 2.0))

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        pass

    def _full(self, rel_path):
        clean = rel_path.replace("/", "\\").strip("\\")
        return os.path.join(self.share, clean) if clean else self.share

    def listdir(self, rel_path="/"):
        base = self._full(rel_path)
        items = []
        for fn in sorted(os.listdir(base)):
            fp = os.path.join(base, fn)
            is_dir = os.path.isdir(fp)
            sz = 0 if is_dir else os.path.getsize(fp)
            items.append((fn, is_dir, sz))
        return items

    def exists(self, rel_path):
        return os.path.exists(self._full(rel_path))

    def ensure_dir(self, rel_path):
        os.makedirs(self._full(rel_path), exist_ok=True)

    def read_bytes(self, rel_path):
        with open(self._full(rel_path), "rb") as f:
            return f.read()

    def write_bytes(self, rel_path, data):
        fp = self._full(rel_path)
        with open(fp, "wb") as f:
            f.write(data)
        remote_sz = os.path.getsize(fp)
        if remote_sz != len(data):
            raise SystemExit(f"远程校验失败：{fp} 远端 {remote_sz} bytes != 本地 {len(data)} bytes")

    def delete_file(self, rel_path):
        os.remove(self._full(rel_path))

    def display_path(self, rel_path):
        return self._full(rel_path)


def mount_smb(ip, timeout=2.0):
    """Windows 原生 SMB 挂载（仅回退模式使用；不主动清理已可用缓存）。"""
    share = rf"\\{ip}\Malody"
    if not _smb_negotiate_probe(ip, timeout=timeout):
        raise SystemExit(
            f"连接失败：{ip}:445（SMB）未响应。\n"
            "请确认 iPad 亮屏停留在 Malody「导入 → 导入谱面 → 局域网快传（工作中）」界面且与本机同网段。"
        )
    if not os.path.isdir(os.path.join(share, "chart")):
        r = subprocess.run(["net", "use", share, "", "/user:Malody"], capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit(
                f"Windows SMB 挂载失败（exit={r.returncode}）：{r.stdout.strip()} {r.stderr.strip()}\n"
                "提示：Windows 11 24H2 与 Malody iOS 内置 SMB 服务端易触发 System error 5 (Access Denied)。\n"
                "请改用隔离 pysmb 通道重试：\n"
                f"  uv run --no-project --with pysmb python \"{os.path.abspath(__file__)}\" ..."
            )
    return share


def open_client(ip, transport="auto", timeout=5.0):
    if transport == "pysmb":
        if SMBConnection is None:
            raise SystemExit(
                "未加载 pysmb，请通过 uv 隔离按需运行：\n"
                f"  uv run --no-project --with pysmb python \"{os.path.abspath(__file__)}\" ..."
            )
        return PySmbClient(ip, timeout=timeout)
    if transport == "windows":
        return WindowsSmbClient(ip, timeout=timeout)
    if SMBConnection is not None:
        return PySmbClient(ip, timeout=timeout)
    return WindowsSmbClient(ip, timeout=timeout)


def cmd_probe(args):
    ip = resolve_ipad_ip(args.ip, timeout=args.timeout) if args.ip.lower() == "auto" else args.ip
    ok = _smb_negotiate_probe(ip, timeout=args.timeout)
    if ok and SMBConnection is not None:
        share_ok = _has_malody_share(ip, timeout=args.timeout)
        status = "OPEN（Malody 共享就绪，pysmb 可直连）" if share_ok else "OPEN（445 响应 SMB，但未检出 Malody 共享）"
        print(f"SMB {ip}:445 -> {status}")
        sys.exit(0 if share_ok else 1)
    print(f"SMB {ip}:445 -> {'OPEN（可连接）' if ok else 'CLOSED（未开启或已休眠）'}")
    sys.exit(0 if ok else 1)


def cmd_ls(args):
    ip = resolve_ipad_ip(args.ip, timeout=args.timeout)
    with open_client(ip, transport=args.transport) as cli:
        items = cli.listdir(args.path)
        if args.custom_only:
            items = [it for it in items if not it[0].startswith("_song_")]
        print(f"目录 {cli.display_path(args.path)}（共 {len(items)} 项，通道={type(cli).__name__}）：")
        for name, is_dir, size in items:
            tag = "[DIR]" if is_dir else "[FIL]"
            sz = "-" if is_dir else f"{size:>10d} bytes"
            print(f"  {tag} {name:40s} {sz}")


def cmd_scan(args):
    ip = resolve_ipad_ip(args.ip, timeout=args.timeout)
    with open_client(ip, transport=args.transport) as cli:
        if not cli.exists("/chart.bin"):
            raise SystemExit(f"未找到 {cli.display_path('/chart.bin')}")
        raw = cli.read_bytes("/chart.bin").decode("utf-8", errors="ignore")
        paths = sorted(set(re.findall(r'Documents/chart/([^\x00-\x1f"\\]+?\.mc)', raw)))
        if args.filter:
            kw = args.filter.lower()
            paths = [p for p in paths if kw in p.lower()]

        print(f"在平板 chart.bin 中匹配到 {len(paths)} 个 .mc（最多分析前 {args.limit} 个，通道={type(cli).__name__}）：\n")
        hdr = (
            f"{'Title':24s} | {'Version':22s} | {'BPM':5s} | {'NPS':5s} {'P80':4s} {'P95':4s} {'Pk':4s} | "
            f"{'2K%':4s} {'3K%':4s} {'LN%':4s} | {'dt10':4s} | {'jkF':3s} {'CJ':3s}"
        )
        print(hdr)
        print("-" * len(hdr))
        shown = 0
        with tempfile.TemporaryDirectory() as tmp:
            for relp in paths:
                if shown >= args.limit:
                    break
                smb_rel = "/chart/" + relp.lstrip("/")
                try:
                    data = cli.read_bytes(smb_rel)
                    local_mc = os.path.join(tmp, f"chart_{shown}.mc")
                    with open(local_mc, "wb") as f:
                        f.write(data)
                    r = validate_mcz.analyze_chart(local_mc)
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


def _collect_payloads(src_path):
    """收集待推送文件列表 [(filename, bytes)]，强制纯 ASCII 文件名校验。"""
    payloads = []
    if os.path.isdir(src_path):
        for fn in sorted(os.listdir(src_path)):
            sp = os.path.join(src_path, fn)
            if os.path.isfile(sp):
                if not fn.isascii():
                    raise SystemExit(f"拒绝推送非 ASCII 文件名（易乱码）: {fn}")
                with open(sp, "rb") as f:
                    payloads.append((fn, f.read()))
    elif zipfile.is_zipfile(src_path):
        with zipfile.ZipFile(src_path, "r") as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                if not info.filename.isascii() or "/" in info.filename or "\\" in info.filename:
                    raise SystemExit(f"拒绝解压非法或非 ASCII 条目: {info.filename}")
                payloads.append((info.filename, zf.read(info)))
    else:
        fn = os.path.basename(src_path)
        if not fn.isascii():
            raise SystemExit(f"拒绝推送非 ASCII 文件名: {fn}")
        with open(src_path, "rb") as f:
            payloads.append((fn, f.read()))
    return payloads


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

    payloads = _collect_payloads(args.src)
    if not payloads:
        raise SystemExit(f"未找到可推送的文件：{args.src}")

    ip = resolve_ipad_ip(args.ip, timeout=args.timeout)
    dst_rel = f"/chart/{args.name}"

    with open_client(ip, transport=args.transport) as cli:
        cli.ensure_dir(dst_rel)

        if args.clean_old_mc:
            for fn, is_dir, _ in cli.listdir(dst_rel):
                if not is_dir and fn.lower().endswith(".mc"):
                    cli.delete_file(f"{dst_rel}/{fn}")
                    print(f"已清理旧谱面文件: {fn}")

        for fn, data in payloads:
            cli.write_bytes(f"{dst_rel}/{fn}", data)

        print(f"\n已推送并字节校验通过（通道={type(cli).__name__}）: {cli.display_path(dst_rel)}")
        for fn, is_dir, sz in cli.listdir(dst_rel):
            if not is_dir:
                print(f"  {fn:36s} {sz:>10d} bytes")
        print("\n请在平板 Malody 局域网快传界面点击「结束（Finish）」以自动刷新曲库。")


def main():
    parser = argparse.ArgumentParser(description="Malody V iOS SMB 局域网快传助手")
    sub = parser.add_subparsers(dest="cmd", required=True)

    def add_common(p):
        p.add_argument("--ip", default="auto", help="平板局域网 IP（默认 auto，自动按安全候选探测）")
        p.add_argument("--timeout", type=float, default=2.0, help="探测超时秒数（默认 2.0）")
        p.add_argument("--transport", choices=("auto", "pysmb", "windows"), default="auto", help="SMB 通道（默认 auto：优先 pysmb）")

    p_probe = sub.add_parser("probe", help="真实 SMB 握手探测平板 445（防代理 tun0 假开放）")
    add_common(p_probe)
    p_probe.set_defaults(func=cmd_probe)

    p_ls = sub.add_parser("ls", help="列出平板共享内指定目录内容")
    add_common(p_ls)
    p_ls.add_argument("--path", default="/chart", help="相对 Malody 共享根目录的路径（默认 /chart）")
    p_ls.add_argument("--custom-only", action="store_true", help="跳过 _song_* 商店目录，仅显示自制/合集目录")
    p_ls.set_defaults(func=cmd_ls)

    p_scan = sub.add_parser("scan", help="扫描平板 chart.bin 并输出 4K 实谱标尺")
    add_common(p_scan)
    p_scan.add_argument("--filter", default="", help="按路径关键字过滤（如 3dan、_song_50）")
    p_scan.add_argument("--limit", type=int, default=25, help="最多分析条数")
    p_scan.set_defaults(func=cmd_scan)

    p_push = sub.add_parser("push", help="校验并将 .mcz / 目录 / .mc 推送到平板 chart/<name>")
    add_common(p_push)
    p_push.add_argument("--src", required=True, help="本地 .mcz、谱面目录或单个 .mc")
    p_push.add_argument("--name", required=True, help="平板 chart/ 下的纯 ASCII 目录名（如 Jay_Chou_-_Uncle_Joker）")
    p_push.add_argument("--clean-old-mc", action="store_true", help="推送前清理目标目录内旧 .mc（多曲合集目录严禁使用）")
    p_push.set_defaults(func=cmd_push)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
