#!/system/bin/sh
# Doi moc neo thoi gian da cai trong ROM.
#
#   sh otis_set_anchor <so_ngay> [boot_id]    -> may bao "da chay <so_ngay> ngay"
#   sh otis_set_anchor off                    -> tat neo (ve gia tri that)
#   sh otis_set_anchor                        -> xem moc hien tai
#
# Vi du:  sh otis_set_anchor 7
#
# Chay trong TWRP (khuyen dung) hoac bang root khi da remount /system rw.
# Sau khi doi phai reboot thi zygote moi doc moc moi.

ARG="$1"
NEWID="$2"

if [ -d /system_root/system ]; then S=/system_root/system; else S=/system; fi
CONF="$S/etc/otis_anchor.conf"

mount -o rw,remount / 2>/dev/null
mount -o rw,remount "$S" 2>/dev/null
mount -o rw,remount /system 2>/dev/null

OLDID=""
if [ -f "$CONF" ]; then
    OLDID=$(sed -n '2p' "$CONF" 2>/dev/null | tr -d '\r\n')
fi
[ -n "$NEWID" ] || NEWID="$OLDID"
[ -n "$NEWID" ] || NEWID=$(cat /proc/sys/kernel/random/uuid 2>/dev/null | tr -d '\r\n')
[ -n "$NEWID" ] || NEWID="11111111-2222-4333-8444-555555555555"

if [ -z "$ARG" ]; then
    echo "moc hien tai ($CONF):"
    if [ -f "$CONF" ]; then
        sed -n '1p;2p' "$CONF"
    else
        echo "  (chua co)"
    fi
    echo ""
    echo "doi:  sh otis_set_anchor <so_ngay>     |     tat:  sh otis_set_anchor off"
    exit 0
fi

case "$ARG" in
    off|OFF|0) SECS=0 ;;
    *[!0-9]*) echo "!! so ngay khong hop le: $ARG"; exit 1 ;;
    *) SECS=$((ARG * 86400)) ;;
esac
[ "$SECS" -gt $((400 * 86400)) ] && SECS=$((400 * 86400))

printf 'R%s\n%s\n' "$SECS" "$NEWID" > "$CONF" || { echo "!! khong ghi duoc $CONF"; exit 1; }
chmod 644 "$CONF" 2>/dev/null
chown 0:0 "$CONF" 2>/dev/null
chcon u:object_r:system_file:s0 "$CONF" 2>/dev/null

if [ "$SECS" -eq 0 ]; then
    echo "OK: da TAT neo -> may bao uptime that"
else
    echo "OK: $CONF"
    echo "    may se bao da chay $((SECS / 86400)) ngay"
fi
echo "    boot_id = $NEWID"
echo "    reboot de ap dung"
