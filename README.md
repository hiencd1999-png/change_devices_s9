# OTIS-PC / OTIS-ALL-IN-ONE

Bộ tool PC (Windows) để đổi profile thiết bị Android qua ADB + vá kernel thời gian (time anchor), dùng cho Samsung Galaxy S9 (starlte).

## Chức năng

| Tab | Việc |
|---|---|
| Tổng quan | Trạng thái thiết bị, doctor, kiểm tra môi trường |
| Cài ROM | Gộp ROM + neo thời gian thành 1 zip, flash 1 lần |
| Đổi máy | Sinh profile (build.prop, SSAID, WifiInfo, model/brand/serial...) và áp lên máy |
| Sao lưu / Khôi phục | Backup nhiều app ra 1 file, restore trả lại toàn bộ |
| Cài app | Cài APK hàng loạt |
| Hàng loạt | Change ALL / Backup ALL / Restore ALL / Wipe ALL / Proxy cho nhiều máy |
| Kernel | Đọc trạng thái boot.img, vá neo thời gian (N ngày), tạo ZIP flash TWRP + ZIP khôi phục |

## Ba cách dùng

1. **Chỉ đổi profile máy**: chạy `OTIS-ALL-IN-ONE.exe` (hoặc `python run_gui.py`) → tab `Đổi máy`.
2. **Máy báo "đã chạy N ngày" ở mức kernel**: tab `Kernel` → chọn boot.img hoặc ROM .zip → nhập số ngày → Vá → ra ZIP flash TWRP.
3. **Gộp ROM + kernel, flash 1 lần**: tab `Cài ROM` → "Gộp ROM + neo thời gian" → ra `<ten-ROM>-FULL.zip`.

## Chạy từ source

```bat
pip install -r requirements.txt   :: nếu có, không thì chỉ cần Python 3.10+
python run_gui.py                 :: mở GUI
python -m otispc.cli doctor       :: CLI kiểm tra môi trường
python -m otispc.cli change --dry-run
```

Build lại exe:

```bat
pyinstaller OTIS-PC.spec
```

## Cấu trúc

```
otispc/          # 12 module Python: util, adb, profiles, changer, backup, apks, batch, rommerge, kpatcher, cli, gui
native/          # anchor.c (hook arm64), probe.c, test C, build.sh, libtime_anchor.so
scripts/         # apply_profile.sh, time_anchor.sh (đẩy xuống máy)
rom/             # payload chèn vào updater-script + installer recovery
rom-uninstall/   # gỡ sạch
kpatch/          # kpatch3.py + test_v3.py (vá kernel ARM64)
data/            # models.json, carriers.json, rom_markers.json
bin/             # adb.exe + DLL
```

## Cảnh báo

- **Không bật cả 2 tầng neo cùng lúc.** Đang có `libtime_anchor.so` thì tắt trước:
  TWRP → Terminal → `sh /system/bin/otis_set_anchor 0` → reboot.
  Không tắt là cộng dồn (3 ngày kernel + 3 ngày lib = 6 ngày, và /proc lệch).
- Play Integrity / TEE vẫn fail khi bootloader mở — không liên quan bản vá.
- Chưa test trên S9 thật trong quá trình phát triển. Lần đầu flash 1 bản, boot rồi kiểm:
  ```bat
  adb shell cat /proc/uptime
  adb shell "cat /proc/stat | grep -E '^cpu |^btime'"
  adb shell cat /proc/sys/kernel/random/boot_id
  ```
- Có `OTIS-KERNEL-RESTORE.zip` để về kernel gốc.

## Giấy phép

Dùng nội bộ. Không kèm bảo hành — flash là tự chịu rủi ro brick.
