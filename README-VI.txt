OTIS-PC - BO 2 TOOL CHAY TREN PC CHO GALAXY S9
================================================
Cai ROM + doi profile (device) + backup/restore. Toan bo chay tren PC qua ADB.
KHONG can cai app nao vao dien thoai.

Moi thu chay tren PC qua ADB: cai ROM, doi thong so may, backup/restore, cai APK.
Khong can cai app nao vao dien thoai.


0. BAN GUI - OTIS-PC STUDIO (ban chinh, khuyen dung)
----------------------------------------------------
  Nhay dup vao OTIS-PC.exe. Khong can cai Python, khong can .bat.

  Cua so co 7 tab:

    [Tong quan]  Trang thai may doc thang qua adb: serial, model, Android/API, kernel
                 (uname -r), SSAID, verifiedbootstate, warranty_bit, TWRP. Kem thong
                 tin moi truong (adb, ROM trong data\rom, catalog, chien luoc).
                 Nut: Lam moi / Kiem tra moi truong / Reboot -> Recovery / -> Android.
                 Phan duoi liet ke nhung thu KHONG ghi de duoc (Play Integrity, lop kiem tra thiet bi
                 doc /proc, baseband/bootloader/serialno) de khoi ky vong sai.

    [Cai ROM]    Chon file ZIP (hoac copy vao data\rom\), tinh SHA256, tuy chon
                 "Format data" (phai go dung FORMAT-DATA moi chay), bam Cai ROM.

    [Doi may]    Model / Quoc gia / Nha mang / Seed. Bat-tat reset SSAID,
                 runtime-permissions, GAID-GSF; xoa data app (vd com.example.app);
                 uptime base; kernel real|profile.
                 O "khai may da chay": tick + nhap so ngay/gio -> may bao dung tuoi do
                 (xem muc 6B).
                 - Xem truoc : sinh profile va hien ngay tren man hinh, CHUA ghi gi.
                 - Doi may   : chay that (reboot TWRP -> ghi -> reboot -> doc lai).
                 - Chi kiem tra: chi doc lai profile dang ap, khong ghi.

    [Sao luu]    Doc danh sach app tren may -> tick nhieu app mot luc.
                 Backup 1 file duy nhat gom: cau hinh may + du lieu cac app da chon
                 + APK cua chung -> out\backups\.
                 Khoi phuc (go RESTORE) tra lai TAT CA trong file do.
                 Xoa data 1 hay nhieu app (go WIPE).

    [Cai app]    Chon thu muc APK tren PC roi cai: 1 file .apk, bo split
                 (base + split_config), hoac .xapk / .apks. Xem truoc danh sach,
                 cai tat ca hay chi cai muc da chon. Co nut "Go app da chon"
                 (xoa ca app + du lieu, khac WIPE la chi xoa du lieu).

    [Hang loat]  Tick nhieu may roi chay cung luc:
                 Random & Change ALL / Backup ALL / Backup + Change ALL /
                 Change + Factory ALL / Backup + Change + Factory /
                 Wipe app ALL / Uninstall app ALL / Restore ALL (xoay vong file).
                 Kem o Proxy (host:port, set/xoa cho tat ca may) va nut Factory.

  Khung NHAT KY o duoi: moi buoc chay hien kem gio, to mau (xanh = OK, do = loi).
  Nut "Luu log..." xuat ra file .log de gui lai khi can xem.
  Tac vu chay o thread rieng nen cua so khong treo; trong luc chay cac nut tac vu
  bi khoa - dung bam lai, va KHONG rut cap.

  Bo nay da kem san bin\adb.exe + 2 DLL (platform-tools). May Windows chi can driver
  Samsung de nhan S9. Mot so trinh diet virus hay bao nham file .exe dong goi
  (PyInstaller) - them ngoai le la duoc.

  Ban CLI (.bat) van con trong goi source; ai thich go lenh thi dung, khong bat buoc.


1. CAN GI
----------
  - Windows + Python 3.8 tro len (python.org, tick "Add to PATH")
  - adb: copy adb.exe + AdbWinApi.dll + AdbWinUsbApi.dll vao thu muc bin\
    (lay trong Android platform-tools), hoac cai platform-tools va them vao PATH
  - Samsung Galaxy S9 Exynos (starlte / SM-G960F, G965F)
  - ROM: file ZIP ROM + ROM -> dat vao data\rom\
  - TWRP: may PHAI da co TWRP truoc. Lan dau flash TWRP phai lam bang Odin tren
    may tinh (may vao Download mode, adb khong lam thay duoc buoc nay). Sau khi
    co TWRP roi thi tool lo phan con lai.


2. CHAY (ban CLI - .bat; ban GUI xem muc 0)
-------------------------------------------
  0-KIEM-TRA.bat    kiem tra adb / may / ROM / catalog (chay dau tien)
  1-CAI-ROM.bat     TOOL 1: flash ROM (tuy chon format data)
  2-DOI-MAY.bat     TOOL 2: sinh profile moi va ap len may
  3-BACKUP.bat      backup cau hinh may + du lieu app (1 file .tar.gz) -> out\backups\
  4-KHOI-PHUC.bat   khoi phuc tu file backup
  5-XOA-APP.bat     xoa sach du lieu 1 app (cookie/session) giua cac account


3. TOOL 1 - CAI ROM LAM GI
---------------------------
  1. tim adb, chon dung 1 may, kiem may co phai starlte
  2. tinh sha256 file ROM, doi chieu (neu co file .sha256 di kem)
  3. reboot vao TWRP, kiem TWRP that (ro.twrp.version) + co du twrp/unzip/sha256sum
  4. (tuy chon) twrp format data + wipe cache  -> PHAI go FORMAT-DATA de xac nhan
  5. push ZIP len /sdcard/RomInstall/, kiem sha256 phia may + dung luong trong
  6. twrp install <zip>  (cho toi 30 phut, dung rut cap)
  7. doc /tmp/recovery.log tim marker hoan tat cua ROM; khong thay = bao loi
  8. reboot, cho sys.boot_completed=1, kiem API=32

  Loi thi dung lai, khong doan. recovery.log luu vao Logs\ de doi chieu.

  Neu ROM la BAN GOP (co tang neo): tool kiem them /sbin/sh trong TWRP truoc khi
  flash (thieu la dung, khong flash nua), va sau khi boot tu doc lai
  /system/etc/otis_anchor.conf roi in "may bao da chay N ngay" + uptime thuc.


3B. GOP TANG NEO VAO ROM - FLASH 1 LAN
--------------------------------------
  Muc dich: thay vi flash ROM roi flash them OTIS-ROM-ANCHOR.zip, gop luon vao ROM.
  Flash 1 lan la co ca ROM lan tang neo.

  GUI: tab "Cai ROM" -> muc "Gop tang neo thoi gian vao ROM"
       - chon file ROM .zip, nhap so ngay may "da chay" (1..400, mac dinh 3)
       - bam "Tao ROM gop"  -> ra <ten-ROM>-MERGED.zip canh file ROM goc + .sha256
       - xong tool tu dat file ROM = ban gop, bam "Cai ROM" la chay
       - nut "Kiem tra ROM co gop duoc khong" de soi truoc khi gop

  CLI: python -m otispc.cli rom-merge --rom ROM.zip --days 5
       python -m otispc.cli rom-merge --rom ROM.zip --inspect      (chi kiem tra)

  Tool nhan 2 loai ROM (tu nhan, khong can chon):

  (a) ROM edify - co META-INF/com/google/android/updater-script co lenh ghi /system
      -> chen 1 doan edify vao CUOI updater-script:
           package_extract_file("otis/install.sh", "/tmp/otis_install.sh")
           package_extract_file("otis/libtime_anchor.so", "/tmp/otis_lib.so")
           set_perm(0, 0, 0755, "/tmp/otis_install.sh")
           run_program("/sbin/sh", "/tmp/otis_install.sh", "<so_ngay>")
      -> them otis/install.sh, otis/libtime_anchor.so, otis/merge-info.txt

  (b) ROM shell - update-binary la script shell (tu unzip + tu mount /system,
      kieu Elixir/Pchanger va da so ROM port tuong tu)
      -> chen ngay SAU buoc "sync", TRUOC "umount /system":
           unzip -o "$ZIP" 'otis/*' -d "$WORK"
           sh "$WORK/otis/install-anchor.sh" "$SMNT/system" "<so_ngay>"
         (ROM nao co overlay/manifest rieng van giu nguyen, khong dung toi)
      -> them otis/install-anchor.sh, otis/set_anchor.sh,
         otis/libtime_anchor.so, otis/ANCHOR.txt
      -> kiem tra lai bang "sh -n": update-binary sau khi gop phai con dung cu phap

  Ca 2 loai: giu nguyen tung byte cac muc con lai (doi chieu CRC voi ban goc);
  neu ROM co chu ky cu (CERT.RSA/CERT.SF/MANIFEST.MF) thi bo, vi sua zip la chu ky sai.

  Script cai trong recovery lam (mot ban logic duy nhat cho ca 2 duong):
    - tim SYSTEM: tham so truyen vao -> /system_root -> /system -> mount thang partition
    - ghi libtime_anchor.so + otis_anchor.conf + otis_set_anchor
    - chen vao init.zygote*.rc dong:
         setenv LD_PRELOAD /system/lib64/libtime_anchor.so
      CHI vao service zygote 64-bit (app_process64). Khong dung zygote_secondary
      (32-bit) vi lib la arm64 -> nap vao tien trinh 32-bit la loi nap.
      Neu file da co "setenv LD_PRELOAD" cua lib khac thi NOI THEM bang dau ":"
      chu khong ghi de.
      (Truoc day ban cu ghi "environment ..." - init KHONG hieu tu khoa nay,
       service zygote se khong parse duoc -> may khong boot. Da sua.)
    - backup .otisbak truoc khi sua; loi o bat ky buoc nao -> ROLLBACK va exit 0
      (ROM van boot binh thuong, chi thieu tang neo)
    - flash lai lan 2: moc neo cu duoc GIU NGUYEN, khong chen trung dong nao

  Moc neo (otis_anchor.conf) - 2 dong:
      dong 1: R<giay>   -> neo TUONG DOI: may luon bao "da chay <giay>"
                           khong phu thuoc dong ho luc flash (TWRP sai gio van dung)
               <epoch>  -> neo tuyet doi (cach cu, van doc duoc)
      dong 2: boot_id   -> giu nguyen qua cac lan reboot
  Nho vay /proc/stat btime va clock_gettime luon khop nhau: btime = gio thuc - uptime,
  khong bao gio tu mau thuan.

  Doi moc sau khi da cai: TWRP -> Terminal:
      sh /system/bin/otis_set_anchor 7      (may bao da chay 7 ngay)
      sh /system/bin/otis_set_anchor off    (tat neo, ve gia tri that)
      sh /system/bin/otis_set_anchor        (xem moc hien tai)
  Doi moc xong phai reboot thi zygote moi doc moc moi.

  KHONG gop duoc khi:
    - ROM kieu A/B (co payload.bin) - khong co updater-script de chen
    - update-binary kieu shell nhung khong tim thay buoc "sync" truoc "umount /system"
    - updater-script khong co lenh ghi /system
    Tool se tu choi va noi ro ly do, khong doan bua.

  LUU Y voi goi ROM dong goi san (vi du goi HChanger co FLASH.cmd):
    goi do thuong khoa SHA256 cua file ROM trong script flash cua no.
    Sua ROM xong thi script do se bao "SHA256 mismatch" va khong flash.
    -> Hoac flash file ROM gop truc tiep trong TWRP (Install > chon zip),
       hoac sua lai hash trong script cua goi do.


4. TOOL 2 - DOI MAY LAM GI
0B. GOP ROM + KERNEL -> 1 ZIP (1 NUT, FLASH 1 LAN) - ban moi
--------------------------------------------------------------
  Truoc day phai flash 2 lan: ROM xong roi flash goi kernel rieng. Bay gio:
  chon ROM -> bam 1 nut -> ra MOT file zip, flash 1 lan la co ca hai.

  Tab [Cai ROM] -> muc "Gop ROM + neo thoi gian thanh 1 zip":
    - Kieu neo: chon  (o) Kernel - thay boot.img da va   (mac dinh, khuyen nghi)
                     ( ) Lop lib - chen LD_PRELOAD vao /system
    - So ngay may "da chay": 0-400
    - Nut "Gop -> 1 zip (ROM + kernel)"   : chi tao file
    - Nut "Gop + Cai luon (1 click)"      : tao file roi flash luon
    - Nut "Kiem tra ROM co gop duoc khong"

  File ra: <ten-ROM>-FULL.zip  (nam CANH file ROM goc) + <ten>-FULL.zip.sha256
  File goc khong bi sua.

  No lam gi (kieu Kernel):
    1. Mo ROM, tim muc boot.img (o goc zip).
    2. Va boot.img do bang tang neo kernel v4 (6 diem):
         - dich wall_to_monotonic trong timekeeping_init
         - jiffies /proc/stat (ca dong "cpu" va "cpu0..cpuN")
         - boot_id co dinh
         - CLOCK_MONOTONIC_RAW: ca duong syscall (getrawmonotonic64) va duong
           vDSO (base giay cua dong ho RAW trong trang vdso_data)
    3. Ghi lai zip: CHI thay dung muc boot.img, moi muc khac copy nguyen byte
       (doi chieu CRC tung muc truoc khi ghi xong).
    4. Tu choi neu: ROM khong co boot.img, ROM khong ghi boot.img tu goi
       (va cung vo ich), ROM kieu A/B (payload.bin), ROM da gop lop lib
       (tron 2 tang se cong 2 lan), hoac kernel trong ROM khong khop.

  Khi flash ROM gop: chinh installer cua ROM ghi boot.img da va xuong phan vung
  BOOT -> khong can script, khong can mount /system, khong co buoc nao co the
  hong them. Khong mat data.

  Sau khi flash, may bao "da chay N ngay" o MOI noi cung mot con so:
    /proc/uptime, sysinfo(), clock_gettime MONOTONIC/BOOTTIME/MONOTONIC_RAW
    (ca vDSO), btime trong /proc/stat, jiffies CPU; boot_id co dinh giua cac
    lan reboot. CLOCK_REALTIME (gio that) KHONG doi.

  Kiem chung sau khi boot (cach nhanh nhat: otis_clockprobe, xem muc 0C):
    adb shell cat /proc/uptime                        (so dau >= N*86400)
    adb shell "cat /proc/stat | grep -E '^cpu |^btime'"
    adb shell date +%s                                (btime + uptime ~= now)
    adb shell cat /proc/sys/kernel/random/boot_id      (reboot roi doc lai: y nguyen)

  Chay bang dong lenh:
    OTIS-PC.exe --cli rom-merge --rom ROM.zip --days 5 --mode kernel
    OTIS-PC.exe --cli rom-merge --rom ROM.zip --inspect
    OTIS-PC.exe --cli rom-merge --rom ROM.zip --days 5 --mode lib      (lop lib cu)

  Hoac bam dup: GOP-VA-CAI-1CLICK.bat (gop + hoi cai luon)
                GOP-ROM-1-NUT.bat    (chi gop ra file)

  CANH BAO: dung flash CA HAI tang cho cung mot may. Neu may con lop lib cu
  (libtime_anchor.so / otis_set_anchor), tat truoc:
    TWRP -> Terminal -> sh /system/bin/otis_set_anchor 0 -> reboot
  Khong tat la 3 + 3 = 6 ngay va /proc lech voi dong ho.

  Doi so ngay sau nay: gop lai tu ROM goc voi so ngay khac, hoac vao tab
  [Kernel] va boot.img da va -> doi moc (chi doi ~25 byte, giu boot_id).


0C. KIEM CHUNG TREN MAY THAT - otis_clockprobe (v4)
--------------------------------------------------------------
  In ra TAT CA cac nguon thoi gian ma app co the doc, gom ca MONOTONIC_RAW
  qua vDSO (dung duong app Android dung) va qua syscall:

    adb push otis_clockprobe /data/local/tmp/
    adb shell chmod 755 /data/local/tmp/otis_clockprobe
    adb shell /data/local/tmp/otis_clockprobe

  Ket qua mong doi (N = so ngay da khai):
    MONOTONIC      >= N*86400
    BOOTTIME       >= N*86400
    MONOTONIC_RAW  gan bang MONOTONIC (lech < 60s)
    MONOTONIC_RAW_v (vDSO) gan bang MONOTONIC_RAW (lech < 2s)  <- patch vDSO
    /proc/uptime   >= N*86400
    btime + uptime ~= date +%s
    self starttime cung tang theo (xem muc 7: no tu dong dung, khong va rieng)

  Neu RAW lech dung N ngay so voi MONOTONIC -> kernel chua co v4: va lai bang
  ban v4 (2 diem RAW). Neu chi vDSO lech con syscall dung -> chi rieng duong
  vDSO chua va, cung la ban v3.


---------------------------
  1. sinh profile tu catalog: brand/model/device/board/GPU/do phan giai + SIM + GPS + locale
     Moi gia tri nhat quan voi nhau: IMEI (Luhn) <-> MEID <-> MSISDN <-> IMSI <-> ICCID (Luhn)
     <-> nha mang, model <-> GPU <-> resolution, quoc gia <-> locale <-> timezone <-> mui gio.
  2. ghi bundle ra out\profile\<runid>\  (props.map, props.exact, utils\, PchangerExtra.properties)
  3. reboot vao TWRP, push bundle sang /tmp/otispc
  4. chay scripts\apply_profile.sh tren may (trong TWRP):
       - mount SYSTEM rw, roi mount them VENDOR va ODM (partition RIENG tren S9,
         khong nam duoi /system_root/system). Khong mount duoc thi canh bao ro,
         khong bo qua im lang
       - kiem partition, kiem ROM dung la ban API 32 + co libpchanger_rt.so
       - kiem SoC that: /proc/cpuinfo phai co 9810, hoac getprop board/platform
         tra 9810/universal9810; khac thi dung ngay
       - BACKUP tat ca file sap sua ra /sdcard/OTISPC-backups/<runid>/
       - va build.prop cua TAT CA file tim thay (system, vendor, product, odm,
         system_ext); file nao khong co thi canh bao, khong tinh la loi
         (chi thay gia tri cua cac khoa khop suffix, giu nguyen thu tu + dong khac)
       - APPEND cac khoa trong props.exact ma ROM chua co (vd ro.system.build.fingerprint)
         - patch chi thay dong da ton tai, nen phai them rieng, neu khong khoa do
         khong bao gio duoc dat
       - ghi 22 file profile vao /system/Utils/  (chown 0:0, chmod 0644, chcon system_file)
       - ghi PchangerExtra.properties vao CA 2 noi (/system/Utils va /system/etc), kiem sha256
       - RESET SSAID: backup roi xoa /data/system/users/<u>/settings_ssaid.xml(+ .bak)
         va runtime-permissions.xml -> Android sinh lai Android ID o lan boot sau
       - loi bat ky -> ROLLBACK toan bo ve nguyen trang (ke ca file SSAID vua xoa)
  5. doc lai 42 truong tu may de doi chieu (khong tin "chay xong la xong"):
     Utils (22 file) + 20 khoa build.prop doc tu CA system va vendor
  6. reboot, doc getprop day du: 20 field doi duoc phai khop; 6 field do
     bootloader/RIL cap (baseband, bootloader, serialno, verifiedbootstate,
     warranty_bit) duoc liet ke RIENG, khong tinh la loi va khong bao gio
     tu khai "da doi 39 truong" khi thuc te khong doi duoc
  6b. dump getprop TRUOC va SAU roi diff -> getprop-diff.txt
      (bang chung khoa nao doi that, thay vi tin vai dong tu khai)
  7. pm clear com.google.android.gms / com.google.android.gsf / com.android.vending
     -> GAID va GSF ID sinh lai; pm clear khong dung toi SSAID (SSAID o tang he thong)
  8. doc lai SSAID va SO VOI TRUOC KHI DOI: khac = dat, trung = canh bao
     (kem doc /proc/uptime that de doi chieu voi kernel.uptimeBaseMillis)
  9. xuat report.txt vao thu muc bundle

  Khong format data, khong xoa app. Muon sach thi chay 5-XOA-APP.bat truoc khi doi may
  (app da cache SSAID/GMS trong data cua no - xoa file he thong khong lam app quen).


5. CHIEN LUOC (A) - CHI KHAI DUNG LOAI MAY THAT DANG CHAY
----------------------------------------------------------
  Catalog chi con 3 model, tat ca la cung mot phan cung S9 (Exynos 9810, 4GB,
  panel 5.8"):
    s9_g960f       SM-G960F     (quoc te, 1 SIM)   8 build variant
    s9_g960f_ds    SM-G960F     (2 SIM)            6 build variant
    s9_g960n       SM-G960N     (Han Quoc)         5 build variant

  => 19 "hinh dang may" bao ve duoc (3 model code x cac ban ROM custom that),
     profile (serial/IMEI/MAC/BSSID/SSAID/GAID/GPS/thoi gian cai) random vo han.

  Vi sao khong khai Pixel 8 / A52 / Xiaomi cho nhieu model:
    /proc/cpuinfo, /proc/meminfo, uname() va TEE doc PHAN CUNG THAT. Khai Pixel 8
    (8GB, Tensor) trong khi may la S9 (4GB, Exynos) la mau thuan noi bo, khong
    nhat quan voi thiet bi dang chay -: nen khai dung may.
    Cung mot dong may dung that thi khong co gi bat thuong; cai lam du lieu thieu
    nhat quan la trung serial/SSAID giua cac lan, hoac khai mot may khong ton tai.

  Fingerprint sinh ra dang:
    samsung/starltexx/starlte:12/SQ3A.220705.004/20230314.035718:user/release-keys
  - build id SQ3A.220705.004 = Android 12L (dung API 32 cua ROM)
  - type=user, tags=release-keys (ban ROM da ky), khong con test-keys/userdebug
  - build date / security patch / incremental / host / user lay tu build variant
    THAT, khong random
  - model SM-G960F di kem flavor lineage_starlte -> dung thuc te (LineageOS van
    giu brand/model Samsung)


6. MAY CHINH SACH MAC DINH (co the doi bang tham so)
----------------------------------------------------
  --kernel real      giu kernel 4.9 cua S9 that (mac dinh).
                     Ly do: uname()/native syscall KHONG ghi de duoc bang file. Khai kernel
                     5.15 trong khi may chay 4.9 la mau thuan ro rang, khong nhat quan.
                     Muon khai theo model thi --kernel profile.
  --extra-hardware    mac dinh TAT. Bat len se ghi de them display/cpu/memory trong profile.
                     RAM vat ly va so nhan CPU van la that -> bat len tao mau thuan, khong khuyen nghi.
  --soc-lock         mac dinh exynos9810: chi cho chon model cung SoC voi may that
                     (s9_g960f / s9_g960f_ds / s9_g960n). Chon model khac -> tu choi kem
                     danh sach model hop le. --soc-lock none chi dung khi chay tren may khac.
  --reset-ssaid      mac dinh BAT: xoa settings_ssaid.xml trong TWRP de Android ID sinh lai.
                     Tat bang --no-reset-ssaid (giu nguyen Android ID).
  --reset-google     mac dinh BAT: pm clear GMS + GSF + Play Store de GAID / GSF ID sinh lai.
                     Tat bang --no-reset-google.
  --uptime-s         mac dinh 0: base uptime giu ~0 de uptime framework xap xi /proc/uptime
                     that. Khai base lon (10 gio -> 3 ngay) trong khi /proc/uptime chi vai
                     phut sau reboot la mau thuan Java vs native -: de bi gan co hon.
                     Muon khai may da chay lau thi dung --anchor-days (muc 6B), dung
                     --uptime-s.
  --wipe-package     xoa data 1 app ngay sau khi doi (vd --wipe-package com.example.app).
                     Can thiet vi app da cache SSAID/GAID trong data cua no: xoa file he
                     thong khong lam app quen gia tri cu.

  Vi du dong lenh:
    py -X utf8 -m otispc.cli change --model s9_g960f --country vn --carrier Viettel
    py -X utf8 -m otispc.cli change --model s9_g960f --country th --seed 7
    py -X utf8 -m otispc.cli change --dry-run            (chi sinh profile, khong cham may)
    py -X utf8 -m otispc.cli verify --model s9_g960f --seed 7
    py -X utf8 -m otispc.cli backup --what profile
    py -X utf8 -m otispc.cli wipe-app --package com.example.app


6B. MOC THOI GIAN - KHAI MAY DA CHAY N NGAY
--------------------------------------------
  Van de: sau khi doi profile may vua reboot, dong ho he thong chi vai phut, trong khi
  ho so khai "may da dung lau". Do la mau thuan Java vs native - va la thu de bi gan co.

  Nay co 2 tang, dung CHUNG mot moc (epoch trong /data/local/tmp/.otispc_anchor):

    Tang libc  : native\libtime_anchor.so chan clock_gettime() -> SystemClock.uptimeMillis(),
                 elapsedRealtime(), nanoTime() tra ve dung tuoi khai bao.
                 CLOCK_REALTIME giu nguyen (gio that, khong lech).
    Tang file  : scripts\time_anchor.sh bind-mount /proc/uptime, /proc/stat (btime) va
                 /proc/sys/kernel/random/boot_id theo cung moc, jiffies CPU scale theo
                 ty le thoi gian khai / thoi gian that. Day la lop cho app doc file tho.

  Dung (CLI):
    py -X utf8 -m otispc.cli change --model s9_g960f --anchor-days 7
    py -X utf8 -m otispc.cli change --model s9_g960f --anchor-days 3 --anchor-hours 12 --anchor-boot
  Dung (GUI): tab [Doi may] -> "khai may da chay" -> 7 ngay -> bam Doi may.

  --anchor-days N     may se bao da chay N ngay tinh tu luc dat moc
  --anchor-hours H    cong them H gio
  --anchor-boot       cai lop /proc tu chay lai moi lan boot (ghi /data/adb/service.d
                      neu co Magisk, khong thi /system/etc/init.d). Can root.

  Sau khi boot, tool tu kiem chung va ghi vao report.txt:
    - lib co nam trong zygote khong (neu chua nhung -> ghi ro "chua nhung vao ROM")
    - anchor_probe chay tren may: in ANCHOR_OK uptime=... delta=...
    - /proc/uptime, btime, boot_id doc lai
    - lop /proc da ap chua

  BUOC PHAI LAM MOT LAN - nhung thu vien vao ROM:
    File native\libtime_anchor.so phai nam trong tien trinh zygote thi moi app moi huong.
    Cach 1 (dung cach cua ROM nay): them native\anchor.c vao lib hook da co cua ROM
      (lib pchang he thong dang nap). Constructor trong file tu chay, khong can goi tay.
      Neu lib do build bang Android.mk / CMakeLists thi chi can them anchor.c vao danh
      sach nguon.
    Cach 2: chep native\libtime_anchor.so vao /system/lib64/, chmod 0644, chcon
      u:object_r:system_file:s0, roi them ten file vao danh sach lib ma zygote nap.
    Kiem tra: adb shell cat /proc/$(pidof zygote64)/maps | grep time_anchor

  Kiem chung rieng tren may (khong can doi profile):
    adb push native\anchor_probe /data/local/tmp/ && adb shell chmod 755 /data/local/tmp/anchor_probe
    adb shell /data/local/tmp/anchor_probe        -> ANCHOR_OK uptime=604800 delta=...
    adb shell sh /data/local/tmp/otispc_time_anchor.sh apply
    adb shell sh /data/local/tmp/otispc_time_anchor.sh status
    adb shell sh /data/local/tmp/otispc_time_anchor.sh remove     (go bind mount)

  GIOI HAN - noi thang de khoi ao:
    - Phai reboot sau khi dat moc: zygote doc file luc khoi dong.
    - Khai it hon thoi gian may da chay that -> tool giu nguyen, khong keo dong ho lui.
    - /proc/uptime bind-mount can root va SELinux context dung (script tu chep context
      cua file goc). Khong root -> chi con tang libc.
    - Aegis / native doc bang syscall tho hoac ioctl van thay gia tri that. Khong co
      cach nao sua tang do tu userspace (muon thi phai patch kernel).
    - bind mount /proc/uptime lam `top`, `uptime` hien so khai bao - dung yeu cau,
      nhung dung chay script nay tren may that cua ban than.


7. DA TEST GI, CHUA TEST GI
----------------------------
  Da test that (chay tren may gia + adb gia, khong phai "viet xong roi doan"):
  - Sinh 300 profile (3 model x 100): 0 loi nhat quan. Kiem tung cai:
      fingerprint chua dung build id + incremental; security patch khong lech
      qua 2 thang so voi build date; install.firstMillis >= build date;
      update >= first; kernel 4.9.x; IMEI/ICCID qua Luhn; BSSID khac OUI voi
      MAC may va khong bat bit locally-administered
  - 200 profile lien tiep: serial 200/200 khac nhau, BSSID 200/200 khac nhau,
    MAC 200/200 khac nhau
  - Full luong change tren may gia: push -> TWRP -> va build.prop -> ghi Utils
    -> reset SSAID -> reboot -> doc lai 42/42 khop -> getprop 20/20 khop
  - 4 luot doi LIEN TIEP tren cung may (khong reset): ca 4 luot deu 42/42 +
    20/20, khong sinh khoa rac, khong mat khoa goc (ro.build.hidden_key van con)
  - getprop diff truoc/sau: 24-27 khoa doi that moi luot
  - verify-only: dung seed -> 20/20; sai seed -> bao LECH dung 6 field
    (fingerprint, incremental, security_patch, description...)
  - Rollback 2 truong hop, deu byte-for-byte (da so sha256 truoc/sau):
      (a) loi sau PROP_PATCH -> build.prop + vendor + Utils ve nguyen ban
      (b) loi sau DATA_RESET -> file SSAID vua xoa duoc tra lai dung sha256
  - --no-reset-ssaid: SSAID giu nguyen, log ghi "bo qua theo --no-reset-ssaid"
  - SSAID doi that: 1111222233334444 -> 377a7b8c0dff7cee tren may gia
  - Kernel: doc truc tiep uname -r tu may, khong bia theo catalog
  - wm size / wm density: doc tu may (1440x2960 @ 570), khong lay catalog

  Tang kernel v4 - test that:
  - Stub chay tren emulator ARM64 (unicorn) voi N = 1/3/7/30/90/365: tat ca PASS
      w2m  : sec -T0 -> -T0+N*86400, nsec giu nguyen
      idle : get_idle_time + N*86400e9
      uuid : ghi dung 16 byte, khong ghi tran
      rawsys  : tv_sec + N*86400, tv_nsec giu nguyen, x19 giu nguyen
      rawvdso : vdso[+8] + N*86400, vdso[+0] va vdso[+16] giu nguyen
  - Nhat quan: RAW - MONOTONIC khong doi sau khi va; tong cpuN == dong cpu;
    btime + uptime == now
  - Va tren boot.img that (30.2 MB): 6 diem bl -> dung cave, 327 byte doi,
    header/ramdisk/dtb y nguyen tung byte
  - Va lai cung tham so: 0 byte doi (idempotent, khong va chong)
  - Doi moc tren anh da va: 33 byte doi, boot_id giu nguyen
  - Nang cap anh v3 -> v4: 132 byte doi, giu nguyen moc + boot_id, khong dung lai tu dau
  - Gop vao ROM that 1.47 GB: 8 giay, 67 muc khac CRC y nguyen, boot.img da va
  - GUI (ban Windows, chay duoi wine): 7 tab, gop ROM that, va 4 ngay, doc lai dung v4
  - otis_clockprobe: build arm64 static, logic doc auxv + tra symbol vDSO duoc
    kiem chung bang cach build cung ma nguon cho x86_64 va chay that (ra dung
    REALTIME/MONOTONIC/BOOTTIME/RAW/vDSO/uptime/btime/starttime)

  MOT CHO BAN CU GHI SAI - da sua:
  - Ban v3 ghi "/proc/[pid]/stat starttime la jiffies that, phai va rieng".
    SAI. Vi neo duoc dich ngay trong timekeeping_init (truoc khi co tien trinh
    nao), moi moc boottime tao sau do da tu cong N ngay -> starttime da dung san.
    Va them lan nua la CONG HAI LAN. Ban v4 KHONG va starttime, va da do lai
    bang probe de chung minh.

  Loi that bat duoc trong luc test va da sua:
  - ROMCHECK grep chuoi 'exynos9810' trong /proc/cpuinfo: may that ghi
    "Hardware : Samsung Exynos 9810" (co dau cach) -> chan oan. Da sua thanh
    khop '9810' + fallback getprop board/platform.
  - props.exact co khoa chua ton tai trong build.prop (ro.system.build.fingerprint)
    thi patch_prop bo qua -> khoa do khong bao gio duoc dat. Da them buoc APPEND.
  - verify_files tinh "khong doc duoc build.prop" la LECH -> S9 khong co product
    partition nen luon fail. Da sua thanh canh bao, khong tinh loi.
  - verify_runtime cu chi check 7 field va in "7/7 khop" -> gay hieu nham la da
    doi 39 truong. Nay 20 field + tach rieng 6 field BL/RIL cap.
  - mount vendor/odm: ban cu tro $SYSTEM/vendor (khong ton tai tren S9) va bo qua
    im lang -> ro.vendor.build.fingerprint van la ban that. Da sua.

  CHUA test: tren S9 that (khong co may trong tay). Vi vay:
  - Chay 0-KIEM-TRA.bat truoc
  - Lan dau chay 2-DOI-MAY.bat voi 1 profile, mo dien thoai kiem bang mat
    (Cai dat > Gioi thieu dien thoai), roi moi lam hang loat
  - Moi thao tac ghi deu co backup tren may o /sdcard/OTISPC-backups/<runid>/


  MOC THOI GIAN (ban 2.1) - da test that:
  - libtime_anchor.so: build cho arm64 bang zig cc (NDK khong co san), 0 symbol ngoai
    -> khong the loi "unresolved symbol" khi nap. Co INIT_ARRAY.
  - Cung mot source, build ban host va chay that: neo 5 ngay -> clock_gettime tra ve
    dung 432000s; neo 7 ngay -> 604800s; CLOCK_REALTIME khong doi; neo sai/rac/o
    tuong lai -> bo qua, giu gia tri that; khai it hon uptime that -> khong keo lui.
  - Loi that bat duoc khi test: trampoline nam trong .data nen khong co quyen EXEC
    -> crash ngay lan goi dau. Da sua thanh cap 1 trang mmap RWX (co fallback RW ->
    mprotect RX). Ban arm64 cung bi loi nay neu khong test.
  - time_anchor.sh tren cay file gia: uptime bam moc (lech 1s), btime = moc,
    boot_id doi dung, jiffies scale theo ty le, daemon tang deu, status doc dung.
  - Module Python: push/read lai file moc khop, push 3 file native, probe tra
    ANCHOR_OK, apply/install/clear dung.
  - GUI: --selftest qua 4 tab + xem truoc + dry-run, control moi hien dung, khong vo layout.
  - CHUA TEST: chay tren S9 that (khong co may) va chua nhung lib vao ROM that.

  GOP ROM (ban nay) - da test that:
  - Dung 6 ROM gia: block-based (system.new.dat.br), file-based (thu muc system/),
    co assert(...), updater-script CRLF, ROM co payload.bin (A/B), ROM khong co lenh
    ghi /system. Gop dung 4 ca dau, tu choi 2 ca sau kem ly do ro rang.
  - Sau khi gop: 5/5 muc goc giu nguyen CRC (byte-for-byte), chi updater-script doi;
    them dung 4 muc payload; zip testzip sach; doan chen xuat hien dung 1 lan.
  - Chen o CUOI script -> sau ca buoc ghi boot.img, khong buoc nao cua ROM ghi de.
  - Gop lan 2 len file da gop -> tu choi (khong chen chong).
  - Chay that doan lenh da chen (gia lap edify + cay Android gia):
      package_extract_file -> /tmp, run_program -> cai lib + conf + set_anchor,
      chen LD_PRELOAD vao init.zygote64.rc dung 1 lan, chi zygote chinh,
      backup .otisbak == ban goc tung byte.
  - Flash lai lan 2: khong chen trung, moc neo cu KHONG bi reset.
  - Khong co init.zygote*.rc: rollback, lib bi go, conf bi go, exit 0, ROM van boot.
  - Khong mount duoc /system: bao FAIL, exit 0, khong crash (khong bootloop).
  - ROM 300MB: gop het 6s, RAM dinh cao 24MB (stream tung 1MB, khong doc ca file).
  - exe da dong goi (frozen): gop that 1 ROM -> 9 muc, payload nam trong ban gop;
    lay install.sh tu ban gop do chay lai -> cai dung.
  - Luong flash voi adb gia: ROM gop -> kiem /sbin/sh, sau boot doc
    otis_anchor.conf va in "may bao da chay N ngay" + uptime thuc;
    TWRP thieu /sbin/sh -> dung lai, khong flash tiep.
  - CHUA TEST: flash tren S9 that voi ROM that cua ban (chua co file ROM).


8. BACKUP / RESTORE - MOT FILE, TRA LAI TAT CA
----------------------------------------------
  Backup tao ra MOT file .tar.gz gom:
    - Cau hinh may: system/build.prop, vendor/build.prop, system/Utils/*,
      system/etc/*.properties (dung nhung file dang the hien profile hien tai)
    - Du lieu cac app da chon: data/data/<pkg>, data/user_de/0/<pkg>,
      data/misc/profiles/(ref|cur)/<pkg>
      (+ /sdcard/Android/data + obb neu bat "kem du lieu ngoai")
    - APK cua tung app (base + split) de cai lai sau khi khoi phuc
    - manifest.json: ten package, uid, so file, che do backup, thiet bi

  Restore doc manifest roi tra lai DUNG nhung gi co trong file:
    1. reboot vao TWRP, mount /system rw
    2. xoa du lieu cu cua cac app duoc chon
    3. giai nen cau hinh may + du lieu app + APK
    4. chown theo uid da luu + restorecon
    5. reboot Android, cai lai APK
    6. reboot lan cuoi de he thong doc lai build.prop

  Lenh:
    backup  --what all --packages com.a,com.b     (hoac --all-apps)
            --no-apk              khong kem APK (nhanh hon)
            --with-external       kem /sdcard/Android/data + obb
    restore --file out\backups\xxx.tar.gz --yes
            --only com.a          chi khoi phuc 1 app
            --apps-only           bo qua phan cau hinh may (chi du lieu app)
            --list                chi xem trong file co gi, khong ghi

  Cai APK tu thu muc tren PC:
    python -m otispc.cli install "D:\apk" --dry-run     (xem truoc)
    python -m otispc.cli install "D:\apk"
    python -m otispc.cli apps                            (liet ke app dang cai)

  Luu y:
    - Doc du lieu app can root (su) hoac TWRP da giai ma /data. Khong doc duoc
      thi tool DUNG va bao ro ly do, khong bo qua im lang.
    - Backup ban cu (1.0) khong co manifest: restore se giai nen toan bo vao /.
    - Sau khi restore xong nen mo may kiem tra lai truoc khi dung tiep.


9. FACTORY / UNINSTALL / PROXY / NHIEU MAY / RANG BUOC
------------------------------------------------------
  FACTORY (factory reset)
    Xoa sach /data trong TWRP (twrp format data -> wipe cache/dalvik -> reboot),
    giu lai he thong. Dung khi WIPE / go app khong sach. Sau khi factory co the
    cai lai APK tu folder (--install-dir).
      python -m otispc.cli factory --yes --install-dir "D:\apk"

  UNINSTALL (khac WIPE)
    WIPE   = chi xoa du lieu, app van con.
    UNINSTALL = xoa ca app + du lieu (sach hon, nhung phai cai lai).
      python -m otispc.cli uninstall --packages com.a,com.b

  PROXY
    Dat / xoa proxy he thong (dang host:port, khong user/pass):
      python -m otispc.cli proxy --proxy 103.1.2.3:8080
      python -m otispc.cli proxy --clear

  NHIEU MAY (chay lan luot tung may)
      change-all                 doi profile tat ca
      backup-all                 backup tat ca
      backup-change-all          backup -> doi profile
      change-factory-all         doi profile -> factory
      backup-change-factory-all  backup -> doi profile -> factory -> cai APK
      wipe-all / uninstall-all   wipe / go app tren tat ca
      restore-all --files a,b --rotate   may 1 <- file 1, may 2 <- file 2 ...
    Khong truyen --serials thi tool tu lay tat ca may dang cam.

  RANG BUOC PROFILE (giong "Settings" cua OneChanger)
      --brand samsung            chi chon model cua brand nay
      --model-like SM-G960F      chi chon model co chuoi nay
      --android 12               chi chon build variant Android major nay
      --phone-prefix "+84096[7]" co dinh dau so: 096 + 7 so ngau nhien
    Gia tri phai co trong data/models.json, khong co thi tool bao loi kem danh
    sach hop le.

  GHI CHU BACKUP
      --note "lo-01"             luu vao ten file + manifest, de loc lai sau nay


9. GIOI HAN THAT - DOC KY
--------------------------
  Nhung thu tool nay KHONG lam duoc, va khong phai loi code:
  - Play Integrity / Key Attestation / TEE: khoa nam trong phan cung. May da mo
    bootloader (verifiedbootstate=orange, warranty_bit=1) thi verdict se fail.
    Khong file nao sua duoc. Tool in ro 2 gia tri nay sau moi lan doi may.
  - Kernel / uname / native syscall / so nhan CPU / RAM vat ly: van la so that cua S9.
    App doc bang JNI/syscall se thay Exynos 9810 that.
  - SSAID (Android ID) + GAID + GSF ID: tool XU LY roi (xoa settings_ssaid.xml trong
    TWRP + pm clear GMS/GSF/Vending), Android sinh lai o lan boot sau, va tool doc lai
    de chung minh da doi. Nhung: app da cache SSAID trong data cua no thi van nho gia tri
    cu -> phai xoa du lieu app do (5-XOA-APP.bat). Neu SSAID van trung sau khi doi thi
    phai format data (mot so ROM giu file o cho khac).
  - boot_id (/proc/sys/kernel/random/boot_id): KHONG ghi de duoc bang file/property.
    Nhung tang kernel v4 lam duoc: proc_do_uuid() bi thay de tra ve UUID co dinh
    -> boot_id khong doi giua cac lan reboot. Neu may chi dung lop lib (khong
    flash kernel) thi boot_id van la that.
  - IP/ASN, SIM/OTP, dia chi, phuong thuc thanh toan: tool nay khong dung toi.
    Doi thong so may khong thay doi duoc cac yeu to do.
  - Khai "user/release-keys" trong khi may that mo bootloader: khong mau thuan voi
    native (AVB da fail truoc do roi), nhung cung KHONG phai la bang chung may sach.
    Khong co file nao lam verifiedbootstate ve green. Neu can trang thai sach that
    thi phai dung mot may khac, bootloader khoa, khong root.
  - Doi thong so nhieu lan tren cung 1 may vat ly (uptime reset, SSAID reset,
    reinstall) lam du lieu kem nhat quan -: nen giu 1 profile on dinh cho 1 may.


10. LOI THUONG GAP
------------------
  "Khong thay adb"            -> copy adb.exe + 2 DLL vao bin\, hoac cai platform-tools
  "Dang cam nhieu may"        -> chi cam 1 may
  "Khong vao duoc TWRP"       -> may chua co TWRP: flash TWRP bang Odin 1 lan
  "ROM khong phai API 32"     -> chay 1-CAI-ROM.bat truoc
  "Chua cai ROM"            -> thieu thu vien he thong cua ROM: cai ROM truoc
  "SHA256 ROM khong khop"     -> file ROM hong: tai lai (dung tin file .sha256)
  "Khong ghi duoc /sdcard/RomInstall" -> TWRP chua mount /data: vao Mount, tick Data
  "Ghi that bai ... rollback OK"      -> may da ve nguyen trang, khong mat gi;
                                         xem dong OTISPC_FAIL ngay tren de biet ly do
  Android khong boot sau khi cai ROM  -> lan dau rebuild ART co the 5-10 phut;
                                         qua 15 phut thi vao TWRP xem Logs\recovery-*.log


11. CAU TRUC
------------
  bin\                 adb.exe (ban tu bo sung)
  data\models.json     3 model S9 Exynos 9810 (s9_g960f / s9_g960f_ds / s9_g960n),
                       19 build variant cua dong ROM custom starlte
  data\carriers.json   9 quoc gia: MCC/MNC, ICCID prefix, locale, timezone, toa do
  data\rom\            dat file ZIP ROM vao day
  scripts\apply_profile.sh   script chay tren may (TWRP), gom ca buoc reset SSAID
  rom\payload\install.sh    script cai tang neo (duoc nhung vao ROM gop)
  otispc\              ma nguon: adb / profile / rom / rommerge / changer / backup / cli / util
  out\profile\        bundle + report.txt cua tung lan doi may
  out\backups\         file backup .tar.gz
  Logs\                log tung lan chay + recovery.log

  Moi thao tac ghi deu ghi log; log nam o Logs\, gui kem khi can soi.
