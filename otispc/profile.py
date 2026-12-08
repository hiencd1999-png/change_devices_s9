#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Sinh profile (profile) cho mot may S9 da cai ROM custom (AOSP 12 / API 32).

Chien luoc (A): khai DUNG loai may that dang chay - Galaxy S9 (starlte,
Exynos 9810) mo bootloader + custom ROM lineage-19.1. Khong khai Pixel/A52:
native (/proc/cpuinfo, uname, /proc/meminfo, TEE) doc phan cung that nen moi
combo khac deu tu tao mau thuan.

Mot profile sinh ra 4 thu cung luc, dung chung mot bo gia tri:
  1. props.map / props.exact  -> sua build.prop (tang framework)
  2. utils/                   -> 22 file /system/Utils/* (tang native/ROM)
  3. PchangerExtra.properties -> schema=1 (tang extended: gps, step, kernel...)
  4. profile.txt             -> ban doc de doi chieu

Nguyen tac: moi gia tri phai nhat quan voi nhau (IMEI <-> MEID <-> ICCID,
model <-> brand <-> GPU <-> resolution, build id <-> date <-> security patch,
country <-> locale <-> timezone <-> carrier, kernel <-> build date).
"""
from __future__ import annotations

import datetime
import json
import os
import random
import re
import uuid
from typing import Dict, List, Optional, Tuple

WIFI_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ1234567890"
HEX = "0123456789abcdef"
# Samsung serial: 11 ky tu, chu R + alnum. Bo I/O de khong leak chuoi vo nghia.
SERIAL_CHARS = "0123456789ABCDEFGHJKLMNPQRSTUVWXYZ"

DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
               "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

# Mui gio theo vung: build date cua ROM duoc tao o mui gio cua build server.
# Truoc day code luon lay +7 cho moi profile (ke ca US/JP) -> mau thuan.
TZ_OFFSET = {
    "Asia/Ho_Chi_Minh": 7, "Asia/Bangkok": 7, "Asia/Jakarta": 7,
    "Asia/Manila": 8, "Asia/Singapore": 8, "Asia/Kuala_Lumpur": 8,
    "Asia/Taipei": 8, "Asia/Hong_Kong": 8, "Asia/Shanghai": 8,
    "Asia/Tokyo": 9, "Asia/Seoul": 9,
    "Asia/Kolkata": 5, "Asia/Dhaka": 6, "Asia/Karachi": 5,
    "Asia/Dubai": 4, "Asia/Riyadh": 3,
    "Europe/London": 0, "Europe/Berlin": 1, "Europe/Paris": 1,
    "Europe/Madrid": 1, "Europe/Rome": 1, "Europe/Moscow": 3,
    "America/New_York": -5, "America/Chicago": -6, "America/Denver": -7,
    "America/Los_Angeles": -8, "America/Sao_Paulo": -3,
    "Australia/Sydney": 10,
}


# --------------------------------------------------------------------- utils
def luhn_digit(number: str) -> str:
    """Tinh chu so kiem tra Luhn cho chuoi so (tra ve 1 ky tu)."""
    total = 0
    for i, ch in enumerate(reversed(number)):
        d = int(ch)
        if i % 2 == 0:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return str((10 - total % 10) % 10)


def _is_luhn_valid(number: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(number)):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def gen_imei(rng: random.Random, tac: str) -> str:
    """IMEI 15 so, 8 so TAC + 6 so seri + 1 so kiem tra."""
    tac = "".join(c for c in tac if c.isdigit())[:8].ljust(8, "0")
    body = tac + "".join(rng.choice("0123456789") for _ in range(6))
    imei = body + luhn_digit(body)
    assert _is_luhn_valid(imei)
    return imei


def gen_iccid(rng: random.Random, prefix: str) -> str:
    """ICCID 19-20 so, ket thuc bang chu so kiem tra Luhn."""
    body = prefix + "".join(rng.choice("0123456789") for _ in range(12))
    return body + luhn_digit(body)


def _mac_bytes(mac: str) -> List[int]:
    return [int(x, 16) for x in mac.split(":")]


def gen_mac(rng: random.Random, ouis: List[str]) -> str:
    """MAC Wi-Fi cua may: OUI cua nha san xuat dien thoai."""
    oui = rng.choice(ouis) if ouis else "5C:0A:5B"
    tail = [rng.randrange(0, 256) for _ in range(3)]
    return oui + ":" + ":".join("%02X" % b for b in tail)


def gen_bssid(rng: random.Random, router_ouis: List[str],
              avoid_mac: str = "") -> str:
    """BSSID cua access point - KHONG phai MAC cua dien thoai.

    Ban truoc lay OUI dien thoai roi bat bit locally-administered -> BSSID
    mang OUI Samsung va trung byte giua voi wifimac. Do la dau hieu ro rang:
    dien thoai khong bao gio "la" access point cua chinh no.

    Nay: OUI router that (TP-Link/ZTE/Viettel...), khong bat bit LA,
    khong trung 3 byte cuoi voi MAC may.
    """
    avoid = _mac_bytes(avoid_mac) if avoid_mac else []
    for _ in range(40):
        oui = rng.choice(router_ouis) if router_ouis else "50:C7:BF"
        tail = [rng.randrange(0, 256) for _ in range(3)]
        cand = _mac_bytes(oui) + tail
        if avoid and cand[3:] == avoid[3:]:
            continue          # khong trung duoi voi MAC may
        if avoid and cand[0] in (avoid[0],) and cand[1] == avoid[1]:
            continue          # khong trung 2 byte dau
        parts = ["%02X" % b for b in cand]
        return ":".join(parts)
    # fallback: van phai la OUI router, chi la khong kiem tra trung nua
    oui = rng.choice(router_ouis) if router_ouis else "50:C7:BF"
    return oui + ":" + ":".join("%02X" % rng.randrange(0, 256) for _ in range(3))


def gen_hex(rng: random.Random, n: int, upper: bool = False) -> str:
    s = "".join(rng.choice(HEX) for _ in range(n))
    return s.upper() if upper else s


def gen_serial(rng: random.Random, prefix: str = "R", length: int = 11) -> str:
    """Serial Samsung: 11 ky tu, bat dau bang R (vd RF8K60ABCDE).

    Ban truoc sinh 14 hex -> khong ton tai tren bat ky may Samsung nao.
    """
    body = "".join(rng.choice(SERIAL_CHARS) for _ in range(max(0, length - len(prefix))))
    return prefix + body


def os_of_variant(v: dict) -> int:
    """Android major cua 1 build variant, suy ra tu ky tu dau build id (R=11, S=12, T=13, U=14)."""
    bid = (v.get("build_id") or "").strip()
    table = {"R": 11, "S": 12, "T": 13, "U": 14, "V": 15}
    return table.get(bid[:1].upper(), 0)


def parse_phone_pattern(pat: str, dial: str):
    """'+84096[7]' -> ('096', 7). Tra ve ('', 0) neu khong hop le."""
    if not pat:
        return "", 0
    t = pat.strip().replace(" ", "")
    if t.startswith("+"):
        t = t[1:]
    if dial and t.startswith(dial):
        t = t[len(dial):]
    digits = 0
    m = re.search(r"\[(\d+)\]", t) or re.search(r"\{(\d+)\}", t)
    if m:
        digits = int(m.group(1))
        t = t[:m.start()]
    t = t.strip("-")
    return t, digits


def parse_iso(ts: str) -> datetime.datetime:
    """'2023-01-09T04:12:41Z' -> datetime UTC."""
    ts = ts.strip()
    if ts.endswith("Z"):
        ts = ts[:-1] + "+00:00"
    dt = datetime.datetime.fromisoformat(ts)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(datetime.timezone.utc)


def fmt_build_date(dt: datetime.datetime, utc_offset_h: int = 0) -> str:
    """Dinh dang ro.build.date: 'Mon Jan 09 04:12:41 UTC 2023'.

    dt la gio UTC that cua build; utc_offset_h chi dung de hien thi neu
    muon gio dia phuong cua build server.
    """
    local = dt + datetime.timedelta(hours=utc_offset_h)
    off = ("UTC" if utc_offset_h == 0
           else "GMT%s%02d:00" % ("+" if utc_offset_h >= 0 else "-", abs(utc_offset_h)))
    return "%s %s %02d %02d:%02d:%02d %s %d" % (
        DAY_NAMES[local.weekday()], MONTH_NAMES[local.month - 1], local.day,
        local.hour, local.minute, local.second, off, local.year)


def tz_offset(name: str) -> int:
    return TZ_OFFSET.get(name, 7)


# ------------------------------------------------------------------ catalog
class Catalog:
    def __init__(self, data_dir: str):
        with open(os.path.join(data_dir, "models.json"), "r", encoding="utf-8") as f:
            raw = json.load(f)
        self.models = raw["models"]
        self.soc_lock = raw.get("soc_lock", {})
        self.strategy = raw.get("strategy", {})
        with open(os.path.join(data_dir, "carriers.json"), "r", encoding="utf-8") as f:
            self.countries = json.load(f)["countries"]

    def model(self, model_id: Optional[str], rng: random.Random) -> dict:
        if model_id:
            for m in self.models:
                if m["id"] == model_id or m["model"].lower() == model_id.lower():
                    return m
            raise KeyError("Khong co model '%s' trong data/models.json. Danh sach: %s"
                           % (model_id, ", ".join(m["id"] for m in self.models)))
        return rng.choice(self.models)

    def pick_model(self, model_id: Optional[str], rng: random.Random,
                   brand: str = "", model_like: str = "", os_major: int = 0) -> dict:
        """Chon model theo rang buoc (giong 'Settings' cua OneChanger)."""
        if model_id:
            return self.model(model_id, rng)
        cands = list(self.models)
        if brand:
            cands = [m for m in cands if brand.lower() in str(m.get("brand", "")).lower()]
        if model_like:
            cands = [m for m in cands
                     if model_like.lower() in ("%s %s" % (m.get("model", ""), m.get("id", ""))).lower()]
        if os_major:
            cands = [m for m in cands
                     if any(os_of_variant(v) == os_major for v in m.get("build_variants") or [])]
        if not cands:
            raise KeyError(
                "Khong co model nao khop rang buoc (brand=%r, model=%r, android=%r).\n"
                "  Du lieu hien co: %s" % (brand, model_like, os_major,
                                           ", ".join(self.allowed_ids())))
        return rng.choice(cands)

    def allowed_ids(self) -> List[str]:
        return list(self.soc_lock.get("allowed_models")
                    or [m["id"] for m in self.models])


# ----------------------------------------------------------------- profile
class Profile:
    """Mot bo profile day du, sinh ra tu model + country + carrier + build variant."""

    def __init__(self, model: dict, country_code: str, country: dict,
                 carrier: dict, rng: random.Random, opts: dict):
        self.model = model
        self.country_code = country_code
        self.country = country
        self.carrier = carrier
        self.rng = rng
        self.opts = opts
        self.f: Dict[str, str] = {}
        self.variant: dict = {}
        self._build()

    # --------------------------------------------------------------- build
    def _build(self) -> None:
        m, c, k, rng = self.model, self.country, self.carrier, self.rng
        f = self.f

        # ---- build variant: moi profile chon 1 ban ROM that trong catalog
        variants = m.get("build_variants") or []
        if not variants:
            raise ValueError("Model '%s' thieu build_variants" % m["id"])
        want_os = int(self.opts.get("os_major") or 0)
        if want_os:
            variants = [x for x in variants if os_of_variant(x) == want_os] or variants
        v = rng.choice(variants)
        self.variant = v
        build_dt = parse_iso(v["date_utc"])
        epoch = int(build_dt.timestamp())

        f["brand"] = m["brand"]
        f["manufacturer"] = m["manufacturer"]
        f["model"] = m["model"]
        f["device"] = m["device"]
        f["product"] = m["product"]
        f["board"] = m["board"]
        f["soc"] = m["soc"]

        # --- build.prop co ban (lay tu variant, khong random)
        f["release"] = "12"
        f["sdk"] = "32"
        f["id"] = v["build_id"]
        f["type"] = v.get("type", "user")
        f["tags"] = v.get("tags", "release-keys")
        f["user"] = v.get("incremental_user", "jenkins")
        f["host"] = v.get("host", "lineage-build-01")
        f["flavor"] = v.get("flavor", "lineage_%s-%s" % (m["device"], f["type"]))
        f["rom"] = v.get("rom", "lineage-19.1")
        f["security_patch"] = v.get("security_patch", "2023-01-05")
        f["first_api_level"] = str(m.get("first_api_level", 26))
        f["bootloader"] = m["bootloader"]
        f["baseband"] = m["baseband"]

        # incremental kieu build number cua ROM custom: YYYYMMDD.HHMMSS
        f["incremental"] = build_dt.strftime("%Y%m%d.%H%M%S")
        f["PDA"] = f["incremental"]

        off_h = tz_offset(c["timezone"])
        f["date"] = fmt_build_date(build_dt, utc_offset_h=0)   # luon gio UTC
        f["utc"] = str(epoch)

        f["fingerprint"] = "%s/%s/%s:%s/%s/%s:%s/%s" % (
            f["brand"], f["product"], f["device"], f["release"],
            f["id"], f["incremental"], f["type"], f["tags"])
        f["description"] = "%s %s %s %s %s" % (
            f["flavor"], f["release"], f["id"], f["incremental"], f["tags"])
        f["secure"] = "1"
        f["debuggable"] = "0" if f["type"] == "user" else "1"

        # --- locale / timezone
        f["locale"] = c["locale"]
        f["lang"] = c["locale"].split("-")[0]
        f["timezone"] = c["timezone"]

        # --- dinh danh phan cung
        f["serialno"] = gen_serial(rng, m.get("serial_prefix", "R"),
                                   int(m.get("serial_len", 11)))
        f["serialno2"] = f["serialno"]
        # Samsung ro.boot.em.did = 16 hex (ban truoc sinh 64 hex -> bia)
        f["did"] = gen_hex(rng, 16)
        f["ap_serial"] = gen_hex(rng, 8, upper=True)
        f["salt"] = gen_hex(rng, 40)
        # KHONG ghi ro.boot.vbmeta.digest: digest that la hash cua boot image;
        # sinh ngau nhien thi khong khop may that nao -> tu no la dau hieu.
        f["wifimac"] = gen_mac(rng, m.get("oui", []))
        f["bssid"] = gen_bssid(rng, m.get("bssid_ouis", []), f["wifimac"])
        f["wifiname"] = "".join(rng.choice(WIFI_CHARS) for _ in range(9))
        f["gl_vendor"] = m["gpu_vendor"]
        f["gl_renderer"] = m["gpu_renderer"]
        f["gl_version"] = m["gpu_version"]

        # --- SIM / telephony (phai nhat quan: IMSI <-> ICCID <-> so <-> carrier)
        f["imei"] = gen_imei(rng, m["imei_tac"])
        f["meid"] = f["imei"][:14]
        f["mcc"] = k["mcc"]
        f["mnc"] = k["mnc"]
        mccmnc = k["mcc"] + k["mnc"]
        f["sim_operator"] = mccmnc
        f["sim_operator_name"] = k["name"]
        f["iccid"] = gen_iccid(rng, k["iccid_prefix"])
        f["imsi"] = mccmnc + "".join(rng.choice("0123456789") for _ in range(10))
        f["msisdn"] = mccmnc + "".join(rng.choice("0123456789") for _ in range(10))
        pat_prefix, pat_digits = parse_phone_pattern(self.opts.get("phone_prefix") or "",
                                                     c.get("dial", ""))
        if pat_prefix:
            local = pat_prefix + "".join(rng.choice("0123456789")
                                         for _ in range(pat_digits or 6))
            f["phone_number"] = local if local.startswith("0") else "0" + local
            f["phone_msisdn"] = c["dial"] + (local[1:] if local.startswith("0") else local)
        else:
            national = k["phone_prefix"] + "".join(
                rng.choice("0123456789") for _ in range(8))
            f["phone_number"] = "0" + national
            f["phone_msisdn"] = c["dial"] + national

        # --- phan cung tham chieu
        # Uu tien so do THAT tu may (wm size / wm density) thay vi catalog.
        wm = (self.opts.get("wm_size") or "").strip()
        if "x" in wm:
            w, h = wm.split("x", 1)
            f["width"], f["height"] = w.strip(), h.strip()
            f["display_source"] = "do tu may (wm size)"
        else:
            f["width"] = str(m["width"])
            f["height"] = str(m["height"])
            f["display_source"] = "catalog (chua doc duoc wm size)"
        dpi_real = (self.opts.get("wm_density") or "").strip()
        f["dpi"] = dpi_real if dpi_real.isdigit() else str(m["dpi"])
        f["ram_bytes"] = str(int(m["ram_gb"]) * 1024 ** 3)
        f["cores"] = str(m["cores"])

        # --- kernel
        # uname() khong ghi de duoc bang file. Chuoi kernel phai = chuoi ROM dang
        # chay that. Uu tien: gia tri doc tu may (opts['kernel_release_real']),
        # sau do moi den catalog. Khong random moi lan chay.
        kern = m.get("kernel", {})
        kernel_from_catalog = "%s%s" % (kern.get("prefix", "4.9.186"),
                                        kern.get("suffix", ""))
        real = (self.opts.get("kernel_release_real") or "").strip()
        if real and self.opts.get("kernel") != "profile":
            f["kernel_release"] = real
            f["kernel_source"] = "do tu may (uname -r)"
        else:
            f["kernel_release"] = kernel_from_catalog
            f["kernel_source"] = "catalog (%s)" % f["rom"]

        # kernel build time phai TRUOC build date cua ROM va khong duoc
        # "moi hon" hien tai.
        kb = build_dt - datetime.timedelta(days=rng.randint(1, 45),
                                           seconds=rng.randint(0, 86399))
        f["kernel_version"] = "#%d SMP PREEMPT %s %s %02d %02d:%02d:%02d UTC %d" % (
            rng.randint(120, 320), DAY_NAMES[kb.weekday()],
            MONTH_NAMES[kb.month - 1], kb.day, kb.hour, kb.minute, kb.second, kb.year)
        f["kernel_build_dt"] = kb

        # --- uptime: base ~0 de framework khop /proc/uptime that sau reboot.
        # Khai base 10 gio - 3 ngay trong khi /proc/uptime vai phut = mau thuan
        # framework vs native -> dung thu bi bat.
        up_s = max(0, int(self.opts.get("uptime_s") or 0))
        base_ms = up_s * 1000 + rng.randint(0, 20_000)
        f["uptime_base_ms"] = str(base_ms)
        f["realtime"] = str(base_ms + rng.randint(30_000, 900_000))

        # --- GPS trong khu vuc cua quoc gia
        lat = c["lat"] + rng.uniform(-c.get("lat_spread", 0.3), c.get("lat_spread", 0.3))
        lon = c["lon"] + rng.uniform(-c.get("lon_spread", 0.4), c.get("lon_spread", 0.4))
        f["lat"] = "%.9f" % lat
        f["lon"] = "%.9f" % lon
        f["gps_accuracy"] = "%.6f" % rng.uniform(4.0, 22.0)

        # --- webview: version CO DINH theo build variant (lay tu chrome_major),
        # khong random 118-130 moi lan dung (ban truoc: cung 1 ROM ma 5 version).
        major = int(v.get("chrome_major", 112))
        f["webview"] = ("Mozilla/5.0 (Linux; Android %s; %s Build/%s; wv) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 "
                        "Chrome/%d.0.%d.%d Mobile Safari/537.36"
                        % (f["release"], f["model"], f["id"], major,
                           rng.randrange(5000, 6400), rng.randrange(80, 220)))

        # --- thoi diem cai dat app: phai >= build date cua ROM
        install_days = rng.randint(1, 240)
        first = build_dt + datetime.timedelta(days=install_days,
                                              hours=rng.randint(0, 23))
        # khong duoc o tuong lai
        now = datetime.datetime.now(datetime.timezone.utc)
        if first > now:
            first = now - datetime.timedelta(days=rng.randint(1, 30))
        upd = first + datetime.timedelta(days=rng.randint(0, max(1, install_days // 3)),
                                         hours=rng.randint(0, 23))
        if upd > now:
            upd = first
        f["install_first_ms"] = str(int(first.timestamp() * 1000))
        f["install_update_ms"] = str(int(upd.timestamp() * 1000))

        # --- de xuat lai voi profile: co bat phan cung gia hay khong
        self.extra_hardware = bool(self.opts.get("extra_hardware"))
        f["revision"] = str(uuid.UUID(int=rng.getrandbits(128)))

    # ------------------------------------------------------------ render 1
    def props_suffix(self) -> Dict[str, str]:
        """Key duoc thay theo SUFFIX: bat ky khoa nao ket thuc bang chuoi nay."""
        f = self.f
        return {
            ".date": f["date"],
            ".utc": f["utc"],
            ".fingerprint": f["fingerprint"],
            ".id": f["id"],
            ".tags": f["tags"],
            ".type": f["type"],
            ".incremental": f["incremental"],
            ".release": f["release"],
            ".brand": f["brand"],
            ".device": f["device"],
            ".manufacturer": f["manufacturer"],
            ".model": f["model"],
            ".name": f["product"],
            ".user": f["user"],
            ".host": f["host"],
            ".flavor": f["flavor"],
            ".locale": f["locale"],
            ".lang": f["lang"],
            ".product": f["product"],
            ".description": f["description"],
            ".baseband": f["baseband"],
            ".bootloader": f["bootloader"],
            ".serialno": f["serialno"],
            ".serialno2": f["serialno2"],
            ".secure": f["secure"],
            ".debuggable": f["debuggable"],
            ".PDA": f["PDA"],
            ".did": f["did"],
            ".ap_serial": f["ap_serial"],
            ".wifimac": f["wifimac"],
            ".wifiname": f["wifiname"],
            ".bssid": f["bssid"],
        }

    def props_exact(self) -> Dict[str, str]:
        """Key duoc thay theo KHOA CHINH XAC (khong suffix-match)."""
        f = self.f
        return {
            "ro.treble.enabled": "true",
            "ro.build.version.sdk": f["sdk"],
            "ro.build.version.security_patch": f["security_patch"],
            "ro.build.version.preview_sdk": "0",
            "ro.product.first_api_level": f["first_api_level"],
            "ro.vendor.product.first_api_level": f["first_api_level"],
            "ro.product.board": f["board"],
            "ro.system.build.fingerprint": f["fingerprint"],
            "ro.vendor.build.fingerprint": f["fingerprint"],
            "ro.product.name": f["product"],
            "pchanger.timezone": f["timezone"],
            "pchanger.webview": f["webview"],
            "pchanger.gps": "%s %s" % (f["lat"], f["lon"]),
            # ro.boot.vbmeta.digest: KHONG ghi (xem comment trong _build)
        }

    def utils_files(self) -> Dict[str, str]:
        f = self.f
        return {
            "SerialNo": f["serialno"],
            "GLVendor": f["gl_vendor"],
            "GLRender": f["gl_renderer"],
            "GLVersion": f["gl_version"],
            "lat": f["lat"],
            "lon": f["lon"],
            "realtime": f["realtime"],
            "model": f["model"],
            "wifiName": f["wifiname"],
            "BSSID": f["bssid"],
            "wifiMac": f["wifimac"],
            "salt": f["salt"],
            "IMEI": f["imei"],
            "Meid": f["meid"],
            "SimOperator": f["sim_operator"],
            "CountryCode": self.country_code,
            "SimSerial": f["iccid"],
            "SubscriberId": f["imsi"],
            "IccSerialNumber": f["iccid"],
            "PhoneNumber": f["phone_number"],
            "PhoneNumberMsisdn": f["phone_msisdn"],
            "SimOperatorName": f["sim_operator_name"],
        }

    def properties(self) -> str:
        f = self.f
        m = self.model
        bools = lambda v: "true" if v else "false"
        lines = [
            "#Generated by OTIS-PC; profile applied on device, verified separately",
            "#%s" % datetime.datetime.now(datetime.timezone.utc)
                       .strftime("%a %b %d %H:%M:%S UTC %Y"),
            "schema=1",
            "revision=%s" % f["revision"],
            "createdMillis=%d" % int(datetime.datetime.now(
                datetime.timezone.utc).timestamp() * 1000),
            "changeInfo.generated=true",
            "changeInfo.randomize=true",
            "changeInfo.templateVersion=3",
            "changeInfo.strategy=A",
            "hardware.bound=true",
            "hardware.brand=%s" % f["brand"],
            "hardware.model=%s" % f["model"],
            "hardware.product=%s" % f["product"],
            "hardware.device=%s" % f["device"],
            "hardware.cpu=%s" % f["soc"],
            "hardware.soc=%s" % f["soc"],
            "hardware.cores=%s" % f["cores"],
            "hardware.clusters=%s" % m["clusters"],
            "hardware.ram=%s GB" % m["ram_gb"],
            "hardware.api=12 (32)",
            "hardware.firstApiLevel=%s" % f["first_api_level"],
            "hardware.gpu.vendor=%s" % f["gl_vendor"],
            "hardware.gpu.renderer=%s" % f["gl_renderer"],
            "hardware.gpu.version=%s" % f["gl_version"],
            "hardware.resolutionSource=%s" % f["display_source"],
            "display.width=%s" % f["width"],
            "display.height=%s" % f["height"],
            "display.dpi=%s" % f["dpi"],
            "display.enabled=%s" % bools(self.extra_hardware),
            "cpu.enabled=%s" % bools(self.extra_hardware),
            "cpu.coreCount=%s" % f["cores"],
            "cpu.identities=%s" % m["identities"],
            "cpu.maxFrequenciesKHz=%s" % m["max_freqs"],
            "cpu.procAvailable=true",
            "cpu.frequencyAvailable=true",
            "cpu.source=public catalog reference",
            "memory.totalBytes=%s" % f["ram_bytes"],
            "memory.enabled=%s" % bools(self.extra_hardware),
            "memory.reference=nominal model capacity; app API simulation, not measured kernel RAM",
            "kernel.enabled=true",
            "kernel.releaseOnly=true",
            "kernel.release=%s" % f["kernel_release"],
            "kernel.releaseSource=%s" % f["kernel_source"],
            # base ~0: giu uptime framework xap xi /proc/uptime that sau reboot
            "kernel.uptimeBaseMillis=%s" % f["uptime_base_ms"],
            "rom.id=%s" % f["rom"],
            "rom.buildId=%s" % f["id"],
            "rom.buildDate=%s" % f["date"],
            "rom.securityPatch=%s" % f["security_patch"],
            "gps.enabled=true",
            "gps.latitude=%s" % f["lat"],
            "gps.longitude=%s" % f["lon"],
            "gps.accuracy=%s" % f["gps_accuracy"],
            "gps.altitude=%.6f" % self.rng.uniform(3.0, 40.0),
            "gps.speed=%.6f" % self.rng.uniform(0.0, 2.0),
            "gps.bearing=%.6f" % self.rng.uniform(0.0, 360.0),
            "step.enabled=true",
            "step.shared=true",
            "step.base=%d" % self.rng.randint(1200, 6200),
            "step.perSecond=%.6f" % self.rng.uniform(0.6, 1.2),
            "install.enabled=true",
            "install.perPackage=true",
            "install.minDays=7",
            "install.maxDays=30",
            "install.firstMillis=%s" % f["install_first_ms"],
            "install.updateMillis=%s" % f["install_update_ms"],
        ]
        return "\n".join(lines) + "\n"

    # ------------------------------------------------------------- summary
    def summary(self) -> str:
        f = self.f
        return "\n".join([
            "model        : %s %s (%s / %s)" % (f["brand"], f["model"], f["device"], f["soc"]),
            "rom          : %s  build %s  %s" % (f["rom"], f["id"], f["date"]),
            "fingerprint  : %s" % f["fingerprint"],
            "build id     : %s  incremental: %s" % (f["id"], f["incremental"]),
            "security     : patch %s  first_api_level %s" % (f["security_patch"],
                                                             f["first_api_level"]),
            "android      : %s (API %s)  type=%s tags=%s" % (f["release"], f["sdk"],
                                                             f["type"], f["tags"]),
            "IMEI         : %s" % f["imei"],
            "ICCID        : %s" % f["iccid"],
            "IMSI         : %s" % f["imsi"],
            "phone        : %s (MSISDN %s)" % (f["phone_number"], f["phone_msisdn"]),
            "carrier      : %s %s%s" % (f["sim_operator_name"], f["mcc"], f["mnc"]),
            "country      : %s  locale %s  tz %s" % (self.country_code, f["locale"],
                                                     f["timezone"]),
            "wifi mac     : %s  bssid %s  ssid %s" % (f["wifimac"], f["bssid"],
                                                      f["wifiname"]),
            "serial       : %s" % f["serialno"],
            "kernel       : %s  [%s]" % (f["kernel_release"], f["kernel_source"]),
            "kernel build : %s" % f["kernel_version"],
            "uptime base  : %s ms (~0: khop /proc/uptime sau reboot)" % f["uptime_base_ms"],
            "gps          : %s, %s" % (f["lat"], f["lon"]),
        ])


def build_profile(catalog: Catalog, model_id: Optional[str], country_code: str,
                   carrier_name: Optional[str], seed: Optional[int],
                   opts: Optional[dict] = None) -> Profile:
    opts = opts or {}
    code = (country_code or "vn").lower()
    if code not in catalog.countries:
        raise KeyError("Khong ho tro quoc gia '%s'. Co: %s"
                       % (code, ", ".join(sorted(catalog.countries))))
    country = catalog.countries[code]
    rng = random.Random(seed) if seed is not None else random.Random()
    model = catalog.pick_model(model_id, rng,
                               brand=str(opts.get("brand") or ""),
                               model_like=str(opts.get("model_like") or ""),
                               os_major=int(opts.get("os_major") or 0))
    carriers = country["carriers"]
    if carrier_name:
        match = [c for c in carriers if c["name"].lower() == carrier_name.lower()]
        if not match:
            raise KeyError("Nha mang '%s' khong co o %s. Co: %s"
                           % (carrier_name, code, ", ".join(c["name"] for c in carriers)))
        carrier = match[0]
    else:
        carrier = rng.choice(carriers)
    return Profile(model, code, country, carrier, rng, opts)


# ------------------------------------------------------------------- bundle
def write_bundle(prof: Profile, outdir: str) -> dict:
    """Ghi bundle de day sang may: props.map, props.exact, utils/, properties."""
    os.makedirs(outdir, exist_ok=True)
    utils_dir = os.path.join(outdir, "utils")
    os.makedirs(utils_dir, exist_ok=True)

    suffix = prof.props_suffix()
    with open(os.path.join(outdir, "props.map"), "w", encoding="utf-8", newline="\n") as f:
        for k in sorted(suffix):
            v = suffix[k].replace("\n", " ")
            f.write("%s=%s\n" % (k, v))

    exact = prof.props_exact()
    with open(os.path.join(outdir, "props.exact"), "w", encoding="utf-8", newline="\n") as f:
        for k in sorted(exact):
            f.write("%s=%s\n" % (k, exact[k].replace("\n", " ")))

    for name, value in prof.utils_files().items():
        with open(os.path.join(utils_dir, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(str(value))   # KHONG co newline cuoi: ROM doc raw

    props_path = os.path.join(outdir, "PchangerExtra.properties")
    with open(props_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(prof.properties())

    with open(os.path.join(outdir, "profile.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write(prof.summary() + "\n")

    return {
        "dir": outdir,
        "props_map": os.path.join(outdir, "props.map"),
        "props_exact": os.path.join(outdir, "props.exact"),
        "properties": props_path,
        "utils_dir": utils_dir,
    }
