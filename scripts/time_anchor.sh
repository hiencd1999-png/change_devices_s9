#!/system/bin/sh
# OTIS-PC - lop dong bo /proc theo moc neo thoi gian.
#
# Vi sao can: hook clock_gettime chi sua duong libc. App nao doc thang
# /proc/uptime, /proc/stat (btime) hay /proc/sys/kernel/random/boot_id se thay
# gia tri that -> mau thuan voi muc "may da chay N ngay". Script nay bind-mount
# 3 file do sang ban da sua, cung mot moc voi .otispc_anchor.
#
# Dung:
#   sh time_anchor.sh status                 xem trang thai
#   sh time_anchor.sh apply                  ap dung ngay (can root)
#   sh time_anchor.sh install                cai tu chay moi lan boot
#   sh time_anchor.sh remove                 go bind mount + go autostart
#
# Moc neo: /data/local/tmp/.otispc_anchor  (dong 1: epoch, dong 2: boot_id)

ANCHOR=/data/local/tmp/.otispc_anchor
WORK=/data/local/tmp/.otispc_proc
SELF=/data/local/tmp/otispc_time_anchor.sh
PIDF=$WORK/daemon.pid

say() { echo "$*"; }

read_anchor() {
    [ -f "$ANCHOR" ] || { say "THIEU $ANCHOR"; return 1; }
    EPOCH=$(awk 'NR==1{print $1}' "$ANCHOR")
    BOOTID=$(awk 'NR==2{print $1}' "$ANCHOR")
    case "$EPOCH" in
        ''|*[!0-9]*) say "MOC KHONG HOP LE: $EPOCH"; return 1 ;;
    esac
    [ "$EPOCH" -gt 1000000000 ] || { say "MOC QUA CU: $EPOCH"; return 1; }
    NOW=$(date +%s)
    [ "$EPOCH" -le "$NOW" ] || { say "MOC O TUONG LAI: $EPOCH > $NOW"; return 1; }
    [ "$BOOTID" = "" ] && BOOTID=$(cat /proc/sys/kernel/random/boot_id 2>/dev/null)
    return 0
}

ctx_of() {  # lay SELinux context goc cua file de ban sao doc duoc
    ls -Zd "$1" 2>/dev/null | awk '{print $1}'
}

build() {
    read_anchor || return 1
    mkdir -p "$WORK" 2>/dev/null
    [ -d "$WORK" ] || { say "KHONG TAO DUOC $WORK (can root)"; return 1; }

    printf '%s\n' "$BOOTID" > "$WORK/boot_id"

    # /proc/stat: giu nguyen ban goc, chi thay btime va scale jiffies cho khop
    cat /proc/stat > "$WORK/stat" 2>/dev/null || return 1
    UP=$(awk '{printf "%d", $1}' /proc/uptime 2>/dev/null)
    [ "$UP" -gt 0 ] 2>/dev/null || UP=1
    FAKE=$(( $(date +%s) - EPOCH ))
    [ "$FAKE" -gt 0 ] || FAKE=1
    # he so = thoi gian khai / thoi gian that (tranh tran so: dung hang nghin)
    SCALE_N=$FAKE
    SCALE_D=$UP
    awk -v n="$SCALE_N" -v d="$SCALE_D" -v bt="$EPOCH" '
        /^cpu/ {
            printf "%s", $1
            for (i = 2; i <= NF; i++) printf " %d", ($i * n) / d
            printf "\n"; next
        }
        /^btime / { printf "btime %d\n", bt; next }
        { print }
    ' "$WORK/stat" > "$WORK/stat.new" 2>/dev/null && mv "$WORK/stat.new" "$WORK/stat"

    # daemon ghi /proc/uptime moi giay: uptime = now - EPOCH, tang dan
    cat > "$WORK/run.sh" <<'EOS'
#!/system/bin/sh
W=/data/local/tmp/.otispc_proc
E=$(awk 'NR==1{print $1}' /data/local/tmp/.otispc_anchor)
while [ -f /data/local/tmp/.otispc_anchor ]; do
    N=$(date +%s)
    U=$((N - E)); [ "$U" -lt 0 ] && U=0
    # dong 2 = tong thoi gian idle cua cac nhan (xap xi 0.75 * U * nhan)
    C=$(grep -c ^processor /proc/cpuinfo 2>/dev/null); [ "$C" -gt 0 ] 2>/dev/null || C=8
    I=$((U * 75 / 100 * C))
    printf '%d.00 %d.00\n' "$U" "$I" > "$W/uptime"
    sleep 1
done
EOS
    chmod 0755 "$WORK/run.sh"

    : > "$WORK/uptime"
    for f in uptime stat boot_id; do
        [ -f "$WORK/$f" ] || : > "$WORK/$f"
        chmod 0644 "$WORK/$f" 2>/dev/null
    done
    # context: chep y nguyen cua file goc, sai context la app doc khong duoc
    for pair in "uptime:/proc/uptime" "stat:/proc/stat" "boot_id:/proc/sys/kernel/random/boot_id"; do
        dst=${pair%%:*}; src=${pair#*:}
        c=$(ctx_of "$src")
        [ -n "$c" ] && chcon "$c" "$WORK/$dst" 2>/dev/null
    done
    return 0
}

mount_all() {
    for pair in "uptime:/proc/uptime" "stat:/proc/stat" "boot_id:/proc/sys/kernel/random/boot_id"; do
        src="$WORK/${pair%%:*}"
        dst="${pair#*:}"
        grep -q " $dst " /proc/mounts 2>/dev/null && umount "$dst" 2>/dev/null
        mount --bind "$src" "$dst" 2>/dev/null || say "bind that bai: $dst"
    done
}

daemon_start() {
    if [ -f "$PIDF" ] && kill -0 "$(cat "$PIDF")" 2>/dev/null; then
        return 0
    fi
    nohup sh "$WORK/run.sh" >/dev/null 2>&1 &
    echo $! > "$PIDF"
}

do_apply() {
    build || return 1
    mount_all
    daemon_start
    say "DA AP: uptime=$(awk '{printf "%d", $1}' /proc/uptime)s btime=$(awk '/^btime/{print $2}' /proc/stat)"
    return 0
}

do_status() {
    say "--- anchor ---"
    [ -f "$ANCHOR" ] && cat "$ANCHOR" || say "(chua co $ANCHOR)"
    say "--- thuc te ---"
    say "uptime : $(cat /proc/uptime 2>/dev/null)"
    say "btime  : $(awk '/^btime/{print $2}' /proc/stat 2>/dev/null)"
    say "boot_id: $(cat /proc/sys/kernel/random/boot_id 2>/dev/null)"
    say "--- bind ---"
    grep -E " /proc/(uptime|stat)$|random/boot_id " /proc/mounts 2>/dev/null || say "(khong co bind)"
    [ -f /data/local/tmp/.otispc_anchor_status ] && { say "--- lib ---"; cat /data/local/tmp/.otispc_anchor_status; }
}

do_remove() {
    for dst in /proc/uptime /proc/stat /proc/sys/kernel/random/boot_id; do
        umount "$dst" 2>/dev/null
    done
    [ -f "$PIDF" ] && kill "$(cat "$PIDF")" 2>/dev/null
    rm -f "$PIDF"
    rm -f /data/adb/service.d/otispc_time_anchor.sh /system/etc/init.d/otispc_time_anchor.sh 2>/dev/null
    say "DA GO"
}

do_install() {
    cp -f "$SELF" /data/adb/service.d/otispc_time_anchor.sh 2>/dev/null \
        && chmod 0755 /data/adb/service.d/otispc_time_anchor.sh \
        && say "da cai: /data/adb/service.d (Magisk)" && return 0
    mkdir -p /system/etc/init.d 2>/dev/null
    cp -f "$SELF" /system/etc/init.d/otispc_time_anchor.sh 2>/dev/null \
        && chmod 0755 /system/etc/init.d/otispc_time_anchor.sh \
        && say "da cai: /system/etc/init.d" && return 0
    say "KHONG CAI DUOC (khong co service.d, /system khong ghi duoc)"
    return 1
}

case "${1:-status}" in
    apply)   do_apply ;;
    status)  do_status ;;
    install) do_install ;;
    remove)  do_remove ;;
    *) echo "dung: $0 {apply|status|install|remove}"; exit 2 ;;
esac
