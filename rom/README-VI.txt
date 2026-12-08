OTIS ROM ANCHOR  -  neo moc thoi gian o tang ROM
================================================
Flash 1 lan, moi tien trinh trong may (ke ca app) deu thay "may da chay N ngay"
theo moc ban khai. Khong can root, khong can Magisk, khong can mount /proc,
khong can cai app nao them.


1. NO LAM GI
------------
Sau khi flash, trong ROM co:

  /system/lib64/libtime_anchor.so     thu vien hook (arm64, khong phu thuoc libc)
  /system/etc/otis_anchor.conf        moc neo (dong 1: R<giay>, dong 2: boot_id)
  /system/bin/otis_set_anchor         script doi moc
  /system/etc/init/hw/init.zygote*.rc  them 1 dong setenv LD_PRELOAD
                                       (backup goc: *.otisbak)

Tu dong nap vao zygote => moi app deu huong. Hook 4 duong:

  clock_gettime()   -> CLOCK_MONOTONIC / BOOTTIME / MONOTONIC_RAW
  open()            -> /proc/uptime, /proc/stat, /proc/sys/kernel/random/boot_id
  openat()          -> nhu tren
  fopen()/fopen64() -> nhu tren

Noi dung /proc duoc sinh bang memfd (file vo danh trong bo nho), nen:
  - khong dung file gia tren dia -> khong lo duong dan la
  - khong can quyen ghi /proc, khong can SELinux policy rieng
  - /proc/uptime va clock_gettime luon KHOP nhau (cung mot moc)
  - /proc/stat: btime = moc neo, jiffies cua dong cpu duoc cong them tuong ung
  - /proc/sys/kernel/random/boot_id: tra dung boot_id trong file moc
  - CLOCK_REALTIME giu nguyen (gio he thong khong bi lech)


2. CAI
------
  1) Chep OTIS-ROM-ANCHOR.zip vao may / the nho
  2) Vao TWRP -> Install -> chon zip -> Swipe to confirm
  3) Reboot -> System

Mac dinh: R259200 = may luon bao "da chay 3 ngay" (khong phu thuoc dong ho
luc flash - TWRP sai gio van dung).

Muon dat moc khac ngay tu dau: mo file zip, sua/them files/otis_anchor.conf
truoc khi flash:
     dong 1: R<giay>            (vi du R604800 = 7 ngay)
             hoac <epoch>       (vi du 1765000000 - kieu cu, van doc duoc)
     dong 2: <boot_id uuid>     (vi du 11111111-2222-4333-8444-555555555555)
Khong co file do thi installer tu sinh moc 3 ngay + uuid ngau nhien.


3. DOI MOC SAU KHI DA CAI
-------------------------
Trong TWRP -> Advanced -> Terminal:

    sh /system/bin/otis_set_anchor 7

  -> tu gio may bao da chay ~7 ngay (R604800).
     Tat han:  sh /system/bin/otis_set_anchor off
     Xem moc:  sh /system/bin/otis_set_anchor
  -> giu nguyen boot_id cu. Muon doi boot_id:
         sh /system/bin/otis_set_anchor 7 11111111-2222-4333-8444-555555555555

Sau khi doi phai REBOOT thi zygote moi doc moc moi.

Luu y: moc la moc CO DINH. Sau 10 ngay that, may se bao "17 ngay" (7 + 10).
Muon dung yen o con so cu thi dinh ky chay lai script.


4. KIEM CHUNG (khong tin loi noi)
---------------------------------
    adb shell cat /system/etc/otis_anchor.conf

    adb shell cat /proc/uptime
    adb shell cat /proc/stat | grep btime
    adb shell cat /proc/sys/kernel/random/boot_id

    adb shell "cat /proc/\$(pidof zygote64)/maps | grep time_anchor"
       -> phai thay dong co libtime_anchor.so (chung to da nap vao zygote)

    adb shell "cat /proc/\$(pidof com.android.systemui)/maps | grep time_anchor"
       -> tien trinh app cung phai co

So sanh: /proc/uptime phai ~= (now - btime) va ~= so ngay da khai. Neu /proc/uptime dung nhung
SystemClock (app) lai that -> lib chua duoc nap (xem muc 6).


5. GO
-----
Flash OTIS-UNINSTALL-ANCHOR.zip trong TWRP.
 - khoi phuc init.zygote*.rc tu *.otisbak (byte-for-byte)
 - xoa lib, file moc, script
Reboot la het tac dung, khong de lai dau vet.


6. NEU KHONG CO TAC DUNG
------------------------
Kiem tra lan luot:

 a) Da reboot chua? zygote chi doc LD_PRELOAD luc khoi dong.
 b) grep maps nhu muc 4. Khong thay lib ->
    - ROM khong co /system/etc/init/hw/init.zygote*.rc ?
      (installer se bao loi va huy, khong cai lib)
    - Xem lai file rc: phai co dong
        setenv LD_PRELOAD /system/lib64/libtime_anchor.so
      nam ngay sau "service zygote ...".
 c) Thay lib trong maps nhung app van bao gio that:
    app la 32-bit (zygote_secondary) -> goi nay khong co lib 32-bit, chiu.
 d) App tu doc /proc bang syscall truc tiep (khong qua libc), hoac doc bang
    native lib tu parse -> khong bi hook. Cach chua: dung bind mount
    (scripts/time_anchor.sh trong goi OTIS-PC) hoac patch kernel. Ban ROM nay
    khong lam duoc viec do.


7. RUI RO VA CACH CUU
---------------------
Rui ro chinh: neu libtime_anchor.so lam zygote chet -> bootloop.
Lib duoc viet de:

  - khong co file moc / moc sai / moc cu hon uptime that -> KHONG hook gi ca
  - khong co symbol trong libc -> bo qua, khong lam gi
  - loi bat ky -> im lang, khong crash

Nhung van phai biet duong lui:

  - TWRP -> Install -> OTIS-UNINSTALL-ANCHOR.zip  (nhanh nhat)
  - hoac TWRP Terminal:
        rm -f /system/lib64/libtime_anchor.so
        cp /system/etc/init/hw/init.zygote64_32.rc.otisbak \
           /system/etc/init/hw/init.zygote64_32.rc
        (lam tuong tu cho init.zygote64.rc neu co)

Truoc khi flash: backup boot + system trong TWRP. Khong co backup thi dung flash.


8. GIOI HAN - DOC KY
--------------------
 - Khong sua duoc Play Integrity / Key Attestation / TEE. Bootloader mo thi
   verifiedbootstate=orange, verdict fail. Khong file nao cuu.
 - Khong sua /proc/cpuinfo, /proc/meminfo, uname() - may that la gi thi van la do.
 - Moc chi anh huong 4 duong o muc 1. Thu vien/app doc /proc bang syscall
   truc tiep se thay gia tri that.
 - Chi arm64 (zygote64). Khong co ban 32-bit.
 - Khong dung duoc tren ROM khoa bootloader (khong ghi duoc /system).
 - File moc nam tren /system nen moi lan flash ROM moi deu phai flash lai goi nay.


9. BUILD LAI
------------
    cd native
    pip install ziglang          # hoac dat bien NDK tro toi Android NDK
    sh build.sh

Ket qua:
    libtime_anchor.so   (arm64, khong co symbol ngoai, khong can libc)
    anchor_probe        (binary test nhanh tren may that:
                         adb push anchor_probe /data/local/tmp && adb shell chmod 755 ...
                         adb shell /data/local/tmp/anchor_probe)

Test kem trong repo:
    native/test_host.c    -> logic doc moc + sinh noi dung /proc (chay tren PC)
    native/test_patch.c   -> patch ma may AArch64 (chay duoi qemu-aarch64)
    native/test_e2e.c     -> nap lib that, so clock_gettime voi /proc (arm64)
