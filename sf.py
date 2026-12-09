#!/usr/bin/env python3
"""
   ███╗   ███╗██╗   ██╗███████╗███████╗
   ████╗ ████║╚██╗ ██╔╝██╔════╝██╔════╝
   ██╔████╔██║ ╚████╔╝ ███████╗█████╗
   ██║╚██╔╝██║  ╚██╔╝  ╚════██║██╔══╝
   ██║ ╚═╝ ██║   ██║   ███████║██║
   ╚═╝     ╚═╝   ╚═╝   ╚══════╝╚═╝

   mysf cli · single file · termux ready
   powered by @enzlupi · 2027
"""
import json, os, re, sys, time, uuid, base64
from datetime import datetime

try:
    import requests
except ImportError:
    sys.exit("pip install requests")


PROG = os.path.basename(sys.argv[0]) or "sf.py"
UA = "okhttp/4.12.0"
BANNER = [
    "███╗   ███╗██╗   ██╗███████╗███████╗",
    "████╗ ████║╚██╗ ██╔╝██╔════╝██╔════╝",
    "██╔████╔██║ ╚████╔╝ ███████╗█████╗",
    "██║╚██╔╝██║  ╚██╔╝  ╚════██║██╔══╝",
    "██║ ╚═╝ ██║   ██║   ███████║██║",
    "╚═╝     ╚═╝   ╚═╝   ╚══════╝╚═╝",
]
CLOUD = {
    "base": "https://api.enzlepi.web.id",
    "key": os.environ.get("SF_KEY") or "kc_pub_3a8c1f60de94b27c5078e1a3",
}
_B = CLOUD["base"].rstrip("/")

# kode promo lokal — cuma buat nampilin di menu, request tetap pakai id opaque
# kode promo TIDAK ditulis di script — diambil dari server (/codes) saat jalan,
# cuma di memori (nggak disimpan ke disk, nggak dipamerin di output)
PROMO_CODES = []


def _pid(code):
    import hashlib
    return hashlib.sha256(("p:" + code).encode()).hexdigest()[:12]


_CODE_BY_ID = {_pid(c): c for c in PROMO_CODES}


def _code_of(oid):
    return _CODE_BY_ID.get((oid or "").strip().lower(), "")


SFPAS_V4 = _B + "/g/sfpas"
HELLO = _B + "/g/hello"
PURCHASE = _B + "/g/purchase"

HOME = os.path.expanduser("~")
D = os.path.join(HOME, ".sf")
os.makedirs(D, exist_ok=True)
SESS = os.path.join(D, "session.json")
ACCT = os.path.join(D, "accounts")
ACT = os.path.join(D, "active.json")
FAVS = os.path.join(D, "favorites.json")
HIST = os.path.join(D, "history.json")
SNAP = os.path.join(D, "last_snap.json")


def snap_load():
    try:
        with open(SNAP) as f:
            return json.load(f)
    except Exception:
        return {}


def snap_save(d):
    try:
        old = snap_load()
        old.update({k: v for k, v in d.items() if v not in (None, "", "-")})
        with open(SNAP, "w") as f:
            json.dump(old, f)
    except Exception:
        pass


def normloc(v):
    v = " ".join(str(v or "").split())
    return "-" if v.lower() in ("", "-", "null", "none", "undefined") else v


def _c(s, n):
    return s if not sys.stdout.isatty() else "\033[%sm%s\033[0m" % (n, s)


B = lambda s: _c(s, "1")
Dm = lambda s: _c(s, "2")
Gh = lambda s: _c(s, "32")
Y = lambda s: _c(s, "33")
Rd = lambda s: _c(s, "31")
Cy = lambda s: _c(s, "36")


def kt(txt, w):
    return Dm("%-*s" % (w, txt))


def hr(n=54):
    print(Dm("─" * n))


def hdr(t):
    print()
    print(B("  " + t))
    hr()


def _clear():
    """Bersihkan layar biar output nggak numpuk (lewati kalau non-tty / SF_NOCLEAR)."""
    try:
        if sys.stdout.isatty() and not os.environ.get("SF_NOCLEAR"):
            os.system("clear")
    except Exception:
        pass


def _pause():
    """Tahan layar sebelum di-clear ulang oleh loop menu."""
    try:
        input(Dm("\n  enter › "))
    except (EOFError, KeyboardInterrupt):
        pass


def jload(p, d):
    try:
        with open(p) as f:
            return json.load(f)
    except Exception:
        return d


def jsave(p, o):
    with open(p, "w") as f:
        json.dump(o, f, indent=1, ensure_ascii=False)
    try:
        os.chmod(p, 0o600)
    except Exception:
        pass


def sess():
    return jload(SESS, {})


def tok():
    s = sess()
    cur = s.get("sfas_session") or s.get("access_token")
    if isinstance(cur, str) and cur and jwt_exp(cur) is None:
        return cur
    cands = [s.get("sfas_session"), s.get("access_token"), s.get("sfpas_session"),
             s.get("session")]
    for c in (s.get("child") or []):
        if isinstance(c, dict):
            cands.append(c.get("session_id"))
    best, be = None, -1
    for c in cands:
        if not isinstance(c, str) or not c:
            continue
        e = jwt_exp(c)
        if e is None:
            continue
        if e > be:
            best, be = c, e
    if best is None:
        best = next((c for c in cands if isinstance(c, str) and c), None)
    return best


def _ensure_acct_dir():
    os.makedirs(ACCT, exist_ok=True)


def acct_path(mdn):
    return os.path.join(ACCT, str(mdn) + ".json")


def acct_list():
    _ensure_acct_dir()
    out = []
    now = int(time.time())
    for f in sorted(os.listdir(ACCT)):
        if not f.endswith(".json"):
            continue
        d = jload(os.path.join(ACCT, f), None)
        if not isinstance(d, dict):
            continue
        mdn = d.get("mdn") or f[:-5]
        t_acct = d.get("sfas_session") or d.get("access_token") or d.get("sfpas_session") or ""
        e = jwt_exp(t_acct)
        if e:
            left = e - now
        elif t_acct and d.get("refreshed_at"):
            rem = SESS_MAX_AGE - (now - int(d.get("refreshed_at") or 0))
            left = rem if rem > 0 else -1
        else:
            left = -1
        out.append({"mdn": mdn, "s": d, "left": left})
    cur = acct_active()
    out.sort(key=lambda a: (a["mdn"] != cur, a["mdn"]))
    return out


def acct_active():
    return (jload(ACT, {}) or {}).get("mdn")


def save_session(s):
    keys = ("sfas_session", "access_token", "sfpas_session")
    # token yang barusan dikirim server (sfas_session == access_token selalu
    # di-set berpasangan oleh login/refresh/quota) itu yang paling fresh.
    cur = s.get("sfas_session") or s.get("access_token") or ""
    best, be = None, None
    for k in keys:
        v = s.get(k)
        e = jwt_exp(v or "") if isinstance(v, str) else None
        if isinstance(v, str) and v and e is not None and (be is None or e > be):
            best, be = v, e
    if best is None:
        best = next((s.get(k) for k in keys if isinstance(s.get(k), str) and s.get(k)), None)
    # token opaque (bukan JWT) tidak punya exp — jangan dikalahkan JWT lama yang
    # exp-nya mungkin sudah lewat. kalau token aktif opaque, pakai itu.
    if cur and jwt_exp(cur) is None and best != cur:
        best = cur
    if best:
        for k in keys:
            s[k] = best
    jsave(SESS, s)
    _ensure_acct_dir()
    m = s.get("mdn")
    if m:
        jsave(acct_path(m), s)
        jsave(ACT, {"mdn": m})
    quota_invalidate()


def acct_switch(mdn):
    d = jload(acct_path(mdn), None)
    if not isinstance(d, dict):
        print(Rd("  akun tidak ditemukan"))
        return False
    jsave(SESS, d)
    jsave(ACT, {"mdn": mdn})
    quota_invalidate()
    print(Gh("  ✓ pindah ke ") + B(mdn))
    return True


def acct_del(mdn):
    p = acct_path(mdn)
    if os.path.exists(p):
        os.remove(p)
        print(Gh("  ✓ dihapus ") + mdn)
    if (snap_load() or {}).get("mdn") == mdn and os.path.exists(SNAP):
        try:
            os.remove(SNAP)
        except Exception:
            pass
    if acct_active() == mdn:
        if os.path.exists(SESS):
            os.remove(SESS)
        if os.path.exists(ACT):
            os.remove(ACT)
    quota_invalidate()


def req(method, url, body=None, extra=None, timeout=30):
    h = {"User-Agent": UA,
         "Content-Type": "application/json; charset=utf-8",
         "Accept": "application/json",
         "X-API-Key": CLOUD["key"],
         "X-Request-Id": str(uuid.uuid4()),
         "X-Requested-With": "com.smartfren"}
    if extra:
        h.update(extra)
    try:
        r = requests.request(method, url, headers=h, json=body, timeout=timeout)
    except requests.Timeout:
        return 0, {"_error": "timeout ke gateway"}
    except requests.RequestException as e:
        return 0, {"_error": (str(e)[:160] or "koneksi gagal")}
    try:
        j = r.json()
    except Exception:
        j = {"_text": (r.text or "")[:300]}
    if not isinstance(j, dict):
        j = {"_data": j}
    j["_http"] = r.status_code
    return r.status_code, j


def jwt_exp(t):
    try:
        p = t.split(".")[1]
        p += "=" * (-len(p) % 4)
        return json.loads(base64.urlsafe_b64decode(p)).get("exp")
    except Exception:
        return None


def remaining():
    e = jwt_exp(tok() or "")
    return int(e - time.time()) if e else -1


_REFRESH_GUARD = {}          # mdn -> ts terakhir refresh
REFRESH_COOLDOWN = 12


def refresh(quiet=True):
    s = sess()
    rt = s.get("refresh_token")
    if not rt:
        if not quiet:
            print(Rd("  tidak ada refresh_token — login ulang"))
        return False
    try:
        code, j = req("POST", SFPAS_V4 + "/signin/refresh-token", body=None,
                      extra={"Authorization": "Bearer " + rt})
    except Exception as e:
        if not quiet:
            print(Rd("  refresh gagal") + Dm(" — " + str(e)[:90]))
        return False
    if not isinstance(j, dict):
        j = {}
    if code != 200:
        if not quiet:
            err = j.get("_error") or j.get("message") or j.get("error") or ""
            print(Rd("  refresh gagal") + Dm(" — HTTP %s %s" % (code, str(err)[:90])))
        return False
    root = (j.get("data") or {})
    d = root.get("result") or root
    if not isinstance(d, dict) or not d.get("session_id"):
        if not quiet:
            print(Rd("  refresh gagal") + Dm(" — sesi tidak kembali"))
        return False
    s["sfas_session"] = d["session_id"]
    s["access_token"] = d["session_id"]
    if d.get("refresh_token"):
        s["refresh_token"] = d["refresh_token"]
    if d.get("mdn"):
        s["mdn"] = d["mdn"]
    s["refreshed_at"] = int(time.time())
    save_session(s)
    if not quiet:
        print(Gh("  ✓ sesi diperpanjang"))
    return True


SESS_MAX_AGE = 1500          # umur maksimum token opaque (25 menit)


def ensure(force_refresh=False):
    t = tok()
    if not t:
        return False
    r = remaining()
    if not force_refresh and r != -1 and r >= 120:
        return True
    s = sess() or {}
    # token opaque (bukan JWT) tidak punya exp — umurnya diukur dari refreshed_at.
    # opaque TANPA refreshed_at (impor bundle / file lama) dianggap mati: pengalaman
    # nyata, token begini hampir selalu sudah ditolak server ("Session Tidak Valid").
    if not force_refresh and r == -1:
        age = time.time() - int(s.get("refreshed_at") or 0)
        if age < SESS_MAX_AGE:
            return True
    now = time.time()
    key = s.get("mdn") or "-"
    if now - _REFRESH_GUARD.get(key, 0.0) < REFRESH_COOLDOWN:
        if r > 0:
            return True
        age = time.time() - int((sess() or {}).get("refreshed_at") or 0)
        return r == -1 and age < SESS_MAX_AGE
    _REFRESH_GUARD[key] = now
    try:
        refresh(quiet=False)
    except Exception as e:
        print(Dm("  refresh error: ") + str(e)[:90])
    t = tok()
    r = remaining()
    if r == -1 and t:
        # token opaque baru — refreshed_at barusan di-set oleh refresh()
        age = time.time() - int((sess() or {}).get("refreshed_at") or 0)
        return age < 120
    return bool(t) and r > 0


def login():
    hdr("LOGIN OTP")
    cur = sess().get("mdn") or ""
    mdn = input("  nomor [%s]: " % (cur or "62xxx")).strip() or cur
    if not mdn:
        print(Rd("  kosong"))
        return
    mdn = mdn.replace("+", "").replace(" ", "").replace("-", "")
    if mdn.startswith("0"):
        mdn = "62" + mdn[1:]

    otok = ""
    try:
        code, j = req("POST", HELLO,
                      {"grant_type": "onboarding", "params": ["string"], "lang": "id"},
                      None, timeout=20)
        if code == 200 and (j.get("data") or {}).get("token"):
            otok = j["data"]["token"]
            print(Gh("  ✓ hello"))
    except Exception:
        pass

    extra = {}
    if otok:
        extra["Authorization"] = "Bearer " + otok

    print(Dm("  minta OTP..."))
    code, j = req("POST", SFPAS_V4 + "/signin/mdn/request", {"mdn": mdn}, extra)
    if code != 200:
        print(Rd("  ✗ gagal minta OTP"))
        print("  " + json.dumps(j)[:180])
        return
    print(Gh("  ✓ OTP dikirim"))

    otp = input("  kode OTP: ").strip()
    if not otp:
        return
    code, j = req("POST", SFPAS_V4 + "/signin/mdn/verify",
                  {"mdn": mdn, "otp": otp}, extra)
    root = (j.get("data") or {})
    d = root.get("result") or root
    if not isinstance(d, dict) or not d.get("session_id"):
        print(Rd("  ✗ verify gagal"))
        print("  " + json.dumps(j)[:220])
        return
    s = {}                      # sesi baru — token akun lama nggak boleh kebawa
    s["sfas_session"] = s["access_token"] = s["sfpas_session"] = d["session_id"]
    if d.get("refresh_token"):
        s["refresh_token"] = d["refresh_token"]
    elif sess().get("mdn") == (d.get("mdn") or mdn):
        s["refresh_token"] = sess().get("refresh_token")
    if otok:
        s["onboarding_token"] = otok
    s["mdn"] = d.get("mdn") or mdn
    s["refreshed_at"] = int(time.time())
    save_session(s)
    print(Gh("  ✓ login sukses") + Dm("  sesi %d char" % len(d["session_id"])))


_QCACHE = {"ts": 0.0, "data": None, "mdn": None}
QUOTA_TTL = 30


def quota_invalidate():
    _ACT["map"], _ACT["ts"], _ACT["mdn"] = {}, 0.0, ""
    _QCACHE["ts"] = 0.0
    _QCACHE["data"] = None
    _QCACHE["mdn"] = None


def quota_data(tries=2, force=False):
    now = time.time()
    cur = (sess() or {}).get("mdn")
    if (not force and _QCACHE["data"] is not None
            and (now - _QCACHE["ts"]) < QUOTA_TTL
            and _QCACHE.get("mdn") == cur):
        return _QCACHE["data"]
    try:
        j = cloud_get("/v1/quota", json={
            "session": tok(),
            "refresh": (sess() or {}).get("refresh_token")}).json()
    except Exception:
        return {}, [], [], []
    if not isinstance(j, dict):
        j = {}
    ns = j.get("session")
    nrt = j.get("refresh") or j.get("refresh_token")
    if (ns and ns != tok()) or (nrt and nrt != (sess() or {}).get("refresh_token")):
        s = sess()
        if ns:
            s["sfas_session"] = ns
            s["access_token"] = ns
        if nrt:
            s["refresh_token"] = nrt
        s["refreshed_at"] = int(time.time())
        save_session(s)
    if not j.get("ok"):
        return {}, [], [], []
    data = (j.get("rc") or {}, j.get("bars") or [],
            j.get("aggr") or [], j.get("packs") or [])
    if data[0]:
        _QCACHE["ts"] = now
        _QCACHE["data"] = data
        _QCACHE["mdn"] = cur
    return data


_ACT = {"ts": 0.0, "map": {}, "mdn": ""}


def active_codes(force=False):
    """peta (nama paket, exp) -> kode paket dari get-active-plan-info."""
    cur = (sess() or {}).get("mdn") or ""
    if _ACT["mdn"] != cur:
        _ACT["map"], _ACT["ts"], _ACT["mdn"] = {}, 0.0, cur
    if not force and _ACT["map"] and time.time() - _ACT["ts"] < 30:
        return _ACT["map"]
    s = tok()
    if not s:
        return _ACT["map"]
    body = {"id": str(int(time.time() * 1000)), "jsonrpc": "2.0",
            "method": "getActivePlanInfo",
            "params": [s, "android", "samsung", "SM-G991B", "13", "MySmartfren",
                       "7.58.0", "0", "1080", "id", "1", "1080x2400"]}
    try:
        _, j = req("POST", _B + "/g/info/get-active-plan-info?getActivePlanInfo",
                   body, {"Authorization": "Session " + s})
        pk = (((j.get("result") or {}).get("data") or {})
              .get("benefits") or {}).get("resultPackages") or []
        m = {}
        for p in pk:
            nm = (p.get("packName") or "").split(" #")[0].strip().lower()
            ex = (p.get("packExpDate") or "").strip()
            c = (p.get("packID") or "").strip()
            if nm and c:
                m[(nm, ex)] = c
                m.setdefault((nm, ex.split(" ")[0]), c)
        if m:
            _ACT["map"], _ACT["ts"] = m, time.time()
            _ACT["mdn"] = cur
    except Exception:
        pass
    return _ACT["map"]


_CAT = {"map": {}, "err": False}


def catalog_load():
    """tarik katalog paket langsung dari server. nol cache, nol json."""
    _CAT["map"], _CAT["err"] = {}, False
    s = tok()
    if not s:
        _CAT["err"] = True
        return _CAT["map"]
    body = {"id": str(int(time.time() * 1000)), "jsonrpc": "2.0",
            "method": "getAvailPackageRev",
            "params": [s, "android", "samsung", "SM-G991B", "13", "MySmartfren",
                       "7.58.0", "0", "1080", "id", "1", "1080x2400"]}
    j = {}
    for attempt in (1, 2):
        try:
            _, j = req("POST", _B + "/g/info/get-avail-package-rev?getAvailPackageRev",
                       body, {"Authorization": "Bearer " + s})
            if ((j.get("result") or {}).get("data") or {}):
                break
        except Exception:
            j = {}
        time.sleep(1.2)
    try:
        d = ((j.get("result") or {}).get("data") or {})
        m = {}

        def walk(o):
            if isinstance(o, dict):
                pid = o.get("PackID") or o.get("packID") or o.get("PackId")
                if isinstance(pid, str) and pid.strip():
                    ket = []
                    for b in (o.get("benefits") or [])[:4]:
                        bn = (b.get("benefitName") or "").strip()
                        bv = (b.get("benefitValue") or "").strip()
                        if bn.lower() in ("masa berlaku",):
                            continue
                        if bn or bv:
                            ket.append((bn + " " + bv).strip())
                    m[pid.strip().upper()] = {
                        "name": o.get("PackName") or o.get("PackName1") or "",
                        "brand": o.get("brand") or "",
                        "tagline": o.get("tagline") or "",
                        "ket": " · ".join(ket)[:90],
                        "price": _rupiah(o.get("price")) or 0,
                        "validity": o.get("filterValidity") or "",
                    }
                for v in o.values():
                    walk(v)
            elif isinstance(o, list):
                for v in o:
                    walk(v)

        walk(d)
        _CAT["map"] = m
        _CAT["err"] = not bool(m)
    except Exception:
        _CAT["err"] = True
    return _CAT["map"]


def catalog_lookup(code):
    code = (code or "").strip().upper()
    if not code:
        return None
    return catalog_load().get(code)


def pkg_detail(code):
    """Harga asli per SKU dari getPackageDetail (endpoint yang dipanggil app).
    Bedanya dengan katalog: katalog cuma 187 SKU publik, getPackageDetail
    jawab entry-gated SKU (CLM/CLMRE) lengkap dengan price/basePrice/discount."""
    code = (code or "").strip().upper()
    if not code:
        return None
    s = tok()
    if not s:
        return None
    body = {"id": 1, "jsonrpc": "2.0", "method": "getPackageDetail",
            "params": [s, "android", "samsung", "SM-G991B", "13", "MySmartfren",
                       "7.58.0", "0", "1080", "id", "1", "1080x2400"],
            "packId": code}
    for attempt in (1, 2):
        try:
            _, j = req("POST", _B + "/g/info/get-package-detail?getPackageDetail",
                       body, {"Authorization": "Bearer " + s,
                              "Sfpas-Session": s})
            res = j.get("result")
            if isinstance(res, str):
                try:
                    res = json.loads(res)
                except Exception:
                    res = {}
            d = (res or {}).get("data")
            if isinstance(d, dict) and d.get("PackID"):
                ket = []
                bens = []
                for b in (d.get("benefits") or []):
                    bn = (b.get("benefitName") or "").strip()
                    bv = (b.get("benefitValue") or "").strip()
                    if bn.lower() == "masa berlaku":
                        continue
                    if bn or bv:
                        ket.append((bn + " " + bv).strip())
                        bens.append((bn, bv))
                return {"code": d.get("PackID"),
                        "name": d.get("PackName") or d.get("PackName1") or "",
                        "ket": " · ".join(ket)[:90],
                        "benefits": bens,
                        "price": _rupiah(d.get("price")) or 0,
                        "basePrice": d.get("basePrice"),
                        "promoPrice": d.get("promoPrice"),
                        "discount": d.get("priceDiscount") or "",
                        "promoTag": d.get("promoTag") or "",
                        "validity": d.get("filterValidity") or "",
                        "tnc": d.get("tncPackage") or "",
                        "desc": d.get("desc") or ""}
        except Exception:
            pass
        time.sleep(1.2)
    return None

_Q_LINE = "  " + "─" * 52


def _trunc(s, width):
    s = " ".join(str(s or "").split())
    if len(s) <= width:
        return s
    cut = s[:max(1, width - 1)]
    if " " in cut and len(cut.rsplit(" ", 1)[0]) >= width // 2:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" .,;:-") + "…"


def _parse_exp(raw):
    s = str(raw or "").strip()
    if not s or s == "-":
        return None
    dpart = s.split(" ")[0]
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(dpart, fmt)
        except ValueError:
            continue
    return None


def _fmt_exp(raw, dt=None):
    if dt is None:
        dt = _parse_exp(raw)
    if not dt:
        s = str(raw or "").strip()
        return Dm(s.split(" ")[0]) if s and s != "-" else Dm("—")
    left = (dt.date() - datetime.now().date()).days
    d_full = dt.strftime("%d/%m/%Y")
    d_short = dt.strftime("%d/%m")
    if left < 0:
        return Dm(d_full)
    if left == 0:
        return Rd("%s (hari ini)" % d_short)
    if left <= 3:
        return Rd("%s (%d hr)" % (d_short, left))
    if left <= 14:
        return Y("%s (%d hr)" % (d_short, left))
    return Dm(d_full)


def _sync_quota_snap(rc):
    if not isinstance(rc, dict) or not rc:
        return
    mdn = (sess() or {}).get("mdn") or "-"
    saldo = "Rp" + format(int(rc.get("balance") or 0), ",")
    st = " ".join(str(rc.get("status") or "-").split("|")[-1].split()) or "-"
    wil = normloc(rc.get("LocationName"))
    fg = rc.get("is5GAvailability")
    fiveg = fg if isinstance(fg, bool) else str(fg).strip().lower() in ("1", "true", "yes", "y")
    snap_save({"mdn": mdn, "saldo": saldo, "st": st, "wil": wil, "fiveg": fiveg})


def _group_packs(packs, plan):
    grouped = {}
    for p in packs:
        nm = (p.get("packName") or "-").split(" #")[0].strip()
        exf = (p.get("exp") or "").strip()
        code = (plan.get((nm.lower(), exf))
                or plan.get((nm.lower(), exf.split(" ")[0])) or "")
        grouped.setdefault((nm, code), []).append(exf)

    rows = []
    for (nm, code), exs in grouped.items():
        dts = [d for d in (_parse_exp(x) for x in exs) if d is not None]
        rows.append((max(dts) if dts else None, nm, len(exs), code))
    rows.sort(key=lambda r: (r[0] is None, r[0] or datetime.now()))
    return rows


def _render_packs(packs, plan):
    rows = _group_packs(packs, plan)
    print()
    print("  " + B("paket aktif") + Dm(" · %d paket · %d baris" % (len(packs), len(rows))))
    print(Dm(_Q_LINE))
    print(Dm("  %-23s %-16s %s" % ("NAMA", "KODE", "BERLAKU")))
    for dt, nm, n, code in rows:
        suffix = " ×%d" % n if n > 1 else ""
        label = _trunc(nm, 22 - len(suffix)) + suffix
        is_promo = code in (PROMO_CODES or [])
        kode = "••••" if (is_promo or not code) else _trunc(code, 15)
        print("  %-23s %s%s" % (label, Dm("%-16s" % kode), _fmt_exp("", dt)))
    print(Dm(_Q_LINE))


def _render_bars(bars):
    print()
    print("  " + B("sisa kuota"))
    print(Dm(_Q_LINE))
    for b in bars:
        dot = Gh("●") if str(b.get("status")) == "1" else Dm("○")
        label = _trunc(b.get("label") or "-", 21)
        amt = "" if b.get("amount") is None else str(b.get("amount")).strip()
        unit = str(b.get("unit") or "").strip()
        val = _trunc((amt + " " + unit).strip() or "-", 13)
        exp = _fmt_exp(b.get("expDate"))
        print(("  %s %-21s %-15s %s" % (dot, label, val, exp)).rstrip())
    print(Dm(_Q_LINE))


def _render_aggr(aggr, bars):
    seen = {(b.get("label") or "").strip().lower() for b in (bars or [])}
    seen.discard("")
    items = [a for a in (aggr or [])
             if (a.get("label") or a.get("benName") or "").strip().lower() not in seen]
    if not items:
        return
    print()
    print("  " + B("benefit"))
    print(Dm(_Q_LINE))
    for a in items:
        label = _trunc(a.get("label") or a.get("benName") or "-", 21)
        amt = "" if a.get("benAmount") is None else str(a.get("benAmount")).strip()
        unit = str(a.get("benUnit") or a.get("unit") or "").strip()
        if unit and unit.lower() not in amt.lower():
            amt = (amt + " " + unit).strip()
        val = _trunc(amt or "-", 13)
        exp = _fmt_exp(a.get("benRemExpDate"))
        print(("  %s %-21s %-15s %s" % (Dm("·"), label, val, exp)).rstrip())
    print(Dm(_Q_LINE))


def show_quota():
    if not ensure():
        _screen_head()
        print("  " + B("KUOTA"))
        print(Rd("  sesi mati — login dulu (1)"))
        return

    _wait("mengambil data kuota…")
    codes_sync(quiet=True)
    rc, bars, aggr, packs = quota_data(force=True)
    plan = active_codes() if packs else {}
    _wait_done()

    if rc:
        _sync_quota_snap(rc)
    _screen_head()
    print("  " + B("KUOTA"))

    if not rc:
        print(Rd("  gagal ambil data"))
        return

    if not packs and not bars and not aggr:
        print(Dm("  tidak ada paket atau kuota aktif"))
        return

    if packs:
        _render_packs(packs, plan)
    if bars:
        _render_bars(bars)
    if aggr:
        _render_aggr(aggr, bars)


def _table(rows, page, per=12):
    total = len(rows)
    pages = max(1, (total + per - 1) // per)
    page = max(0, min(page, pages - 1))
    lo, hi = page * per, min(page * per + per, total)

    if not rows:
        print()
        print(Rd("  daftar promo kosong — server nggak jawab"))
        print(Dm('  cek CLOUD["base"] / CLOUD["key"] di script'))
        return

    print()
    print(Dm("  %2s  %10s  %-7s %s" % ("#", "HARGA", "MASA", "NAMA")))
    for i in range(lo, hi):
        p = rows[i]
        pay = Gh("Q") if p.get("pay") == "qris" else " "
        ket = p.get("name") or ""
        print("  %2d  %10s  %-7s %s %s" % (
            i + 1, "Rp" + format(p.get("price") or 0, ","),
            (p.get("validity") or "")[:7], ket[:40].ljust(40), pay))
    if pages > 1:
        print(Dm("  hal %d/%d · n berlanjut" % (page + 1, pages)))
    return lo, hi, pages


def cloud_on():
    return bool(CLOUD.get("base") and CLOUD.get("key"))


class _Dead:
    status_code = 0
    text = ""

    def json(self):
        return {}


_DEAD_SHOWN = [False]


def cloud_get(path, **kw):
    b = CLOUD["base"].rstrip("/")
    h = {"X-API-Key": CLOUD["key"], "Accept": "application/json"}
    try:
        if "json" in kw:
            h["Content-Type"] = "application/json"
            return requests.post(b + path, headers=h, json=kw["json"], timeout=20)
        return requests.get(b + path, headers=h, timeout=15)
    except Exception:
        if not _DEAD_SHOWN[0]:
            _DEAD_SHOWN[0] = True
            print(Rd("  gateway tidak terjangkau — script ini butuh server hidup"))
        return _Dead()


_PROMO = {"ts": 0.0, "rows": []}


def cloud_promos(force=False):
    if not force and _PROMO["rows"] and time.time() - _PROMO["ts"] < 15:
        return _PROMO["rows"]
    if not cloud_on():
        return []
    try:
        j = cloud_get("/promo").json()
        rows = j.get("promos") or []
        if rows:
            _PROMO["rows"], _PROMO["ts"] = rows, time.time()
        return rows or _PROMO["rows"]
    except Exception:
        return _PROMO["rows"]


CODES_FILE = os.path.join(D, "codes.json")
_CODES_STATE = {"synced": False}


def _apply_codes(src):
    """Pasang daftar kode ke PROMO_CODES + map id, kembalikan jumlah valid."""
    global PROMO_CODES, _CODE_BY_ID
    src = [str(c).strip().upper() for c in (src or []) if str(c).strip()]
    if not src:
        return 0
    PROMO_CODES = src
    _CODE_BY_ID = {_pid(c): c for c in PROMO_CODES}
    return len(PROMO_CODES)


def codes_load():
    """Muat kode dari env / cache / promos.json lokal."""
    src = []
    env = os.environ.get("SF_CODES") or ""
    if env.strip():
        src = [x for x in env.split(",") if x.strip()]
    # sengaja nggak baca file lokal — kode cuma boleh datang dari server / env
    if src:
        merged = list(PROMO_CODES)
        for c in src:
            c = str(c).strip().upper()
            if c and c not in merged:
                merged.append(c)
        return _apply_codes(merged)
    return len(PROMO_CODES)


def codes_sync(force=False, quiet=True):
    """Ambil kode dari Worker /codes; cocokkan ke id /promo; simpan cache."""
    if _CODES_STATE["synced"] and not force:
        return len(PROMO_CODES)
    _CODES_STATE["synced"] = True
    ids = {str(p.get("id") or "") for p in cloud_promos()}
    if not ids:
        return len(PROMO_CODES)
    got = []
    j = None
    try:
        j = cloud_get("/codes").json()
    except Exception:
        j = None
    for c in (j or {}).get("codes") or []:
        c = str(c).strip().upper()
        if c and _pid(c) in ids:
            got.append(c)
    if got:
        n = _apply_codes(got)          # di memori saja — nggak ditulis ke disk
        if not quiet:
            print(Gh("  ✓ kode sinkron dari server: ") + Dm("%d kode" % n))
        return n
    left = len(ids - set(_CODE_BY_ID))
    if left and not quiet:
        print(Rd("  %d paket belum ada kodenya" % left)
              + Dm(" — server belum kirim /codes, pakai daftar lokal"))
    elif not quiet:
        print(Gh("  ✓ semua kode cocok ") + Dm("(dari server)"))
    return len(PROMO_CODES)


def cloud_opts(oid, price=0):
    try:
        j = cloud_get("/opts", json={"id": oid, "price": int(price),
                                     "refresh": (sess() or {}).get("refresh_token")}).json()
    except Exception:
        return []
    if not j.get("online"):
        return []
    return [(m.get("group") or "", m.get("method") or "") for m in j.get("methods") or []]


def cloud_qr(oid, price, method="QRIS", code=""):
    _screen_head()
    if not oid and code:
        s = sess()
        t_sess = tok() or ""
        if not t_sess:
            print(Rd("  gagal: sesi kosong — login dulu"))
            return False
        ref = str(int(time.time() * 1000))
        body = {"title": "Beli paket", "store": "MYSF", "mdn": s.get("mdn") or "",
                "reference": ref,
                "goods": [{"code": code, "price": {"currency": "IDR", "value": int(price)},
                           "qty": 1,
                           "extendData": json.dumps({"locationName": "", "productType": ""})}],
                "totalPrice": int(price),
                "payments": [{"method": method, "account": s.get("mdn") or "",
                              "accountName": "", "accountEmail": "",
                              "amount": int(price)}],
                "CustomerToken": "FCM", "personal": {"email": "", "fullName": ""},
                "guidePackage": "", "fees": {"serviceFee": 0},
                "analytics": {"cuid": "", "afid": "", "appid": ""}}
        try:
            r = requests.post(_B + "/g/paggr/order",
                              headers={"X-API-Key": CLOUD["key"],
                                       "Authorization": "Bearer " + t_sess,
                                       "Content-Type": "application/json",
                                       "Accept": "application/json",
                                       "User-Agent": UA},
                              json=body, timeout=25)
            j = r.json()
        except Exception as e:
            print(Rd("  gagal: ") + str(e)[:90])
            return False
        if str(j.get("status")) != "1":
            print(Rd("  gagal: ") + str(j.get("message") or j.get("error") or "")[:150])
            return False
        print(Gh("\n  ✓ order dibuat ") + Dm("Rp" + format(int(price), ",")))
        data = j.get("data") if isinstance(j.get("data"), dict) else {}
        pay = data.get("payments")
        pay = pay if isinstance(pay, list) and pay and isinstance(pay[0], dict) else [{}]
        link = pay[0].get("redirectUrl") or pay[0].get("qrCode") or ""
        if link:
            print("\n  " + B("QR / link bayar:"))
            print("  " + Cy(link))
        if pay[0].get("expiresAt"):
            print("  %-12s %s (%ss)" % ("expires", pay[0]["expiresAt"], pay[0].get("timer")))
        return True
    try:
        j = cloud_get("/v1/qr", json={"id": oid, "price": int(price), "method": method,
                                      "mdn": (sess() or {}).get("mdn") or "",
                                      "refresh": (sess() or {}).get("refresh_token")}).json()
    except Exception as e:
        print(Rd("  gagal: ") + str(e)[:90])
        return False
    if not j.get("ok"):
        print(Rd("  gagal: ") + str(j.get("message") or j.get("error") or "")[:150])
        return False
    print(Gh("\n  ✓ order dibuat ") + Dm("Rp" + format(int(price), ",")))
    link = j.get("link") or ""
    if link:
        print("\n  " + B("QR / link bayar:"))
        print("  " + Cy(link))
    if j.get("expires"):
        print("  %-12s %s (%ss)" % ("expires", j["expires"], j.get("timer")))
    return True


def cloud_buy(price, oid="", raw_code=""):
    _screen_head()
    s = sess()
    try:
        r = cloud_get("/buy", json={"price": int(price), "id": oid or "",
                                    "code": (raw_code or "").strip().upper(),
                                    "session": tok()})
        j = r.json()
    except Exception as e:
        print(Rd("  gagal hubungi server: ") + str(e)[:80])
        return False
    msg = str(j.get("msg") or j.get("error") or "")
    ok = bool(j.get("ok"))
    print()
    print("  " + (Gh("✓ BERHASIL") if ok else Rd("✗ GAGAL")))
    print("  " + msg[:150])
    h = jload(HIST, [])
    saved_code = (raw_code or "").strip().upper()
    if saved_code and not _CODES_STATE["synced"]:
        codes_sync(quiet=True)
    if oid or (saved_code and (saved_code in (PROMO_CODES or []) or _promo_by_code(saved_code))):
        saved_code = "••••"
    h.append({"ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
              "mdn": s.get("mdn", ""),
              "code": saved_code or "••••",
              "price": int(price), "kind": "beli",
              "ok": ok, "msg": msg[:110]})
    jsave(HIST, h[-300:])
    quota_invalidate()
    return ok


def preset_unli5g28(pk):
    cp = cloud_promos()
    if cp:
        rows = []
        for p in cp:
            pr = _rupiah(p.get("price")) or 0
            if pr > 0:
                rows.append({"code": _code_of(p.get("id")), "price": pr,
                             "name": p.get("desc") or "", "category": "promo",
                             "sub": "", "validity": p.get("validity") or "",
                             "pay": p.get("pay") or "", "cloud": True,
                             "oid": p.get("id") or "",
                             "desc": "Promo dari server.", "benefits": []})
        return sorted(rows, key=lambda x: x["price"])
    return []


_PKG_CATS = [("unl5g", "Unlimited 5G"), ("unl", "Unlimited (FUP harian)"),
             ("nonstop", "Kuota Nonstop"), ("spesial", "Kuota Spesial / lainnya")]


def _pkg_cat(p):
    c = (p.get("code") or "").upper()
    n = (p.get("name") or "").upper()
    # 5G = token "5G" yang TIDAK diikuti huruf (biar "5GB"/"0.5GB" kebaca kuota, bukan 5G)
    if re.search(r"5G(?![A-Za-z])", c) or re.search(r"5G(?![A-Za-z])", n):
        return "unl5g"
    if c.startswith(("NS", "KNS")) or "NONSTOP" in n or c.startswith("UNS"):
        return "nonstop"
    if c.startswith("UNL") or n.startswith("UNLIMITED"):
        return "unl"
    return "spesial"


def show_packages():
    codes_sync(quiet=True)
    base = preset_unli5g28(None)
    if not base:
        print(Rd("  daftar promo kosong — server nggak jawab"))
        return
    pays = {(p.get("pay") or "pulsa").strip().lower() for p in base}
    label = "Promo server · " + ("pulsa + QRIS" if "qris" in pays else "pulsa")

    while True:  # pemilih kategori
        _screen_head()
        print("  " + B("DAFTAR PAKET"))
        groups = {}
        for p in base:
            groups.setdefault(_pkg_cat(p), []).append(p)
        print()
        print("  " + Dm(label))
        opts = [(k, lab, len(groups.get(k) or [])) for k, lab in _PKG_CATS]
        opts.append(("semua", "Semua paket", len(base)))
        opts = [x for x in opts if x[2] > 0]
        for i, (k, lab, cnt) in enumerate(opts, 1):
            print("   %d  %-28s %s" % (i, B(lab), Dm("(%d)" % cnt)))
        print(Dm("  pilih nomor · x kembali"))
        sel = input("  › ").strip().lower()
        if sel in ("x", "q", "0", ""):
            return
        if sel.isdigit() and 1 <= int(sel) <= len(opts):
            k = opts[int(sel) - 1][0]
            rows0 = list(base) if k == "semua" else groups.get(k) or []
            if rows0:
                _pkg_list(base, rows0, label,
                          ("Semua paket" if k == "semua" else dict(_PKG_CATS)[k]))
            continue
        print(Rd("  perintah tidak dikenal"))
        _pause()


def _pkg_list(base, rows0, label, catlabel):
    pays = {(p.get("pay") or "pulsa").strip().lower() for p in base}
    lab2 = catlabel + " · " + ("pulsa + QRIS" if "qris" in pays else "pulsa")
    q, page = "", 0

    while True:
        _screen_head()
        if q:
            toks = [t for t in q.lower().replace(",", "").split() if t]
            rows = [p for p in rows0 if all(
                t in ((p.get("name") or "") + " " + (p.get("code") or "") + " "
                      + str(p.get("price", ""))).lower() for t in toks)]
        else:
            rows = list(rows0)

        if not rows:
            print(Rd('\n  tidak ada hasil untuk "%s"' % q))
            _pause()
            q, page = "", 0
            continue

        print()
        print("  " + Dm(lab2 + "  ·  %d paket" % len(rows)))
        _table(rows, page)
        print(Dm("  pilih nomor · a kategori · x kembali · ? bantuan"))
        sel = input("  › ").strip().lower()

        if sel in ("x", "q", ""):
            return
        if sel == "a":
            return              # balik ke loop kategori show_packages() — jangan rekursi
        if sel == "n":
            pages = max(1, (len(rows) + 11) // 12)
            page = min(page + 1, pages - 1)
            continue
        if sel == "p":
            page = max(0, page - 1)
            continue
        if sel.startswith("/"):
            q, page = sel[1:].strip(), 0
            continue
        if sel == "?":
            print()
            print(Dm("  nomor   pilih paket     /teks   cari"))
            print(Dm("  p / n   halaman         m       beli kode manual"))
            print(Dm("  v       cek SKU         a       ganti kategori"))
            print(Dm("  x       keluar"))
            _pause()
            continue
        if sel == "m":
            ok = manual_code()
            if ok is not None:
                _pause()
            return ok
        if sel == "v":
            c = input("  kode yang mau dicek: ").strip().upper()
            if not c:
                continue
            v = input("  harga (Rp): ").strip()
            if not v.isdigit():
                print(Rd("  harga harus angka"))
                _pause()
                continue
            probe_code(c, int(v))
            _pause()
            continue
        if sel.isdigit():
            i = int(sel) - 1
            if 0 <= i < len(rows):
                p = rows[i]
                ok = buy(p.get("code"), p.get("price"), True, detail=p)
                if ok is not None:
                    _pause()
                return ok
            print(Rd("  nomor di luar halaman"))
            _pause()
            continue
        print(Rd("  perintah tidak dikenal"))
        _pause()


def _probe_once(code, price, _retried=False):
    s = tok()
    if not s:
        return "ERR", "sesi kosong"
    try:
        _, j = req("POST", PURCHASE + "/buy-package-by-balance?buyPackageByBalance",
                   {"id": str(int(time.time() * 1000)), "jsonrpc": "2.0",
                    "method": "buyPackageByBalance",
                    "params": [s, "", "id", "", code, int(price), ""]},
                   {"Authorization": "Session " + s})
    except Exception as e:
        return "ERR", str(e)[:120]
    if not isinstance(j, dict):
        return "ERR", "respons bukan JSON"
    if j.get("_error"):
        return "ERR", str(j["_error"])
    res = j.get("result")
    raw = ""
    if isinstance(res, str):
        raw = res
        try:
            res = json.loads(res)
        except Exception:
            res = {}
    if not isinstance(res, dict):
        res = {}
    msg = str(res.get("msg") or raw or j.get("_text") or "")
    low = msg.lower()
    if any(k in low for k in ("session tidak valid", "sesi tidak valid", "invalid session", "sesi berakhir")):
        if not _retried and ensure(force_refresh=True):
            return _probe_once(code, price, _retried=True)
        return "SESS_ERR", msg
    # TERBELI cuma kalau pesannya memang sukses pembelian — bukan sekadar
    # mengandung kata "berhasil" (mis. "pengecekan berhasil, paket tidak ditemukan")
    ok_buy = (re.search(r"(transaksi|pembelian|pembayaran|beli)\s+(paket\s+)?berhasil", low)
              or ("berhasil" in low and "gagal" not in low and "tidak" not in low
                  and "ditemukan" not in low and "salah" not in low))
    if ok_buy:
        return "TERBELI", msg
    if "mencukupi" in low:
        return "VALID", msg
    return "DITOLAK", msg


def _tag(st):
    pad = " " * max(0, 9 - len(st))
    return (Gh("VALID") if st == "VALID" else Rd("DITOLAK")) + pad


def saldo_zero():
    # alias _probe_guard — cek saldo Rp0 sebelum probe, biar nggak dobel implementasi
    return _probe_guard()


def _wait(msg):
    if not sys.stdout.isatty():
        return
    try:
        sys.stdout.write("\r  " + msg + "   ")
        sys.stdout.flush()
    except Exception:
        pass


def _wait_done():
    try:
        sys.stdout.write("\r" + " " * 46 + "\r")
        sys.stdout.flush()
    except Exception:
        pass


def _hist_cek(code, price, st, msg):
    try:
        h = jload(HIST, [])
        c = (code or "").strip().upper()
        if c and not _CODES_STATE["synced"]:
            codes_sync(quiet=True)
        is_promo = bool(c and (c in (PROMO_CODES or []) or _promo_by_code(c)))
        mask = c if (c and not is_promo) else "••••"   # kode promo nggak disimpan
        h.append({"ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                  "mdn": (sess() or {}).get("mdn", ""), "code": mask,
                  "price": int(price), "kind": "cek",
                  "ok": st == "VALID", "msg": (msg or "")[:110]})
        jsave(HIST, h[-300:])
    except Exception:
        pass


def _probe_guard():
    try:
        rc, _, _, _ = quota_data(force=True)
    except Exception:
        rc = None
    if not isinstance(rc, dict) or not rc:
        print(Rd("  gagal cek saldo — probe dibatalkan"))
        return False
    saldo = int(rc.get("balance") or 0)
    if saldo > 0:
        print(Rd("  saldo Rp%s — probe bisa kepotong pulsa, dibatalkan" % format(saldo, ",")))
        return False
    return True


def probe_code(code, price):
    code = (code or "").strip().upper()
    if not code:
        print(Rd("  kode kosong"))
        return
    known = " · dikenal" if code in PROMO_CODES else " · di luar daftar"
    print()
    print("  " + Dm("kode  ") + B("••••") + Dm(known))
    print("  " + Dm("harga ") + "Rp" + format(int(price), ","))
    if not ensure():
        print(Rd("  sesi mati — login dulu (%s)" % PROG))
        return
    if not _probe_guard():
        return
    st, msg = _probe_once(code, price)
    if st in ("ERR", "SESS_ERR"):
        print(Rd("  gagal hubungi gateway") + Dm(" — " + msg[:110]))
        return
    if st == "TERBELI":
        print(Gh("  ⚠ TERBELI") + Dm(" — paket AKTIF, cek getActivePlanInfo"))
        _hist_cek(code, price, st, msg)
        return
    if st != "VALID":
        time.sleep(2.0)
        st, msg = _probe_once(code, price)
    if st == "TERBELI":
        print(Gh("  ⚠ TERBELI") + Dm(" — paket AKTIF, cek getActivePlanInfo"))
        _hist_cek(code, price, st, msg)
    elif st == "VALID":
        print(Gh("  ✓ VALID") + Dm(" — SKU diterima, cuma saldo kurang"))
        _hist_cek(code, price, st, msg)
    else:
        print(Rd("  ✗ DITOLAK") + Dm(" — " + (msg[:110] or "(tanpa pesan)")))
        _hist_cek(code, price, st, msg)


def probe_many(code, prices):
    hdr("PROBE ••••")
    print(Dm("  kode  ") + B("••••") + Dm(" · dikenal" if code in PROMO_CODES else " · di luar daftar"))
    if not ensure():
        print(Rd("  sesi mati — login dulu (%s)" % PROG))
        return
    if not _probe_guard():
        return
    rows = []
    for pr in prices:
        if not ensure():
            print(Rd("  sesi mati di tengah proses — login ulang"))
            return
        st, msg = _probe_once(code, pr)
        if st in ("ERR", "SESS_ERR"):
            print(Rd("  gagal: ") + msg[:90])
            return
        rows.append((int(pr), st, msg))
        time.sleep(2.5)
    print()
    print(Dm("  %10s  %-9s %s" % ("HARGA", "HASIL", "PESAN")))
    print(Dm("  " + "─" * 60))
    for pr, st, msg in rows:
        print("  %10s  %s %s" % ("Rp" + format(pr, ","), _tag(st), msg[:30]))
    print(Dm("  " + "─" * 74))
    try:
        h = jload(HIST, [])
        for pr, st, msg in rows:
            h.append({"ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                      "mdn": (sess() or {}).get("mdn", ""), "code": "••••",
                      "price": pr, "kind": "cek",
                      "ok": st == "VALID", "msg": msg[:110]})
        jsave(HIST, h[-300:])
    except Exception:
        pass


def scan_codes(price, codes):
    hdr("SCAN Rp" + format(int(price), ","))
    codes = [c.strip().upper() for c in codes if c and c.strip()]
    seen, uniq = set(), []
    for c in codes:
        if c not in seen:
            seen.add(c); uniq.append(c)
    if not ensure():
        print(Rd("  sesi mati — login dulu (%s)" % PROG))
        return
    if not _probe_guard():
        return
    print(Dm("  %d kandidat · jeda 2.5s · stop kalau VALID" % len(uniq)))
    print()
    print(Dm("  %2s  %-16s %10s  %-9s %s" % ("#", "KODE", "HARGA", "HASIL", "PESAN")))
    print(Dm("  " + "─" * 74))
    hit = None
    for n, c in enumerate(uniq, 1):
        if not ensure():
            print(Rd("  sesi mati di tengah scan — login ulang"))
            return
        st, msg = _probe_once(c, price)
        if st in ("ERR", "SESS_ERR"):
            print(Rd("  gagal: ") + msg[:80])
            return
        print("  %2d  %-16s %10s  %s %s" % (
            n, c[:16], "Rp" + format(int(price), ","), _tag(st), Dm(msg[:26])))
        _hist_cek(c, price, st, msg)
        if st == "VALID":
            hit = c
            break
        time.sleep(2.5)
    print(Dm("  " + "─" * 74))
    if hit:
        print(Gh("  ✓ KETEMU: %s " % hit) + Dm("· beli: %s kode %s %d" % (PROG, hit, int(price))))
    else:
        print(Dm("  nggak ada yang VALID di harga itu"))


def _promo_by_code(code):
    want = _pid(code)
    for p in cloud_promos():
        if str(p.get("id") or "") == want:
            return p
    return None


def _valid_code(code):
    return 3 <= len(code) <= 32 and all(ch.isalnum() or ch == "_" for ch in code)


_FUP_KEYS = (("mbps", 100), ("batas harian habis", 95), ("kuota habis", 92),
             ("tanpa batasan", 85), ("bonus kuota 4g", 80), ("kuota 4g", 75),
             ("jaringan 5g", 70), ("kecepatan", 60))


def _fup_lines(desc, maks=2):
    """Ambil kalimat FUP/kecepatan/pasca-kuota dari desc getPackageDetail,
    prioritas kalimat yang menyebut kecepatan setelah kuota habis."""
    scored = []
    for part in re.split(r"[;]", desc or ""):
        p = " ".join(part.split()).strip(" .")
        if not p:
            continue
        p = re.sub(r",(?=\S)", ", ", p)                    # "Mbps,setelah" → "Mbps, setelah"
        p = re.sub(r"(?i)^baru[!,]\s*", "", p)             # buang prefix "Baru, "
        low = p.lower()
        sc = max([w for k, w in _FUP_KEYS if k in low] or [0])
        if sc:
            scored.append((sc, p))
    scored.sort(key=lambda x: -x[0])
    return [p for _, p in scored[:maks]]


_TNC_CACHE = {}


def _tnc_text(url):
    """Ambil teks halaman TNC (di-cache per URL, dibersihkan dari tag HTML)."""
    if not url or not isinstance(url, str):
        return ""
    if url in _TNC_CACHE:
        return _TNC_CACHE[url]
    t = ""
    try:
        r = requests.get(url, timeout=15)
        if r.status_code == 200:
            t = re.sub(r"<[^>]+>", " ", r.text)
            t = " ".join(t.split())
    except Exception:
        t = ""
    _TNC_CACHE[url] = t
    return t


def _tnc_fup(url, maks=1):
    """Cari kalimat FUP di TNC: yang penting yang nyebut kuota habis → kecepatan turun."""
    t = _tnc_text(url)
    if not t:
        return []
    cand = []
    for sent in re.split(r"(?<=[.!?])\s+", t):
        low = sent.lower()
        if "mbps" not in low:
            continue
        # wajib konteks FUP/pasca-kuota, bukan marketing "hingga 500 Mbps"
        if not any(k in low for k in ("habis", "kecepatan nyaman", "fup", "penggunaan wajar")):
            continue
        sc = 0
        sc += 4 if "4g" in low else 0
        sc += 3 if "2 mbps" in low or "2mbps" in low else 0
        sc += 2 if "habis" in low else 0
        sc += 1 if "bonus" in low else 0
        s = sent.replace("&nbsp;", " ").replace("&amp;", "&")
        s = re.sub(r"[^\w\s%.,:()/+-]", "", s)             # buang emoji/simbol
        s = " ".join(s.split()).strip(" .:-")
        cand.append((sc, s))
    cand.sort(key=lambda x: -x[0])
    return [s for _, s in cand[:maks]]


def _wrap(s, w=56, maks=2):
    """Bungkus teks ke beberapa baris (maks `maks` baris) tanpa memotong kata."""
    words = (s or "").split()
    out, cur, idx = [], "", 0
    while idx < len(words):
        word = words[idx]
        if not cur:
            cur = word
            idx += 1
        elif len(cur) + 1 + len(word) <= w:
            cur += " " + word
            idx += 1
        else:
            out.append(cur)
            cur = ""
            if len(out) >= maks:
                break
    if cur and len(out) < maks:
        out.append(cur)
    if idx < len(words) and out:
        out[-1] = out[-1][:max(1, w - 1)].rstrip(" .,;:") + "…"
    return out


def _rupiah(v):
    """int aman dari int/float/'35.000'/'50000.0'/None → None kalau nggak bisa diparsing."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        try:
            return int(v)
        except Exception:
            return None
    s = re.sub(r"(?i)^rp\s*", "", str(v).strip())
    if re.fullmatch(r"\d+\.\d{1,2}", s):
        return int(float(s))
    s = re.sub(r",\d{1,2}$", "", s)
    digits = "".join(ch for ch in s if ch.isdigit())
    return int(digits) if digits else None


def manual_code(pre_code="", pre_price=0):
    _screen_head()
    print("  " + B("KODE MANUAL"))
    print(Dm("  masukin kode — langsung tampil nama paket, keterangan, harga"))
    print()
    c = (pre_code or "").strip().upper()
    if c and not _valid_code(c):
        print(Rd("  format salah") + Dm(" — A-Z, 0-9, _ (3-32)"))
        return False
    while not c:
        try:
            c = input("  kode paket: ").strip().upper()
        except (EOFError, KeyboardInterrupt):
            return None
        if c and not _valid_code(c):
            print(Rd("  format salah") + Dm(" — A-Z, 0-9, _ (3-32)"))
            c = ""

    promo = _promo_by_code(c)
    if not promo and not ensure():
        print(Rd("  sesi mati — login dulu (1)"))
        return False
    cat = None
    det = None
    if not promo:
        _wait("narik data paket dari server…")
        det = pkg_detail(c)
        if not det or not det.get("price"):
            cat = catalog_lookup(c)
        _wait_done()
    price = _rupiah(pre_price) or 0
    oid = name = ket = validity = source = ""
    base_price = discount = promo_tag = ""
    if promo:
        oid = str(promo.get("id") or "")
        name = promo.get("desc") or ""
        ket = promo.get("desc") or ""
        validity = promo.get("validity") or ""
        price = price or (_rupiah(promo.get("price")) or 0)
        source = "promo mySF"
    elif det:
        name = det.get("name") or ""
        ket = det.get("ket") or ""
        validity = det.get("validity") or ""
        price = price or (_rupiah(det.get("price")) or 0)
        base_price = det.get("basePrice") or ""
        discount = det.get("discount") or ""
        promo_tag = det.get("promoTag") or ""
        source = "server · getPackageDetail"
    elif cat:
        name = cat.get("name") or ""
        ket = cat.get("ket") or cat.get("tagline") or ""
        validity = cat.get("validity") or ""
        price = price or (_rupiah(cat.get("price")) or 0)
        source = "katalog server"

    if not promo and not det and not cat and _CAT.get("err"):
        print()
        print(Y("  ⚠ katalog server nggak kejawab") + Dm(" — lanjut input harga manual kalau tahu harganya"))

    if not price:
        try:
            v = input("  harga (Rp): ").strip()
        except (EOFError, KeyboardInterrupt):
            return None
        if v.isdigit() and int(v) > 0:
            price = int(v)

    print()
    print("  " + B("KODE ") + Cy("••••"))
    print(Dm("  " + "─" * 52))
    print("  %-10s %s" % ("paket", name or Rd("(nggak ketemu)")))
    if ket and ket != name:
        print("  %-10s %s" % ("ket", ket[:70]))
    if validity:
        print("  %-10s %s" % ("masa", validity))
    print("  %-10s %s" % ("harga", ("Rp" + format(price, ",")) if price else Rd("belum diisi")))
    bp = _rupiah(base_price)
    if bp:
        print("  %-10s %s" % ("harga normal", "Rp" + format(bp, ",")))
    if discount:
        print("  %-10s %s" % ("potongan", discount))
    if promo_tag:
        print("  %-10s %s" % ("promo", promo_tag))
    if not source and not (promo or det or cat):
        source = Rd("server nggak kejawab") if _CAT.get("err") else Rd("nggak ada di katalog/promo")
    print("  %-10s %s" % ("sumber", source or "-"))
    print(Dm("  " + "─" * 52))

    opts = [("1", "Beli"),
            ("2", "Cek ke server (butuh saldo Rp0)"),
            ("3", "Simpan ke favorit"),
            ("0", "Kembali")]
    for k, lab in opts:
        print("   %s  %s" % (k, lab))
    try:
        a = input("  pilih › ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return None
    if a in ("", "0", "x"):
        print(Dm("  batal"))
        return None

    if a == "3":
        if not price:
            print(Rd("  harga belum diisi"))
            return False
        fav = jload(FAVS, [])
        if any(((f.get("code") or "").upper() == c) or (oid and f.get("oid") == oid) for f in fav):
            print(Dm("  kode itu sudah ada di favorit"))
            return False
        fav.append({"oid": oid, "code": "" if oid else c, "price": int(price),
                    "name": name or "kode manual", "validity": validity or "",
                    "pay": "", "category": "manual" if not oid else "promo"})
        jsave(FAVS, fav)
        print(Gh("  ✓ masuk favorit") + Dm(" · ••••"))
        return True

    if a == "2":
        if not ensure():
            print(Rd("  sesi mati — login dulu (%s)" % PROG))
            return False
        if not price:
            print(Rd("  isi harga dulu buat probe"))
            return False
        if not saldo_zero():
            return False
        st, msg = _probe_once(c, price)
        if st in ("ERR", "SESS_ERR"):
            print(Rd("  gagal hubungi server") + Dm(" — " + msg[:100]))
            return False
        print()
        print("  %-18s %9s  %s" % ("••••", "Rp" + format(int(price), ","), _tag(st)))
        print(Dm("  " + (msg[:100] or "(tanpa pesan)")))
        _hist_cek(c, price, st, msg)
        if st != "VALID":
            return False
        try:
            b = input("\n  lanjut beli? (y/n) › ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return None
        if b not in ("y", "ya", "yes"):
            return None

    if a not in ("1", "2"):
        print(Rd("  pilihan nggak dikenal"))
        return False
    if not price:
        print(Rd("  harga belum diisi"))
        return False

    rec = {"cloud": True, "oid": oid, "code": c, "price": int(price),
           "name": name or "paket manual", "validity": validity or "-",
           "ket": ket, "category": "manual", "pay": "",
           "_det": det or {}}
    return buy(c, int(price), True, detail=rec)


def buy(code, price=None, confirm=True, detail=None):
    rec = detail or {}
    if not rec.get("cloud"):
        print(Rd("  paket tidak dikenal"))
        return False
    oid = rec.get("oid") or ""
    raw_code = (rec.get("code") or "").strip().upper()
    if oid and not raw_code and not _CODE_BY_ID:
        codes_sync(quiet=True)
    disp_code = raw_code or _code_of(oid or rec.get("id"))
    price = _rupiah(price) or _rupiah(rec.get("price")) or 0
    if price <= 0:
        print(Rd("  harga tidak valid"))
        return False
    det = rec.get("_det") if isinstance(rec.get("_det"), dict) else {}
    sp = _rupiah(det.get("price")) or 0
    final_price = sp if sp > 0 else int(price)
    if confirm:
        _screen_head()
        if disp_code and not det:
            _wait("narik keterangan paket…")
            try:
                det = pkg_detail(disp_code) or {}
            except Exception:
                det = {}
            _wait_done()
        bens = det.get("benefits") or []
        bp = _rupiah(det.get("basePrice"))
        print()
        print("  " + Dm("─" * 42))
        print("  %-9s %s" % ("nama", (rec.get("name") or "paket")[:46]))
        print("  %-9s %s" % ("harga", "Rp" + format(price, ",")))
        if bp and bp != int(price):
            disc = ("  ·  potongan " + det["discount"]) if det.get("discount") else ""
            print("  %-9s %s" % ("normal", "Rp" + format(bp, ",") + disc))
        if det.get("promoTag"):
            print("  %-9s %s" % ("promo", det["promoTag"]))
        masa = rec.get("validity") or "-"
        if (rec.get("pay") or "").lower() == "qris":
            masa += "  ·  QRIS (pulsa tetap dicoba)"
        print("  %-9s %s" % ("masa", masa))
        print("  " + Dm("─" * 42))
        if bens:
            for i, (bn, bv) in enumerate(bens[:5]):
                line = ((bn + " " + bv).strip() if bv else bn) or "-"
                if i == 0:
                    print("  %-9s %s" % ("ket", line[:56]))
                else:
                    print("  %-9s · %s" % ("", line[:54]))
        elif det.get("ket") or rec.get("ket"):
            print("  %-9s %s" % ("ket", str(det.get("ket") or rec.get("ket"))[:60]))
        fups = _fup_lines(det.get("desc"))
        if not any("mbps" in f.lower() for f in fups):
            turl = det.get("tnc")
            if isinstance(turl, list):
                turl = turl[0] if turl else ""
            if isinstance(turl, dict):
                turl = turl.get("url") or ""
            if not isinstance(turl, str):
                turl = ""
            tambahan = _tnc_fup(turl)
            if tambahan:
                fups = (fups[:1] + tambahan)[:2]
        if not fups:
            for bn, bv in bens:
                if "nonstop" in (((bn or "") + " " + (bv or "")).lower()):
                    fups = ["akses nonstop setelah kuota habis"]
                    break
        first = True
        for f in fups:
            for seg in _wrap(f, 56, 3):
                print("  %-9s %s" % ("fup" if first else "", seg))
                first = False
        sp = _rupiah(det.get("price")) or 0
        if sp and sp != int(price):
            print("  " + Rd("catatan: harga server Rp%s — itu yang dibayar"
                            % format(sp, ",")))
        final_price = sp if sp > 0 else int(price)
        print("  " + Dm("─" * 42))
        pm = cloud_opts(oid, final_price) if oid else []
        row = "  [1] Pulsa"
        if pm:
            row += "   [2] Online · QRIS/e-wallet"
        elif disp_code:
            row += "   [2] Online · QRIS"
        row += "   [0] Batal"
        print(row)
        try:
            a = input("  pilih › ").strip()
        except (EOFError, KeyboardInterrupt):
            return None
        if a in ("", "0", "n"):
            return None
        if a == "2" and not pm and disp_code:
            return pay_online(disp_code, final_price, "QRIS", "")
        if a == "2" and pm:
            _screen_head()
            print()
            print("  " + B(rec.get("name") or "paket") + Dm("  ·  pilih metode"))
            for i, (g, meth) in enumerate(pm, 1):
                print("   %d  %-18s %s" % (i, meth, Dm(g)))
            try:
                b = input("  metode › ").strip()
            except (EOFError, KeyboardInterrupt):
                return None
            if not b.isdigit() or not (1 <= int(b) <= len(pm)):
                return None
            return pay_online("", final_price, pm[int(b) - 1][1], oid)
        if a != "1":
            return None
    if not ensure():
        print(Rd("  sesi mati — login dulu"))
        return False
    return cloud_buy(final_price, oid, raw_code)


def pay_online(code, price, method="QRIS", oid=""):
    if not cloud_on():
        print(Rd("  server belum diset"))
        return False
    _screen_head()
    if not ensure():
        print(Rd("  sesi mati — login dulu"))
        return False
    try:
        a = input("  buat order %s Rp%s? (y/n) › "
                  % (method or "QRIS", format(int(price), ","))).strip().lower()
    except (EOFError, KeyboardInterrupt):
        return None
    if a not in ("y", "ya", "yes"):
        print(Dm("  batal — nggak ada order dibuat"))
        return None
    return cloud_qr(oid, price, method, code)


def poin_ctx():
    try:
        j = cloud_get("/v1/poin", json={"session": tok() or ""}).json()
    except Exception:
        return None
    if not j.get("ok"):
        print(Dm("  smartpoin: %s" % (j.get("message") or "gagal")))
        return None
    return j.get("jwt"), j.get("poin"), j.get("tier")


def poin_claim(jwt, n, rw):
    if not rw:
        print(Dm("  hadiah tidak tersedia"))
        return
    print("  %s" % (rw.get("name") or ""))
    print("  %s poin · stok %s" % (rw.get("price"), rw.get("stock")))
    if input("  klaim? (YA/n): ").strip().upper() != "YA":
        return
    try:
        j = cloud_get("/v1/poin/claim", json={"jwt": jwt, "n": int(n)}).json()
    except Exception as e:
        print(Dm("  gagal: ") + str(e)[:90])
        return
    if (j.get("code") or 500) != 200:
        d = j.get("data") or {}
        if not isinstance(d, dict):
            d = {}
        errs = d.get("errors")
        if isinstance(errs, str):
            first = errs
        else:
            first = (errs or [{}])[0] if isinstance(errs, list) and errs else {}
        if isinstance(first, dict):
            ec = first.get("code", j.get("code"))
            dm = first.get("displayMessage")
        else:
            ec, dm = j.get("code"), first
        if isinstance(dm, dict):
            dm = dm.get("id", "")
        print(Dm("  gagal: %s - %s" % (ec, dm or "")))
        return
    j = j.get("data") or {}
    if not isinstance(j, dict):
        j = {}
    print(Gh("  berhasil! poin %s (delta %s)" % (j.get("points"), j.get("delta"))))
    for v in j.get("voucherDetails") or []:
        if isinstance(v, dict):
            print("  voucher: %s" % v.get("title"))


def poin_codes(jwt):
    """peta nama hadiah -> reward id (buat ditampilin di menu poin)."""
    m = {}
    try:
        d = (cloud_get("/v1/poin/get",
                       json={"jwt": jwt, "path": "/api/v3/rewards?limit=50&page=1"}
                       ).json().get("data") or {})
        for x in d.get("rewards") or []:
            nm = str(x.get("name") or "").strip()
            rid = x.get("id")
            pr = x.get("price")
            if nm and rid is not None:
                m.setdefault((nm, pr), rid)
                m.setdefault(nm, rid)
        # voucher yang sudah dimiliki: sumber rid buat hadiah lama yang nggak ada di katalog
        for page in (1, 2, 3):
            dv = (cloud_get("/v1/poin/get",
                            json={"jwt": jwt,
                                  "path": "/api/v3/vouchers?limit=50&page=%d" % page}
                            ).json().get("data") or {})
            vs = dv.get("vouchers") or []
            for v in vs:
                nm = str(v.get("title") or "").strip()
                rid = v.get("rewardId")
                pr = v.get("points")
                if nm and rid is not None:
                    m.setdefault((nm, pr), rid)
                    m.setdefault(nm, rid)
            if len(vs) < 50:
                break
    except Exception:
        pass
    return m


def poin_preset(jwt):
    try:
        j = cloud_get("/v1/poin/preset", json={"jwt": jwt}).json()
    except Exception:
        return []
    if not j.get("ok"):
        print(Dm("  daftar hadiah: %s" % (j.get("message") or "gagal")))
        return []
    rows = j.get("rows") or []
    cmap = poin_codes(jwt) if rows else {}
    print()
    print(Dm("  %2s  %-8s %-34s %5s %-5s %s" %
             ("#", "KODE", "hadiah", "poin", "stok", "status")))
    print(Dm("  " + "─" * 70))
    for x in rows:
        n = int(x.get("n") or 0)
        nm = str(x.get("name") or "").strip()
        rid = cmap.get((nm, x.get("price")))
        if rid is None:
            rid = cmap.get(nm)
        kode = str(rid) if rid is not None else "—"
        if x.get("missing"):
            print("  %2d  %-8s %s" % (n, kode, Dm("(tidak tersedia)")))
            continue
        tag = Cy("PUNYA") if x.get("owned") else Gh("bisa")
        print("  %2d  %-8s %-34s %5s %-5s %s" % (
            n, kode, (x.get("name") or "")[:34], x.get("price"), x.get("stock"), tag))
    return rows


def poin_menu():
    _screen_head()
    print("  " + B("SmartPoin"))
    if not ensure():
        print(Rd("  sesi mati — login dulu (1)"))
        _pause()
        return
    ctx = poin_ctx()
    if not ctx:
        _pause()
        return
    jwt, pts, tier = ctx
    while True:
        print("  %-6s %s" % (Dm("poin"), B(str(pts)) + Dm("  ·  " + str(tier))))
        rows = poin_preset(jwt)
        if not rows:
            _pause()
            return
        print()
        print("  " + kt("nomor", 7) + ("%-16s" % "klaim") + kt("0", 7) + "kembali")
        c = input("  › ").strip().lower()
        if c in ("", "0", "q", "x"):
            return
        if not c.isdigit():
            print(Rd("  masukkan nomor"))
            continue
        n = int(c)
        if not (1 <= n <= len(rows)):
            print(Rd("  nomor di luar daftar"))
            continue
        rw = rows[n - 1]
        if rw.get("missing"):
            print(Dm("  hadiah tidak tersedia"))
            continue
        if rw.get("owned"):
            print(Dm("  sudah pernah diklaim (max/akun 1)"))
            continue
        poin_claim(jwt, n, rw)
        ctx = poin_ctx()
        if not ctx:
            _pause()
            return
        jwt, pts, tier = ctx


W = 40


def accounts_menu():
    while True:
        _screen_head()
        print("  " + B("AKUN"))
        acts = acct_list()
        cur = acct_active()
        if not acts:
            print(Dm("  belum ada akun tersimpan"))
        else:
            print(Dm("  %2s  %-18s %s" % ("#", "mdn", "sesi")))
            print(Dm("  " + "─" * 44))
        for i, a in enumerate(acts, 1):
            mark = Gh("●") if a["mdn"] == cur else Dm("○")
            left = ("%dm" % (a["left"] // 60)) if a["left"] > 0 else "habis"
            print("  %2d  %s %-16s %s" % (i, mark, a["mdn"], Dm(left)))
        print()
        print("  " + kt("a", 7) + ("%-16s" % "tambah akun") + kt("s", 7) +
              ("pindah" if acts else "-"))
        print("  " + kt("d", 7) + ("%-16s" % "hapus") + kt("0", 7) + "kembali")
        c = input("  › ").strip().lower()
        if c in ("0", "", "x"):
            return
        if c == "a":
            login()
            _pause()
            continue
        if c in ("s", "d") and acts:
            n = input("  nomor: ").strip()
            if not n.isdigit() or not (1 <= int(n) <= len(acts)):
                continue
            mdn = acts[int(n) - 1]["mdn"]
            if c == "s":
                acct_switch(mdn)
                _pause()
            else:
                if input("  hapus %s? (YA/n): " % mdn).strip().upper() == "YA":
                    acct_del(mdn)
                    _pause()


def favorites():
    while True:
        _screen_head()
        print("  " + B("FAVORIT"))
        fav = jload(FAVS, [])
        if not fav:
            print(Dm("  belum ada favorit"))
        else:
            print(Dm("  %2s  %-10s %-16s %-24s %s" %
                     ("#", "harga", "kode", "nama", "sumber")))
            print(Dm("  " + "─" * 74))
        for i, f in enumerate(fav, 1):
            kode = (f.get("code") or "").upper() if f.get("category") == "manual" else ""
            src = "manual" if f.get("category") == "manual" else "promo"
            print("  %2d  %-10s %-16s %-24s %s" %
                  (i, "Rp" + format(f.get("price") or 0, ","),
                   (kode or "••••")[:16], (f.get("name") or "")[:24], Dm(src)))
        print()
        print("  " + kt("a", 7) + ("%-16s" % "tambah promo") + kt("k", 7) + "kode manual")
        print("  " + kt("b", 7) + ("%-16s" % ("beli" if fav else "-")) +
              kt("d", 7) + ("hapus" if fav else "-"))
        print("  " + kt("0", 7) + "kembali")
        c = input("  › ").strip().lower()
        if c in ("0", "", "x"):
            return
        if c == "a":
            rows = preset_unli5g28(None)
            if not rows:
                print(Rd("  daftar promo kosong — server nggak jawab"))
                _pause()
                continue
            for i, p in enumerate(rows, 1):
                print("  %d) %-11s %-16s %s" % (
                    i, "Rp" + format(p["price"], ","), "••••", p["name"]))
            n = input("  nomor: ").strip()
            if not n.isdigit() or not (1 <= int(n) <= len(rows)):
                continue
            p = rows[int(n) - 1]
            kode = p.get("code") or _code_of(p.get("oid"))
            if any(((f.get("code") or "").upper() == (kode or "").upper() and kode)
                   or (p.get("oid") and f.get("oid") == p.get("oid")) for f in fav):
                print(Dm("  sudah ada di favorit"))
                _pause()
                continue
            fav.append({"oid": p["oid"], "code": "", "price": p["price"],
                        "name": p["name"], "validity": p.get("validity") or "",
                        "pay": p.get("pay") or "",
                        "category": p.get("category") or "promo"})
            jsave(FAVS, fav)          # kode promo nggak ikut disimpan
            print(Gh("  ✓ ditambah") + Dm(" · " + (p["name"] or "")[:28]))
            _pause()
        elif c == "k":
            code = input("  kode yang dicari: ").strip().upper()
            if not code:
                continue
            if not _valid_code(code):
                print(Rd("  format salah") + Dm(" — A-Z, 0-9, _ (3-32)"))
                _pause()
                continue
            pr0 = _promo_by_code(code)
            if not pr0 and not ensure():
                print(Rd("  sesi mati — login dulu (1)"))
                _pause()
                continue
            det = None
            ct = None
            if not pr0:
                _wait("narik data paket dari server…")
                det = pkg_detail(code)
                if not det or not det.get("price"):
                    ct = catalog_lookup(code)
                _wait_done()
            price, name, ket, validity, oid, src = 0, "", "", "", "", ""
            base_price = discount = promo_tag = ""
            if pr0:
                price = _rupiah(pr0.get("price")) or 0
                name = pr0.get("desc") or ""
                ket = pr0.get("desc") or ""
                validity = pr0.get("validity") or ""
                oid = str(pr0.get("id") or "")
                src = "promo mySF"
            elif det:
                price = _rupiah(det.get("price")) or 0
                name = det.get("name") or ""
                ket = det.get("ket") or ""
                validity = det.get("validity") or ""
                base_price = det.get("basePrice") or ""
                discount = det.get("discount") or ""
                promo_tag = det.get("promoTag") or ""
                src = "server · getPackageDetail"
            elif ct:
                price = _rupiah(ct.get("price")) or 0
                name = ct.get("name") or ""
                ket = ct.get("ket") or ct.get("tagline") or ""
                validity = ct.get("validity") or ""
                src = "katalog server"
            elif _CAT.get("err"):
                print(Y("  ⚠ katalog server nggak kejawab") + Dm(" — lanjut input harga manual kalau tahu"))
            print()
            print("  " + B("KODE ") + Cy("••••"))
            print(Dm("  " + "─" * 52))
            print("  %-10s %s" % ("paket", name or Rd("(nggak ketemu)")))
            if ket and ket != name:
                print("  %-10s %s" % ("ket", ket[:70]))
            if validity:
                print("  %-10s %s" % ("masa", validity))
            if not price:
                v = input("  harga (Rp): ").strip()
                if not v.isdigit() or int(v) <= 0:
                    print(Rd("  harga harus angka"))
                    _pause()
                    continue
                price = int(v)
            print("  %-10s %s" % ("harga", "Rp" + format(price, ",")))
            bp = _rupiah(base_price)
            if bp:
                print("  %-10s %s" % ("harga normal", "Rp" + format(bp, ",")))
            if discount:
                print("  %-10s %s" % ("potongan", discount))
            if promo_tag:
                print("  %-10s %s" % ("promo", promo_tag))
            print("  %-10s %s" % ("sumber", src or Rd("nggak ada di katalog/promo")))
            print(Dm("  " + "─" * 52))
            print("   1  Tambah ke favorit")
            print("   0  Kembali")
            a = input("  pilih › ").strip().lower()
            if a != "1":
                print(Dm("  batal"))
                _pause()
                continue
            if any(((f.get("code") or "").upper() == code) or (oid and f.get("oid") == oid) for f in fav):
                print(Dm("  kode itu sudah ada di favorit"))
                _pause()
                continue
            fav.append({"oid": oid, "code": "" if oid else code, "price": price,
                        "name": name or "kode manual", "validity": validity,
                        "pay": "", "category": "manual" if not oid else "promo"})
            jsave(FAVS, fav)
            print(Gh("  ✓ masuk favorit") + Dm(" · ••••"))
            _pause()
        elif c == "d":
            n = input("  nomor: ").strip()
            if n.isdigit() and 1 <= int(n) <= len(fav):
                fav.pop(int(n) - 1)
                jsave(FAVS, fav)
                print(Gh("  ✓ dihapus"))
                _pause()
        elif c == "b":
            n = input("  nomor: ").strip()
            if not (n.isdigit() and 1 <= int(n) <= len(fav)):
                continue
            f = fav[int(n) - 1]
            rec = {"cloud": True, "oid": f.get("oid") or "",
                   "code": (f.get("code") or "").upper(),
                   "price": f.get("price"), "name": f.get("name"),
                   "validity": f.get("validity") or "28 Hari",
                   "category": f.get("category") or "promo",
                   "pay": f.get("pay") or ""}
            if not rec["pay"]:
                for p in (preset_unli5g28(None) or []):
                    po = p.get("oid") or ""
                    if po and po == rec["oid"]:
                        rec["pay"] = p.get("pay") or ""
                        rec["validity"] = p.get("validity") or rec["validity"]
                        break
            ok = buy(rec.get("code") or "", rec["price"], True, detail=rec)
            if ok is not None:
                _pause()


def history():
    _screen_head()
    print("  " + B("RIWAYAT"))
    h = jload(HIST, [])
    if not h:
        print(Dm("  belum ada"))
    if h:
        print(Dm("  %2s  %-11s %-18s %9s  %-4s %s" %
                 ("#", "waktu", "kode", "harga", "aksi", "hasil")))
        print(Dm("  " + "─" * 78))
    for n, it in enumerate(reversed(h[-20:]), 1):
        msg = (it.get("msg") or "")
        kind = it.get("kind") or ("cek" if "mencukupi" in msg.lower() else "beli")
        kode = (it.get("code") or "").strip().upper() or "—"
        if kode in (PROMO_CODES or []):
            kode = "••••"
        print("  %2d  %s %-9s %-18s %9s  %-4s %s" %
              (n, Gh("✓") if it.get("ok") else Rd("✗"),
               (it.get("ts") or "")[5:16], kode[:18],
               "Rp" + format(it.get("price") or 0, ","),
               kind, Dm(msg[:24])))
    if h:
        print(Dm("\n  total %d transaksi" % len(h)))


def _screen_head():
    """Banner + ringkasan akun dari cache lokal (tanpa request) buat layar paket."""
    _clear()
    print()
    for line in BANNER:
        print("  " + Cy(line))
    print("  " + Dm("mysf cli") + Dm("  ·  ") + Dm("powered by @enzlupi · 2027"))
    print()
    s = sess()
    mdn = s.get("mdn") or "-"
    c = snap_load()
    same = mdn != "-" and c.get("mdn") == mdn
    saldo = (c.get("saldo") if same and c.get("saldo") else None) or "-"
    st = (c.get("st") if same and c.get("st") else None) or "-"
    wil = normloc(c.get("wil")) if same else "-"
    net = Dm("-")
    if same and isinstance(c.get("fiveg"), bool):
        net = Gh("5G  OK") if c["fiveg"] else Rd("5G  NO")
    t_cur = tok()
    rem = remaining()
    if rem > 0:
        left = "%dm %02ds" % (rem // 60, rem % 60)
    elif t_cur and jwt_exp(t_cur) is None:
        age = int(time.time()) - int(s.get("refreshed_at") or 0)
        rem_op = max(0, SESS_MAX_AGE - age)
        left = ("~%dm %02ds" % (rem_op // 60, rem_op % 60)) if rem_op > 0 else "habis"
    else:
        left = "habis"
    print("  " + Dm("%-9s" % "nomor") + B(mdn))
    print("  " + Dm("%-9s" % "status") + Dm(st))
    print("  " + Dm("%-9s" % "pulsa") + Gh(saldo))
    print("  " + Dm("%-9s" % "wilayah") + Dm(wil))
    print("  " + Dm("%-9s" % "jaringan") + net)
    print("  " + Dm("%-9s" % "sesi") + Dm(left))
    print(Dm("  " + "─" * (W + 2)))


def draw():
    mdn = sess().get("mdn") or "-"
    import io, contextlib
    _buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(_buf):
            ok = ensure()      # refresh dulu, biar sisa sesi akurat
    except Exception:
        ok = False
    _refresh_note = _buf.getvalue().strip()
    rem = remaining()
    if rem > 0:
        left = "%dm %02ds" % (rem // 60, rem % 60)
    elif ok and tok():
        age = int(time.time()) - int((sess() or {}).get("refreshed_at") or 0)
        rem_op = max(0, SESS_MAX_AGE - age)
        left = ("~%dm %02ds" % (rem_op // 60, rem_op % 60)) if rem_op > 0 else "aktif"
    else:
        left = "habis"
    saldo, st, wil, net = "-", "-", "-", Dm("-")
    fiveg = None
    if ok:
        try:
            rc, _, _, _ = quota_data()
            if rc:
                saldo = "Rp" + format(int(rc.get("balance") or 0), ",")
                st = " ".join(str(rc.get("status") or "-").split("|")[-1].split()) or "-"
                wil = normloc(rc.get("LocationName"))
                fiveg = rc.get("is5GAvailability")
                fiveg = str(fiveg).strip().lower() in ("1", "true", "yes", "y") if not isinstance(fiveg, bool) else fiveg
                net = Gh("5G  OK") if fiveg else Rd("5G  NO")
                snap_save({"mdn": mdn, "saldo": saldo, "st": st, "wil": wil, "fiveg": fiveg})
        except Exception:
            pass
    if "-" in (saldo, st, wil):
        c = snap_load()
        if mdn != "-" and c.get("mdn") == mdn:
            saldo = c.get("saldo", saldo) if saldo == "-" else saldo
            st = c.get("st", st) if st == "-" else st
            wil = normloc(c.get("wil")) if wil == "-" else wil
            if fiveg is None and isinstance(c.get("fiveg"), bool):
                net = Gh("5G  OK") if c["fiveg"] else Rd("5G  NO")
    _clear()
    print()
    for line in BANNER:
        print("  " + Cy(line))
    print("  " + Dm("mysf cli") + Dm("  ·  ") + Dm("powered by @enzlupi · 2027"))
    print()
    if _refresh_note and not ok:
        for ln in _refresh_note.splitlines():
            print(Rd("  " + ln))
        print(Dm("  " + "─" * (W + 2)))
    print("  " + Dm("%-9s" % "nomor") + B(mdn))
    print("  " + Dm("%-9s" % "status") + Dm(st))
    print("  " + Dm("%-9s" % "pulsa") + Gh(saldo))
    print("  " + Dm("%-9s" % "wilayah") + Dm(wil))
    print("  " + Dm("%-9s" % "jaringan") + net)
    print("  " + Dm("%-9s" % "sesi") + Dm(left))
    print(Dm("  " + "─" * (W + 2)))
    print("   %-2s %-18s %-2s %s" % ("1", "Akun", "4", "Favorit"))
    print("   %-2s %-18s %-2s %s" % ("2", "Cek kuota", "5", "Riwayat"))
    print("   %-2s %-18s %-2s %s" % ("3", "Daftar paket", "6", "Poin"))
    print("   %-2s %-18s %-2s %s" % ("7", "Kode manual", "0", "Keluar"))
    print(Dm("  " + "─" * (W + 2)))


codes_load()


def main():
    while True:
        draw()
        try:
            c = input("  pilih > ").strip()
        except EOFError:
            print(Dm("\n  bye\n"))
            return
        if c == "1":
            accounts_menu()
        elif c == "2":
            show_quota()
            _pause()
        elif c == "3":
            show_packages()
        elif c == "4":
            favorites()
        elif c == "5":
            history()
            _pause()
        elif c == "6":
            poin_menu()
        elif c == "7":
            manual_code()
            _pause()
        elif c in ("0", "q"):
            print(Dm("\n  bye\n"))
            return


def _help():
    print()
    print(B("  mysf cli") + Dm("  ·  powered by @enzlupi · 2027"))
    print(Dm("  ──────────────────────────────"))
    print("  %s            menu" % PROG)
    print("  %s status     status akun" % PROG)
    print("  %s kuota      cek kuota" % PROG)
    print("  %s paket      daftar paket" % PROG)
    print("  %s poin       smartpoin" % PROG)
    print("  %s kode KODE [harga]       beli pakai kode manual" % PROG)
    print("  %s harga KODE [KODE2 ...]   harga asli dari server" % PROG)
    print("  %s probe KODE 20000 35000   tes beberapa harga" % PROG)
    print("  %s scan 20000 KODE1 KODE2   tes banyak kode sekaligus" % PROG)
    print()


if __name__ == "__main__":
    try:
        a = [x.lower() for x in sys.argv[1:]]
        if a and a[0] in ("status", "s"):
            if ensure():
                j = cloud_get("/v1/status", json={"session": tok()}).json()
                print()
                print("  %-8s %s" % ("mdn", sess().get("mdn") or "-"))
                print("  %-8s %s" % ("status", j.get("status") or "?"))
                print("  %-8s %s" % ("pesan", j.get("msg") or "-"))
                print()
            else:
                print(Rd("sesi mati"))
        elif a and a[0] in ("kuota", "quota", "q"):
            if ensure():
                show_quota()
            else:
                print(Rd("  sesi mati — login dulu (%s)" % PROG))
        elif a and a[0] in ("paket", "packages", "p"):
            if ensure():
                show_packages()
            else:
                print(Rd("  sesi mati — login dulu (%s)" % PROG))
        elif a and a[0] in ("poin", "point", "pt"):
            if ensure():
                poin_menu()
            else:
                print(Rd("  sesi mati — login dulu (%s)" % PROG))
        elif a and a[0] in ("probe", "cek"):
            code = a[1].upper() if len(a) > 1 else ""
            prices = [int(x) for x in a[2:] if x.isdigit() and int(x) > 0]
            if not code or not prices:
                print(Rd("  pakai: %s probe KODE harga1 [harga2 ...]" % PROG))
            elif ensure():
                probe_many(code, prices)
            else:
                print(Rd("  sesi mati — login dulu (%s)" % PROG))
        elif a and a[0] in ("scan", "brute"):
            if len(a) < 3 or not a[1].isdigit() or int(a[1]) <= 0:
                print(Rd("  pakai: %s scan HARGA KODE1 [KODE2 ...]" % PROG))
            elif ensure():
                scan_codes(int(a[1]), a[2:])
            else:
                print(Rd("  sesi mati — login dulu (%s)" % PROG))
        elif a and a[0] in ("kode", "manual", "m"):
            code = a[1].upper() if len(a) > 1 else ""
            harga = int(a[2]) if len(a) > 2 and a[2].isdigit() else 0
            if ensure():
                manual_code(code, harga)
            else:
                print(Rd("  sesi mati — login dulu (%s)" % PROG))
        elif a and a[0] in ("sync", "sinkron", "codes"):
            print()
            print("  " + B("SINKRON KODE"))
            n = codes_sync(force=True, quiet=False)
            ids = {str(p.get("id") or "") for p in cloud_promos()}
            print()
            for oid in _CODE_BY_ID:
                print("  %-16s %s" % ("••••", Dm(oid + ("" if oid in ids else "  (nggak ada di server)"))))
            print(Dm("  %d kode lokal · %d id server" % (len(PROMO_CODES), len(ids))))
            print()
        elif a and a[0] in ("harga", "price", "detail", "detailnya"):
            codes = [x.upper() for x in a[1:]]
            if not codes:
                print(Rd("  pakai: %s harga KODE [KODE2 ...]" % PROG))
            elif ensure():
                for code in codes:
                    d = pkg_detail(code)
                    print()
                    if not d:
                        print("  " + Rd("server nggak kejawab") + Dm(" · ••••"))
                        continue
                    print("  " + B(d.get("name") or "••••"))
                    print(Dm("  " + "─" * 52))
                    print("  %-10s %s" % ("kode", "•••• (dari server)"))
                    if d.get("ket"):
                        print("  %-10s %s" % ("ket", d["ket"][:66]))
                    print("  %-10s %s" % ("harga", "Rp" + format(_rupiah(d.get("price")) or 0, ",")))
                    if d.get("basePrice"):
                        bp = _rupiah(d["basePrice"])
                        if bp:
                            print("  %-10s %s" % ("harga normal", "Rp" + format(bp, ",")))
                    if d.get("discount"):
                        print("  %-10s %s" % ("potongan", d["discount"]))
                    if d.get("promoTag"):
                        print("  %-10s %s" % ("promo", d["promoTag"]))
                    print()
            else:
                print(Rd("  sesi mati — login dulu (%s)" % PROG))
        elif a and a[0] in ("help", "-h", "--help", "h"):
            _help()
        else:
            if a:
                print(Rd("  argumen tidak dikenal: %s" % " ".join(sys.argv[1:])))
                print(Dm("  (tanpa argumen = masuk menu)"))
                _help()
            else:
                main()
    except (KeyboardInterrupt, EOFError):
        print(Dm("\n  batal\n"))
    except requests.RequestException as e:
        print(Rd("\n  jaringan bermasalah — ") + str(e)[:120])
