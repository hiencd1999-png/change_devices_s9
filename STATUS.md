# OTIS-PC / OTIS-ALL-IN-ONE — trạng thái

## Bản hiện tại: 2.3 (2026-12-08)

- Đóng gói **1 file**: `dist/OTIS-ALL-IN-ONE.exe` (PyInstaller onefile, ~15 MB).
  Double-click là chạy GUI, không cần Python, không cần copy adb.
- Thêm **tab thứ 7: "Kernel (vá boot)"** — bọc `kpatch3` thành module `otispc/kpatcher.py`.
  - Đọc trạng thái ảnh (gốc / đã vá / không khớp) bằng cách giải lại stub trong cave.
  - Đọc được `days` + `boot_id` từ ảnh đã vá (giải mã movz/movk).
  - Vá / đổi mốc → ghi `.img`; tạo ZIP flash TWRP; lưu boot gốc + ZIP khôi phục.
  - Nhận nguồn là `boot.img` hoặc ROM `.zip` (tự lấy boot.img bên trong).
- Sửa lỗi onefile: `util.data_dir` / `script_path` / `anchor.py` / `find_adb` giờ tìm
  resource trong `_MEIPASS`; `data\rom` vẫn nằm cạnh exe để người dùng thả ROM.
- Sửa crash in ấn: `kpatcher` dùng `_say()` thay `print()` (Windows cp1252 + noconsole).

## Đã kiểm (chạy thật, không đoán)

- `kpatcher.inspect_file` trên `OTIS-KERNEL-ANCHOR-3d.img` → patched, 3 ngày,
  boot_id 3f2a8c1e-…, 31.641.616 byte.
- `build_image` từ ROM `Pchanger.zip` → 5 ngày, 193 byte đổi, header/tail giữ nguyên.
- `build_image` trên ảnh đã vá 3d → 7 ngày: chỉ 25 byte đổi, boot_id giữ nguyên.
- GUI selftest (wine + Xvfb, bản frozen trong zip): 7 tab, preview 22 dòng, dry-run OK,
  tab Kernel đọc + vá ra `out\kernel\…-ANCHOR-4d.img`, `inspect` lại = 4 ngày.
- `--cli doctor` từ exe: adb lấy từ `_MEIPASS`, catalog 3 model / 9 quốc gia.

## Chưa kiểm

- Chưa flash trên S9 thật (không có máy).
- Play Integrity / TEE vẫn fail khi bootloader mở — không liên quan bản vá.
- CLOCK_MONOTONIC_RAW vẫn là cycles thật; `/proc/[pid]/stat` starttime vẫn jiffies thật.

## Đã loại trừ (đừng làm lại)

- `environment LD_PRELOAD` trong init rc → init của ROM này chỉ nhận `setenv`.
- Mốc neo tuyệt đối (epoch lúc flash) → TWRP sai giờ là mất tác dụng; dùng `R<giây>`.
- Vá syscall clock_gettime đơn thuần → bionic đi qua vDSO, không fallback; phải dịch
  `wall_to_monotonic` trong `timekeeping_init`.

## 2.3 — GỘP ROM + KERNEL TRONG 1 NÚT (2026-12-08)

- `rommerge.merge_kernel()` + `rommerge.kernel_plan()`: thay đúng mục `boot.img`
  trong ROM bằng ảnh đã vá kernel v3 → 1 file zip, flash 1 lần.
  - Không đụng system image, không chèn script, không sửa updater-script.
  - Từ chối khi: thiếu boot.img / ROM không ghi boot.img / A-B payload.bin /
    ROM đã gộp lớp lib / kernel không khớp địa chỉ.
  - Verify: CRC từng mục còn lại == bản gốc, boot.img cùng kích thước,
    read_params trả đúng days + boot_id.
- CLI: `rom-merge --mode kernel|lib` (mặc định kernel), `--boot-id`, tên ra `-FULL.zip`.
- GUI tab [Cài ROM]: radio Kernel / Lớp lib + nút "Gộp + Cài luôn (1 click)".
- BAT: `GOP-VA-CAI-1CLICK.bat` (gộp + cài), `GOP-ROM-1-NUT.bat` (chỉ gộp, đã đổi sang -FULL).

### Đã test thật
- ROM thật `Pchanger.zip` (1.466.233.051 byte): gộp 5s, ra 1.466.233.449 byte.
  boot.img: 195 byte đổi / 31.641.616 byte, header + ramdisk + dtb giống từng byte;
  67 mục còn lại CRC y nguyên; thêm 1 mục `OTIS-KERNEL-INFO.txt`.
- GUI selftest (exe frozen, wine+Xvfb, ROM giả 11.5 MB): 7 tab,
  `merge-kernel ok days=4 entries=6`, lib mode vẫn chạy.
- Exe frozen chạy từ thư mục trắng: `--cli rom-merge --days 7` → verify OK 7 ngày.
- Kernel zip riêng tạo lại từ chính boot.img của ROM: 195 byte diff (đúng bản v3).

### Chưa test / giới hạn (không đổi)
- Chưa flash trên S9 thật.
- Nếu gói ngoài (HChanger) khoá SHA256 của Pchanger.zip → flash thẳng file -FULL.zip trong TWRP.
- Không được bật cả 2 tầng (kernel + lib) → tắt `otis_set_anchor 0` trước khi flash kernel.
