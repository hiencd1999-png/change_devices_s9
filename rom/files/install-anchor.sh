#!/sbin/sh
# OTIS time anchor - phan loi chung cho ca 2 duong cai:
#   - gop thang vao ROM (update-binary cua ROM goi truoc khi umount /system)
#   - goi flash rieng (OTIS-ROM-ANCHOR.zip)
#
# Cach goi:
#   sh install-anchor.sh <SYSTEM_DIR> <SO_NGAY>      # duong gop ROM: SYSTEM da mount
#   sh install-anchor.sh <SO_NGAY>                   # duong flash rieng: tu tim SYSTEM
#
# Nguyen tac: KHONG BAO GIO lam hong ROM.
#   - loi bat ky buoc nao -> khoi phuc nguyen trang
#   - luon exit 0 de ROM van flash tiep va van boot duoc
#   - flash lai lan 2 -> giu nguyen moc neo cu, khong reset

DAYS_DEFAULT=3

LOG() { echo "[OTIS] $*"; }

# ---------------------------------------------------- tham so + tim SYSTEM
ARG1="$1"
ARG2="$2"

S=""
if [ -n "$ARG1" ] && [ -d "$ARG1" ] && [ -f "$ARG1/build.prop" ]; then
    S="$ARG1"
    DAYS="$ARG2"
else
    DAYS="$ARG1"
fi
[ -n "$DAYS" ] || DAYS="$DAYS_DEFAULT"
case "$DAYS" in
    ''|*[!0-9]*) DAYS=$DAYS_DEFAULT ;;
esac
[ "$DAYS" -gt 400 ] && DAYS=400
[ "$DAYS" -lt 1 ] && DAYS=1

MNT=""

if [ -z "$S" ]; then
    if [ -n "$OTIS_FAKE_ROOT" ]; then
        S="$OTIS_FAKE_ROOT/system"
        [ -d "$S" ] || S="$OTIS_FAKE_ROOT"
    elif [ -f /system_root/system/build.prop ]; then
        S=/system_root/system
    elif [ -f /system/build.prop ]; then
        S=/system
    else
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
    LOG "FAIL: khong tim thay /system (khong co build.prop) - bo qua"
    [ -n "$MNT" ] && umount "$MNT" >/dev/null 2>&1
    exit 0
fi
LOG "SYSTEM = $S"

# --------------------------------------------------------- nguon lib + tool
HERE=$(dirname "$0")
SRC_LIB=""
for c in "$OTIS_LIB" "$HERE/libtime_anchor.so" /tmp/otis_lib.so; do
    [ -n "$c" ] || continue
    [ -s "$c" ] && SRC_LIB="$c" && break
done
if [ -z "$SRC_LIB" ]; then
    LOG "FAIL: khong thay libtime_anchor.so - bo qua, ROM van boot binh thuong"
    [ -n "$MNT" ] && umount "$MNT" >/dev/null 2>&1
    exit 0
fi

SRC_SET=""
for c in "$HERE/set_anchor.sh" /tmp/otis_set_anchor.sh; do
    [ -n "$c" ] || continue
    [ -s "$c" ] && SRC_SET="$c" && break
done

# ------------------------------------------------------------- ghi duoc chua
: > "$S/.otis_wtest" 2>/dev/null || {
    mount -o rw,remount / >/dev/null 2>&1
    mount -o rw,remount "$S" >/dev/null 2>&1
    mount -o rw,remount /system >/dev/null 2>&1
    mount -o rw,remount /system_root >/dev/null 2>&1
    : > "$S/.otis_wtest" 2>/dev/null
}
if [ ! -f "$S/.otis_wtest" ]; then
    LOG "FAIL: $S khong ghi duoc - bo qua"
    [ -n "$MNT" ] && umount "$MNT" >/dev/null 2>&1
    exit 0
fi
rm -f "$S/.otis_wtest"

setctx() {  # $1 file  $2 context  $3 mode
    chown 0:0 "$1" 2>/dev/null
    chmod "$3" "$1" 2>/dev/null
    chcon "$2" "$1" 2>/dev/null || true
}

BACKUPS=""

backup_once() {  # tao $1.otisbak neu chua co
    [ -f "$1" ] || return 0
    [ -f "$1.otisbak" ] && return 0
    cp -f "$1" "$1.otisbak" 2>/dev/null && BACKUPS="$BACKUPS $1"
}

rollback() {
    LOG "rollback..."
    rm -f "$S/lib64/libtime_anchor.so" 2>/dev/null
    rm -f "$S/etc/otis_anchor.conf" 2>/dev/null
    rm -f "$S/bin/otis_set_anchor" 2>/dev/null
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
# Dinh dang: dong 1 = "R<giay>"  (neo tuong doi: may luon bao da chay N giay)
#            dong 2 = boot_id    (giu nguyen qua cac lan reboot)
CONF="$S/etc/otis_anchor.conf"
mkdir -p "$S/etc" || rollback
if [ -s "$CONF" ]; then
    LOG "moc neo da co - giu nguyen ($(tr '\n' ' ' < "$CONF"))"
else
    SECS=$((DAYS * 86400))
    BID=$(cat /proc/sys/kernel/random/boot_id 2>/dev/null | tr -d '\r\n')
    [ -n "$BID" ] || BID=$(cat /proc/sys/kernel/random/uuid 2>/dev/null | tr -d '\r\n')
    [ -n "$BID" ] || BID="11111111-2222-4333-8444-555555555555"
    printf 'R%s\n%s\n' "$SECS" "$BID" > "$CONF" || { LOG "FAIL: ghi conf"; rollback; }
    LOG "moc neo moi: R$SECS ($DAYS ngay) / $BID"
fi
setctx "$CONF" u:object_r:system_file:s0 644

# ------------------------------------------------------- 3. tool doi moc
if [ -n "$SRC_SET" ]; then
    cp -f "$SRC_SET" "$S/bin/otis_set_anchor" || { LOG "FAIL: copy set_anchor"; rollback; }
    setctx "$S/bin/otis_set_anchor" u:object_r:system_file:s0 755
fi

# ------------------------------------------------- 4. nap lib vao zygote
# CHI zygote 64-bit (app_process64). Lib la arm64 -> khong duoc nap vao
# zygote_secondary (32-bit): linker 32-bit khong doc duoc ELF arm64.
PATCHED=0
FOUND=0
TMPRC=/tmp/otis_rc_new
for f in "$S"/etc/init/hw/init.zygote*.rc "$S"/etc/init/init.zygote*.rc; do
    [ -f "$f" ] || continue
    FOUND=$((FOUND + 1))
    if grep -q "libtime_anchor" "$f" 2>/dev/null; then
        LOG "da nap san: $(basename "$f")"
        PATCHED=$((PATCHED + 1))
        continue
    fi
    backup_once "$f"
    : > "$TMPRC" || { LOG "FAIL: khong tao duoc $TMPRC"; rollback; }
    ADDED=0
    while IFS= read -r line || [ -n "$line" ]; do
        case "$line" in
            *"setenv LD_PRELOAD "*)
                # da co LD_PRELOAD cua lib khac -> noi them, khong de len
                printf '%s:/system/lib64/libtime_anchor.so\n' "$line" >> "$TMPRC"
                ADDED=1
                continue
                ;;
            "service zygote "*app_process64*)
                printf '%s\n' "$line" >> "$TMPRC"
                # tu khoa dung cua init la "setenv", KHONG phai "environment"
                printf '    setenv LD_PRELOAD /system/lib64/libtime_anchor.so\n' >> "$TMPRC"
                ADDED=1
                continue
                ;;
        esac
        printf '%s\n' "$line" >> "$TMPRC"
    done < "$f"
    if [ "$ADDED" -eq 0 ]; then
        rm -f "$TMPRC"
        LOG "bo qua $(basename "$f") (khong co zygote 64-bit)"
        continue
    fi
    cat "$TMPRC" > "$f" || { rm -f "$TMPRC"; LOG "FAIL: ghi $f"; rollback; }
    rm -f "$TMPRC"
    setctx "$f" u:object_r:system_file:s0 644
    LOG "nap zygote: $(basename "$f")"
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
LOG "XONG: anchor nam trong ROM ($PATCHED file rc). Reboot la co tac dung."
LOG "Moc: $(tr '\n' ' ' < "$CONF")"
exit 0
