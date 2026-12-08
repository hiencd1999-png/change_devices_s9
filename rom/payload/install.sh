#!/sbin/sh
# OTIS merged-ROM payload.
#
# Duoc updater-script cua ROM goi sau khi da ghi xong system:
#   package_extract_file("otis/install.sh", "/tmp/otis_install.sh")
#   package_extract_file("otis/libtime_anchor.so", "/tmp/otis_lib.so")
#   run_program("/sbin/sh", "/tmp/otis_install.sh", "<so_ngay>")
#
# Nguyen tac: KHONG BAO GIO lam hong ROM.
#   - loi bat ky buoc nao -> go sach nhung gi da ghi, giu nguyen ban goc
#   - luon exit 0, de ROM van flash tiep va van boot duoc
#   - moc neo da co san (flash lai lan 2) -> giu nguyen, khong reset

DAYS="${1:-3}"
case "$DAYS" in
    ''|*[!0-9]*) DAYS=3 ;;
esac
[ "$DAYS" -gt 400 ] && DAYS=400

LOG() { echo "[OTIS] $*"; }

SRC_LIB="/tmp/otis_lib.so"
if [ ! -s "$SRC_LIB" ]; then
    LOG "FAIL: khong thay $SRC_LIB - bo qua, ROM van boot binh thuong"
    exit 0
fi

# ---------------------------------------------------------------- tim SYSTEM
S=""
MNT=""
FAKE="${OTIS_FAKE_ROOT:-}"

if [ -n "$FAKE" ]; then
    S="$FAKE/system"
    [ -d "$S" ] || S="$FAKE"
    LOG "che do test: SYSTEM=$S"
else
    if [ -f /system_root/system/build.prop ]; then
        S=/system_root/system
    elif [ -f /system/build.prop ]; then
        S=/system
    fi
    if [ -z "$S" ]; then
        mount -o rw /system_root >/dev/null 2>&1
        mount -o rw /system >/dev/null 2>&1
        [ -f /system_root/system/build.prop ] && S=/system_root/system
        [ -z "$S" ] && [ -f /system/build.prop ] && S=/system
    fi
    if [ -z "$S" ]; then
        mkdir -p /tmp/otis_mnt
        for d in /dev/block/bootdevice/by-name/system \
                 /dev/block/by-name/system \
                 /dev/block/platform/*/by-name/system \
                 /dev/block/platform/*/*/by-name/system; do
            [ -e "$d" ] || continue
            mount -t ext4 -o rw "$d" /tmp/otis_mnt >/dev/null 2>&1 || \
                mount -o rw "$d" /tmp/otis_mnt >/dev/null 2>&1
            if [ -f /tmp/otis_mnt/system/build.prop ]; then
                S=/tmp/otis_mnt/system ; MNT=/tmp/otis_mnt ; break
            fi
            if [ -f /tmp/otis_mnt/build.prop ]; then
                S=/tmp/otis_mnt ; MNT=/tmp/otis_mnt ; break
            fi
            umount /tmp/otis_mnt >/dev/null 2>&1
        done
    fi
fi

if [ -z "$S" ] || [ ! -f "$S/build.prop" ]; then
    LOG "FAIL: khong mount duoc /system (khong thay build.prop) - bo qua"
    [ -n "$MNT" ] && umount "$MNT" >/dev/null 2>&1
    exit 0
fi
LOG "SYSTEM = $S"

# ------------------------------------------------------------- ghi duoc chua
: > "$S/.otis_wtest" 2>/dev/null || {
    mount -o rw,remount / >/dev/null 2>&1
    mount -o rw,remount "$S" >/dev/null 2>&1
    mount -o rw,remount /system >/dev/null 2>&1
    mount -o rw,remount /system_root >/dev/null 2>&1
    : > "$S/.otis_wtest" 2>/dev/null
}
if [ -f "$S/.otis_wtest" ]; then
    rm -f "$S/.otis_wtest"
else
    LOG "FAIL: $S khong ghi duoc (remount that bai / erofs chi doc) - bo qua"
    [ -n "$MNT" ] && umount "$MNT" >/dev/null 2>&1
    exit 0
fi

setctx() {  # $1 file  $2 context  $3 mode
    chown 0:0 "$1" 2>/dev/null
    chmod "$3" "$1" 2>/dev/null
    chcon "$2" "$1" 2>/dev/null || true
}

BACKUPS=""

backup_once() {  # $1 file -> tao $1.otisbak neu chua co
    [ -f "$1" ] || return 0
    [ -f "$1.otisbak" ] && return 0
    cp -f "$1" "$1.otisbak" 2>/dev/null && BACKUPS="$BACKUPS $1"
}

rollback() {
    LOG "rollback..."
    rm -f "$S/lib64/libtime_anchor.so" 2>/dev/null
    for f in $BACKUPS; do
        [ -f "$f.otisbak" ] && cp -f "$f.otisbak" "$f" 2>/dev/null
    done
    LOG "rollback xong - ROM giu nguyen ban goc"
    [ -n "$MNT" ] && umount "$MNT" >/dev/null 2>&1
    exit 0
}

# ------------------------------------------------------------------- 1. lib
mkdir -p "$S/lib64" || rollback
cp -f "$SRC_LIB" "$S/lib64/libtime_anchor.so" || { LOG "FAIL: copy lib"; rollback; }
[ -s "$S/lib64/libtime_anchor.so" ] || { LOG "FAIL: lib rong"; rollback; }
setctx "$S/lib64/libtime_anchor.so" u:object_r:system_lib_file:s0 644
LOG "lib: $(wc -c < "$S/lib64/libtime_anchor.so") byte"

# ------------------------------------------------------------------ 2. conf
CONF="$S/etc/otis_anchor.conf"
mkdir -p "$S/etc" || rollback
if [ -s "$CONF" ]; then
    LOG "moc neo da co - giu nguyen ($(tr '\n' ' ' < "$CONF"))"
else
    NOW=$(date +%s)
    EPOCH=$((NOW - DAYS * 86400))
    BID=$(cat /proc/sys/kernel/random/boot_id 2>/dev/null | tr -d '\r\n')
    [ -n "$BID" ] || BID=$(cat /proc/sys/kernel/random/uuid 2>/dev/null | tr -d '\r\n')
    [ -n "$BID" ] || BID="11111111-2222-4333-8444-555555555555"
    printf '%s\n%s\n' "$EPOCH" "$BID" > "$CONF" || { LOG "FAIL: ghi conf"; rollback; }
    LOG "moc neo moi: $EPOCH ($DAYS ngay) / $BID"
fi
setctx "$CONF" u:object_r:system_file:s0 644

# ------------------------------------------------------- 3. script doi moc
cat > "$S/bin/otis_set_anchor" <<'OTIS_SET_ANCHOR'
#!/system/bin/sh
# Doi moc neo thoi gian.   sh otis_set_anchor <so_ngay> [boot_id]
DAYS="${1:-0}"
NEWID="$2"
if [ -d /system_root/system ]; then S=/system_root/system; else S=/system; fi
CONF="$S/etc/otis_anchor.conf"
mount -o rw,remount / 2>/dev/null
mount -o rw,remount "$S" 2>/dev/null
OLDID=""
[ -f "$CONF" ] && OLDID=$(sed -n '2p' "$CONF" 2>/dev/null | tr -d '\r\n')
[ -n "$NEWID" ] || NEWID="$OLDID"
[ -n "$NEWID" ] || NEWID=$(cat /proc/sys/kernel/random/uuid 2>/dev/null | tr -d '\r\n')
[ -n "$NEWID" ] || NEWID="11111111-2222-4333-8444-555555555555"
EPOCH=$(( $(date +%s) - DAYS * 86400 ))
printf '%s\n%s\n' "$EPOCH" "$NEWID" > "$CONF" || { echo "!! khong ghi duoc $CONF"; exit 1; }
chmod 644 "$CONF" 2>/dev/null
chown 0:0 "$CONF" 2>/dev/null
chcon u:object_r:system_file:s0 "$CONF" 2>/dev/null
echo "OK: epoch=$EPOCH ($DAYS ngay), boot_id=$NEWID - reboot de ap dung"
OTIS_SET_ANCHOR
setctx "$S/bin/otis_set_anchor" u:object_r:system_file:s0 755

# ------------------------------------------------- 4. nap lib vao zygote
PATCHED=0
FOUND=0
TMPRC=/tmp/otis_rc_new
for f in "$S"/etc/init/hw/init.zygote*.rc "$S"/etc/init/init.zygote*.rc; do
    [ -f "$f" ] || continue
    FOUND=$((FOUND + 1))
    if grep -q "libtime_anchor" "$f" 2>/dev/null; then
        LOG "da nap san: $f"
        PATCHED=$((PATCHED + 1))
        continue
    fi
    backup_once "$f"
    : > "$TMPRC" || { LOG "FAIL: khong tao duoc $TMPRC"; rollback; }
    ADDED=0
    while IFS= read -r line || [ -n "$line" ]; do
        printf '%s\n' "$line" >> "$TMPRC"
        case "$line" in
            "service zygote "*)
                printf '    environment LD_PRELOAD /system/lib64/libtime_anchor.so\n' >> "$TMPRC"
                ADDED=1
                ;;
        esac
    done < "$f"
    if [ "$ADDED" -eq 0 ]; then
        rm -f "$TMPRC"
        LOG "bo qua $f (khong co dong 'service zygote')"
        continue
    fi
    cat "$TMPRC" > "$f" || { rm -f "$TMPRC"; LOG "FAIL: ghi $f"; rollback; }
    rm -f "$TMPRC"
    setctx "$f" u:object_r:system_file:s0 644
    LOG "nap zygote: $f"
    PATCHED=$((PATCHED + 1))
done

if [ "$FOUND" -eq 0 ]; then
    LOG "FAIL: khong tim thay init.zygote*.rc - go bo de khong cai lib vo dung"
    rollback
fi
if [ "$PATCHED" -eq 0 ]; then
    LOG "FAIL: khong chen duoc dong nap lib vao rc nao"
    rollback
fi

# ------------------------------------------------------------- 5. kiem tra
OK=1
[ -s "$S/lib64/libtime_anchor.so" ] || OK=0
[ -s "$CONF" ] || OK=0
grep -q "libtime_anchor" "$S"/etc/init/hw/init.zygote*.rc 2>/dev/null || \
    grep -q "libtime_anchor" "$S"/etc/init/init.zygote*.rc 2>/dev/null || OK=0
if [ "$OK" -ne 1 ]; then
    LOG "FAIL: kiem tra sau khi ghi khong dat"
    rollback
fi

sync
[ -n "$MNT" ] && umount "$MNT" >/dev/null 2>&1
LOG "XONG: anchor da nam trong ROM ($PATCHED file rc). Reboot la co tac dung."
LOG "Moc: $(tr '\n' ' ' < "$CONF")"
exit 0
