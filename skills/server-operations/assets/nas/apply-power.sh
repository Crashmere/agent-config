#!/bin/sh
set -eu

# Apply the supported firmware controls on the G733 host.
printf '80\n' > /sys/class/power_supply/BAT0/charge_control_end_threshold
printf 'balanced\n' > /sys/firmware/acpi/platform_profile
for preference in /sys/devices/system/cpu/cpu[0-9]*/cpufreq/energy_performance_preference; do
    printf 'balance_power\n' > "$preference"
done
printf '0\n' > /sys/devices/system/cpu/cpufreq/boost
# Match processor.max_cstate=1 immediately on an already running acpi_idle host.
for state in /sys/devices/system/cpu/cpu[0-9]*/cpuidle/state[2-9]/disable; do
    [ -e "$state" ] || continue
    printf '1\n' > "$state"
done
printf '0\n' > /sys/class/leds/asus::kbd_backlight/brightness
# Disable 802.11 power save on wlp3s0 so AC-powered LAN requests avoid ~100ms DTIM wakeup jitter.
if [ -d /sys/class/net/wlp3s0 ]; then
    python3 - <<'PY' || true
import os, socket, struct
def pad4(b): return b + b'\0' * ((4 - len(b) % 4) % 4)
def nla(t, d): return pad4(struct.pack('HH', 4 + len(d), t) + d)
def parse(buf):
    i, out = 0, {}
    while i + 4 <= len(buf):
        l, t = struct.unpack_from('HH', buf, i)
        if l < 4: break
        out[t] = buf[i + 4:i + l]
        i += (l + 3) & ~3
    return out
s = socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, 16)
s.bind((os.getpid(), 0))
req = struct.pack('BBH', 3, 1, 0) + nla(2, b'nl80211\0')
s.send(struct.pack('IHHII', 16 + len(req), 0x10, 1, 1, os.getpid()) + req)
fam = struct.unpack('H', parse(s.recv(4096)[20:])[1])[0]
ifindex = socket.if_nametoindex('wlp3s0')
req = struct.pack('BBH', 61, 1, 0) + nla(3, struct.pack('I', ifindex)) + nla(93, struct.pack('I', 0))
s.send(struct.pack('IHHII', 16 + len(req), fam, 5, 2, os.getpid()) + req)
err = struct.unpack_from('i', s.recv(4096), 16)[0]
if err != 0:
    raise SystemExit(err)
PY
fi
