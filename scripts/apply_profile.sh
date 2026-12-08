#!/sbin/sh
# OTIS-PC - ap profile len may, chay trong TWRP qua: adb shell sh /tmp/otispc/apply_profile.sh <runid>
#
# Bien moi truong (dung khi test tren cay file gia):
#   OTISPC_SRC        thu muc bundle tren may        (mac dinh /tmp/otispc)
#   OTISPC_SYSROOT    diem mount SYSTEM              (mac dinh /system_root)
#   OTISPC_BLOCK      partition SYSTEM               (mac dinh /dev/block/.../SYSTEM)
#   OTISPC_BACKUP     thu muc backup                 (mac dinh /sdcard/OTISPC-backups/<runid>)
#   OTISPC_NO_MOUNT=1 bo qua mount (chi dung khi test)
#   OTISPC_SKIP_ROMCHECK=1 bo qua kiem tra ROM (chi dung khi test)
#
# Nguyen tac: KHONG bao gio ghi de ma khong backup. Loi bat ky -> rollback toan bo.

set -u

RUNID="${1:-manual}"
SRC="${OTISPC_SRC:-/tmp/otispc}"
SYSROOT="${OTISPC_SYSROOT:-/system_root}"
BLOCK="${OTISPC_BLOCK:-/dev/block/platform/11120000.ufs/by-name/SYSTEM}"
BACKUP="${OTISPC_BACKUP:-/sdcard/OTISPC-backups/$RUNID}"
NO_MOUNT="${OTISPC_NO_MOUNT:-0}"
SKIP_ROMCHECK="${OTISPC_SKIP_ROMCHECK:-0}"
LABEL="u:object_r:system_file:s0"

SYSTEM="$SYSROOT/system"
PROPMAP="$SRC/props.map"
PROPEXACT="$SRC/props.exact"
PROFILE="$SRC/PchangerExtra.properties"
UTILSRC="$SRC/utils"
RESTORE_LIST="$BACKUP/restore.list"

# vendor / odm / product la PARTITION RIENG tren S9, khong nam duoi
# /system_root/system. Ban truoc chi liet ke $SYSTEM/vendor/... nen vong lap
# [ -f ] || continue bo qua im lang -> ro.vendor.build.fingerprint van la ban
# that. Nay mount tung partition roi tro dung diem mount.
BYNAME_DIRS="/dev/block/bootdevice/by-name /dev/block/platform/11120000.ufs/by-name /dev/block/by-name"
VENDOR_DIR="$SYSROOT/vendor"
ODM_DIR="$SYSROOT/odm"
PRODUCT_DIR="$SYSTEM/product"

find_block() {
    for d in $BYNAME_DIRS; do
        if [ -e "$d/$1" ]; then printf '%s' "$d/$1"; return 0; fi
    done
    return 1
}

is_mounted() {
    awk -v m="$1" '$2==m {f=1} END{exit !f}' /proc/mounts 2>/dev/null
}

ensure_mount() {  # $1=tên partition  $2=điểm mount
    is_mounted "$2" && return 0
    blk=$(find_block "$1") || return 1
    mkdir -p "$2" 2>/dev/null || return 1
    mount -t ext4 -o rw "$blk" "$2" 2>/dev/null \
        || mount -o rw "$blk" "$2" 2>/dev/null || return 1
    echo "OTISPC_MOUNT:$1->$2"
    return 0
}

step() { echo "OTISPC_STEP:$*"; }
fail() { echo "OTISPC_FAIL:$*" >&2; exit 1; }

# ------------------------------------------------------------------ rollback
rollback() {
    echo "OTISPC_STEP:ROLLBACK"
    if [ -f "$RESTORE_LIST" ]; then
        while IFS='	' read -r saved dest; do
            [ -n "${saved:-}" ] || continue
            if [ "$saved" = "-" ]; then
                rm -rf "$dest" 2>/dev/null || true
            elif [ -d "$saved" ]; then
                rm -rf "$dest" 2>/dev/null || true
                cp -a "$saved" "$dest" 2>/dev/null || true
                chcon -R "$LABEL" "$dest" 2>/dev/null || true
            elif [ -f "$saved" ]; then
                cp -pf "$saved" "$dest" 2>/dev/null || true
                chcon "$LABEL" "$dest" 2>/dev/null || true
            fi
        done < "$RESTORE_LIST"
    fi
    sync 2>/dev/null || true
    echo "OTISPC_STEP:ROLLED_BACK backup=$BACKUP"
}
trap 'rc=$?; if [ "$rc" -ne 0 ]; then rollback; fi; exit $rc' EXIT HUP INT TERM

sha() { sha256sum "$1" 2>/dev/null | awk '{print $1}'; }

# ------------------------------------------------------------------- 1. mount
step MOUNT
if [ "$NO_MOUNT" != "1" ]; then
    [ -n "$(getprop ro.twrp.version 2>/dev/null)" ] || fail "Khong phai TWRP - hay vao recovery truoc"
    case "$(getprop ro.product.device 2>/dev/null)" in
        starlte|starltexx) ;;
        *) fail "Chi ho tro Galaxy S9 Exynos (starlte)" ;;
    esac
    [ -b "$BLOCK" ] || fail "Khong thay partition SYSTEM: $BLOCK"
    mkdir -p "$SYSROOT" || fail "Khong tao duoc $SYSROOT"
    if awk '$2=="/system_root"{f=1} END{exit !f}' /proc/mounts 2>/dev/null; then
        mount -o remount,rw "$SYSROOT" || fail "Khong remount rw duoc SYSTEM"
    else
        mount -t ext4 -o rw "$BLOCK" "$SYSROOT" || fail "Khong mount duoc SYSTEM"
    fi
fi
[ -f "$SYSTEM/build.prop" ] || fail "Thieu $SYSTEM/build.prop - SYSTEM chua mount?"

# Mount them vendor / odm (partition rieng). Khong co -> canh bao ro, khong im lang.
if [ "$NO_MOUNT" != "1" ]; then
    ensure_mount VENDOR "$VENDOR_DIR" || echo "OTISPC_WARN:khong mount duoc VENDOR - ro.vendor.build.* se giu ban that"
    ensure_mount ODM "$ODM_DIR" || echo "OTISPC_WARN:khong mount duoc ODM - ro.odm.build.* se giu ban that"
fi

# Danh sach file build.prop co that tren may (bo qua file khong ton tai nhung
# phai canh bao, de khong "tuong da va 5 file" khi chi va duoc 1).
PROP_FILES=""
for cand in "$SYSTEM/build.prop" "$VENDOR_DIR/build.prop" \
            "$PRODUCT_DIR/etc/build.prop" "$ODM_DIR/etc/build.prop" \
            "$SYSTEM/system_ext/etc/build.prop"; do
    if [ -f "$cand" ]; then
        PROP_FILES="$PROP_FILES $cand"
    else
        echo "OTISPC_WARN:khong thay $cand (partition khong co hoac chua mount) - bo qua"
    fi
done
[ -n "$PROP_FILES" ] || fail "Khong thay file build.prop nao de va"
echo "OTISPC_PROPFILES:$PROP_FILES"

# ------------------------------------------------------------- 2. kiem tra ROM
step ROMCHECK
if [ "$SKIP_ROMCHECK" != "1" ]; then
    grep -q '^ro.build.version.sdk=32$' "$SYSTEM/build.prop" \
        || fail "ROM khong phai Android 12L API 32 - chay tool 1 (cai ROM) truoc"
    [ -f "$SYSTEM/lib64/libpchanger_rt.so" ] \
        || fail "Chua cai ROM ROM (thieu libpchanger_rt.so) - chay tool 1 truoc"
    [ -f "$SYSTEM/framework/framework.jar" ] || fail "Thieu framework.jar"
    # Khoa SoC: profile chi dung cho S9 Exynos 9810 (starlte). Khai model khac
    # SoC = tang Java noi lech tang native (uname/syscall/attestation doc that).
    # /proc/cpuinfo tren S9 that ghi "Hardware : Samsung Exynos 9810" (co dau cach),
    # khong phai "exynos9810" -> grep chuoi lien se chan oan. Chi can khop '9810'
    # la du (S9/S9+/Note9 deu 9810; S8 la 8895).
    CPUINFO="${OTISPC_CPUINFO:-/proc/cpuinfo}"
    SOC_OK=0
    if [ -r "$CPUINFO" ] && grep -qi '9810' "$CPUINFO"; then
        SOC_OK=1
    fi
    if [ "$SOC_OK" != "1" ]; then
        # fallback: TWRP van con getprop, doc board platmform
        for p in ro.board.platform ro.product.board ro.hardware ro.boot.hardware; do
            v=$(getprop "$p" 2>/dev/null)
            case "$v" in
                *9810*|*universal9810*) SOC_OK=1 ;;
            esac
        done
    fi
    if [ "$SOC_OK" != "1" ]; then
        if [ -r "$CPUINFO" ]; then
            fail "CPU khong phai Exynos 9810 ($CPUINFO) - profile nay chi dung cho S9 Exynos"
        else
            echo "OTISPC_WARN:khong doc duoc $CPUINFO va getprop khong tra board 9810 - bo qua kiem tra SoC"
        fi
    fi
fi
[ -f "$PROPMAP" ] || fail "Bundle thieu props.map"
[ -f "$PROFILE" ] || fail "Bundle thieu PchangerExtra.properties"
[ -d "$UTILSRC" ] || fail "Bundle thieu thu muc utils/"

# ------------------------------------------------------------------ 3. backup
step BACKUP
mkdir -p "$BACKUP/props" "$BACKUP/utils" "$BACKUP/etc" || fail "Khong tao duoc thu muc backup: $BACKUP"
: > "$RESTORE_LIST" || fail "Khong ghi duoc restore.list"

for f in $PROP_FILES; do
    if [ ! -f "$f" ]; then
        echo "OTISPC_WARN:bo qua backup $f (khong ton tai)"
        continue
    fi
    rel=$(printf '%s' "${f#$SYSROOT/}" | tr '/' '_')
    safe=$(echo "$rel" | tr '/' '_')
    cp -p "$f" "$BACKUP/props/$safe" || fail "Backup that bai: $rel"
    printf '%s\t%s\n' "$BACKUP/props/$safe" "$f" >> "$RESTORE_LIST"
done

if [ -d "$SYSTEM/Utils" ]; then
    cp -a "$SYSTEM/Utils" "$BACKUP/utils/Utils" || fail "Backup /system/Utils that bai"
    printf '%s\t%s\n' "$BACKUP/utils/Utils" "$SYSTEM/Utils" >> "$RESTORE_LIST"
else
    printf '%s\t%s\n' "-" "$SYSTEM/Utils" >> "$RESTORE_LIST"
fi

for f in "$SYSTEM/Utils/PchangerExtra.properties" "$SYSTEM/etc/PchangerExtra.properties"; do
    [ -f "$f" ] || continue
    safe=$(echo "${f#$SYSTEM/}" | tr '/' '_')
    cp -p "$f" "$BACKUP/etc/$safe" || fail "Backup that bai: $f"
    printf '%s\t%s\n' "$BACKUP/etc/$safe" "$f" >> "$RESTORE_LIST"
done
step BACKUP_DONE

# ------------------------------------------------------- 4. va build.prop
# Voi moi dong dang KEY=VALUE: neu KEY ket thuc bang mot suffix trong props.map
# (hoac trung nguyen khoa trong props.exact) thi thay VALUE, giu nguyen thu tu dong.
patch_prop() {
    pf="$1"
    tmp="$pf.otispc.new"
    changed=0
    : > "$tmp" || fail "Khong tao duoc $tmp"
    while IFS= read -r line || [ -n "$line" ]; do
        case "$line" in
            ''|'#'*) printf '%s\n' "$line" >> "$tmp"; continue ;;
        esac
        # bo CR neu file dinh CRLF
        line=$(printf '%s' "$line" | tr -d '\r')
        key="${line%%=*}"
        newval=""
        exact_hit=$(awk -v k="$key" -F= '$1==k {sub(/^[^=]*=/,""); print; exit}' "$PROPEXACT")
        if [ -n "$exact_hit" ]; then
            newval="$exact_hit"
        else
            newval=$(awk -v k="$key" -F= '
                { sfx=$1; if (sfx=="") next;
                  if (length(k) > length(sfx)) {
                      if (substr(k, length(k)-length(sfx)+1) == sfx) {
                          sub(/^[^=]*=/,""); print; exit
                      }
                  }
                }' "$PROPMAP")
        fi
        if [ -n "$newval" ]; then
            printf '%s=%s\n' "$key" "$newval" >> "$tmp"
            changed=$((changed + 1))
        else
            printf '%s\n' "$line" >> "$tmp"
        fi
    done < "$pf"
    [ -s "$tmp" ] || fail "Patch rong: $pf"
    # ghi de tai cho -> giu inode, quyen, SELinux label
    cat "$tmp" > "$pf" || fail "Khong ghi duoc $pf"
    rm -f "$tmp"
    echo "OTISPC_PROP:$pf:$changed"
}

step PROP_PATCH
for f in $PROP_FILES; do
    if [ ! -f "$f" ]; then
        echo "OTISPC_WARN:bo qua va $f (khong ton tai)"
        continue
    fi
    patch_prop "$f"
done

# props.exact co the chua khoa CHUA TON TAI trong build.prop cua ROM
# (vd ro.system.build.fingerprint). patch_prop chi thay dong da co, nen phai
# append rieng - neu khong, khoa do se khong bao gio duoc dat.
step PROP_EXACT_APPEND
ADDED=0
while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in ''|'#'*) continue ;; esac
    k="${line%%=*}"
    v="${line#*=}"
    [ -n "$k" ] || continue
    found=0
    for f in $PROP_FILES; do
        [ -f "$f" ] || continue
        if grep -q "^${k}=" "$f" 2>/dev/null; then found=1; break; fi
    done
    [ "$found" = "1" ] && continue
    case "$k" in
        ro.vendor.*) tgt="$VENDOR_DIR/build.prop" ;;
        ro.odm.*)    tgt="$ODM_DIR/etc/build.prop" ;;
        *)           tgt="$SYSTEM/build.prop" ;;
    esac
    [ -f "$tgt" ] || tgt="$SYSTEM/build.prop"
    printf '%s=%s\n' "$k" "$v" >> "$tgt" || fail "Khong them duoc $k vao $tgt"
    ADDED=$((ADDED + 1))
done < "$PROPEXACT"
echo "OTISPC_EXACT_ADDED:$ADDED"
# hook CHI dung khi test rollback: dat OTISPC_TEST_FAIL_AT=PROP_PATCH de gia lap loi
if [ "${OTISPC_TEST_FAIL_AT:-}" = "PROP_PATCH" ]; then fail "TEST gia lap loi sau PROP_PATCH"; fi

# ---------------------------------------------------- 5. ghi /system/Utils/*
step UTILS_WRITE
mkdir -p "$SYSTEM/Utils" || fail "Khong tao duoc /system/Utils"
COUNT=0
for f in "$UTILSRC"/*; do
    [ -f "$f" ] || continue
    name=$(basename "$f")
    # khong co newline cuoi dong: ROM doc raw
    printf '%s' "$(cat "$f")" > "$SYSTEM/Utils/$name" || fail "Ghi that bai: $name"
    chown 0:0 "$SYSTEM/Utils/$name" 2>/dev/null || true
    chmod 0644 "$SYSTEM/Utils/$name" 2>/dev/null || true
    chcon "$LABEL" "$SYSTEM/Utils/$name" 2>/dev/null || true
    COUNT=$((COUNT + 1))
done
chown 0:0 "$SYSTEM/Utils" 2>/dev/null || true
chmod 0755 "$SYSTEM/Utils" 2>/dev/null || true
chcon "$LABEL" "$SYSTEM/Utils" 2>/dev/null || true
echo "OTISPC_UTILS:$COUNT"

# ------------------------------------------- 6. PchangerExtra.properties (2 noi)
step PROFILE_WRITE
EXPECT=$(sha "$PROFILE")
[ -n "$EXPECT" ] || fail "Khong tinh duoc sha256 cua profile"
for dest in "$SYSTEM/Utils/PchangerExtra.properties" "$SYSTEM/etc/PchangerExtra.properties"; do
    d=$(dirname "$dest")
    mkdir -p "$d" || fail "Khong tao duoc $d"
    cp -f "$PROFILE" "$dest.new" || fail "Khong ghi duoc $dest"
    chown 0:0 "$dest.new" 2>/dev/null || true
    chmod 0644 "$dest.new" 2>/dev/null || true
    chcon "$LABEL" "$dest.new" 2>/dev/null || true
    GOT=$(sha "$dest.new")
    [ "$GOT" = "$EXPECT" ] || fail "Checksum sai khi ghi $dest"
    mv -f "$dest.new" "$dest" || fail "Khong doi ten duoc $dest"
    [ "$(sha "$dest")" = "$EXPECT" ] || fail "Doc lai sai checksum: $dest"
done
step PROFILE_DONE

# ------------------------------------- 7. reset SSAID / runtime permissions
# SSAID (ANDROID_ID) nam trong /data/system/users/<u>/settings_ssaid.xml.
# Xoa file -> Android sinh lai o lan boot sau. Backup truoc, rollback duoc.
step DATA_RESET
RESET_SSAID="${OTISPC_RESET_SSAID:-1}"
RESET_PERMS="${OTISPC_RESET_PERMS:-1}"
DATA="${OTISPC_DATA:-/data}"

if [ "$RESET_SSAID" = "1" ] || [ "$RESET_PERMS" = "1" ]; then
    if [ ! -d "$DATA/system/users" ]; then
        mount "$DATA" >/dev/null 2>&1 || true
    fi
    if [ ! -d "$DATA/system/users" ]; then
        echo "OTISPC_WARN:khong mount/doc duoc /data - bo qua reset SSAID (may chua decrypt?)"
    else
        mkdir -p "$BACKUP/data" || fail "Khong tao duoc $BACKUP/data"
        SS_N=0
        PERM_N=0
        if [ "$RESET_SSAID" = "1" ]; then
            for f in "$DATA"/system/users/*/settings_ssaid.xml \
                     "$DATA"/system/users/*/settings_ssaid.xml.bak; do
                [ -f "$f" ] || continue
                safe=$(echo "${f#$DATA/}" | tr '/' '_')
                cp -p "$f" "$BACKUP/data/$safe" || fail "Backup that bai: $f"
                printf '%s\t%s\n' "$BACKUP/data/$safe" "$f" >> "$RESTORE_LIST"
                rm -f "$f" || fail "Khong xoa duoc $f"
                SS_N=$((SS_N + 1))
            done
        fi
        if [ "$RESET_PERMS" = "1" ]; then
            for f in "$DATA"/system/users/*/runtime-permissions.xml \
                     "$DATA"/system/users/*/runtime-permissions.xml.bak; do
                [ -f "$f" ] || continue
                safe=$(echo "${f#$DATA/}" | tr '/' '_')
                cp -p "$f" "$BACKUP/data/$safe" || fail "Backup that bai: $f"
                printf '%s\t%s\n' "$BACKUP/data/$safe" "$f" >> "$RESTORE_LIST"
                rm -f "$f" || fail "Khong xoa duoc $f"
                PERM_N=$((PERM_N + 1))
            done
        fi
        echo "OTISPC_DATA:ssaid_xoa=$SS_N runtime_perms_xoa=$PERM_N"
        if [ "$RESET_SSAID" = "1" ] && [ "$SS_N" -eq 0 ]; then
            echo "OTISPC_WARN:khong thay settings_ssaid.xml - SSAID se khong doi"
        fi
    fi
fi
step DATA_RESET_DONE
if [ "${OTISPC_TEST_FAIL_AT:-}" = "DATA_RESET" ]; then fail "TEST gia lap loi sau DATA_RESET"; fi

sync 2>/dev/null || true
trap - EXIT HUP INT TERM
echo "OTISPC_OK"
exit 0
