# STATUS — OTIS-PC

## Ban hien tai: 2.4 (kernel anchor v4)

  Ngay      : 2026-12-08
  Commit truoc: fcb1011 (2.3)
  Trong tam dot nay: va not cho ho cua tang kernel (CLOCK_MONOTONIC_RAW),
                     sua mot ket luan SAI cua ban v3, them probe kiem chung.

## Da lam trong dot nay

1. kernel v4 - 6 diem va (truoc la 4):
   - timekeeping_init/wall_to_monotonic     (giu nguyen tu v3)
   - get_idle_time() x2 (cpu + cpuN)        (giu nguyen tu v3)
   - proc_do_uuid -> boot_id co dinh        (giu nguyen tu v3)
   - MOI: getrawmonotonic64  -> MONOTONIC_RAW qua syscall  + N ngay
   - MOI: update_vsyscall    -> base giay RAW trong vdso_data + N ngay
   Cave van o 0xffffff8008e0a200, stub cu giu nguyen offset (0x00/0x40/0x80),
   stub moi o 0xC0/0x100 -> anh v3 chi can va them 2 diem, khong lam lai.

2. Sua ket luan sai cua v3 ve /proc/[pid]/stat starttime:
   v3 ghi "starttime van la jiffies that, phai va rieng" -> SAI.
   Neo duoc dich trong timekeeping_init (truoc moi tien trinh), nen moi moc
   boottime sau do da cong N ngay. Va them la CONG HAI LAN.
   => v4 KHONG va starttime. Do lai bang probe de chung minh.

3. otis_clockprobe (native/clockprobe.c + binary arm64 static):
   in REALTIME/MONOTONIC/BOOTTIME/MONOTONIC_RAW (syscall + vDSO),
   /proc/uptime, btime, /proc/self/stat starttime + ket luan an/chua an.
   Logic doc auxv + tra symbol vDSO duoc kiem chung bang cach build cung
   ma nguon cho x86_64 va chay that.

4. Tool: kpatcher.py + kpatch3.py nhan dien 3 trang thai anh (orig / v3 partial /
   v4) va nang cap v3 -> v4. GUI: tab Kernel hien "DA VA v4" hoac
   "DA VA v3 (thieu MONOTONIC_RAW) - bam Va de nang len v4".

5. Tai lieu: README-VI.txt (muc 0B, 0C, 7, 9) + kpatch/HUONG-DAN-KERNEL-V4.txt
   (thay cho V3).

## Ket qua test (chay that, khong phai viet xong roi doan)

  test_v4.py (unicorn arm64), N = 1/3/7/30/90/365 ....... PASS het
  nhat quan RAW - MONOTONIC khong doi sau va ........... PASS
  va boot.img that: 327 byte doi, header/ramdisk/dtb yen . PASS
  va lai cung tham so .................................. 0 byte doi
  doi moc tren anh da va ............................... 33 byte doi
  nang cap v3 -> v4 .................................... 132 byte doi, giu boot_id
  gop vao ROM that 1.47 GB ............................. 8 s, 67 muc CRC nguyen
  GUI (wine + Xvfb): 7 tab, gop ROM that, va 4 ngay ..... PASS, doc lai dung v4
  probe: build x86_64 + chay that ...................... in dung het cac dong

## Da loai tru (dung thu lai, khong phai doan)

- starttime /proc/[pid]/stat: da chung minh la TU DONG dung theo neo, khong va.
- jiffies /proc/stat: da xu ly tu v3 (get_idle_time), khop uptime.
- CLOCK_MONOTONIC_RAW: da xu ly o v4 (2 diem).
- Play Integrity / TEE: phan cung, khong sua duoc.
- /proc/cpuinfo, /proc/meminfo: la so that cua S9, khop profile mac dinh.
- ROM A/B (payload.bin): chua ho tro, tool tu choi kem ly do.

## Chua test

- Chua flash tren S9 that (khong co may). Lan dau: va 3 ngay, flash,
  chay otis_clockprobe, doi chieu muc 7 trong HUONG-DAN-KERNEL-V4.txt.
