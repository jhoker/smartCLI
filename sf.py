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
import json, os, sys, time, uuid, base64
from datetime import datetime

try:
    import requests
except ImportError:
    sys.exit("pip install requests")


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
    for f in sorted(os.listdir(ACCT)):
        if not f.endswith(".json"):
            continue
        d = jload(os.path.join(ACCT, f), None)
        if not isinstance(d, dict):
            continue
        mdn = d.get("mdn") or f[:-5]
        e = jwt_exp(d.get("sfas_session") or d.get("access_token") or d.get("sfpas_session") or "")
        out.append({"mdn": mdn, "s": d,
                    "left": (e - int(time.time())) if e else -1})
    cur = acct_active()
    out.sort(key=lambda a: (a["mdn"] != cur, a["mdn"]))
    return out


def acct_active():
    return (jload(ACT, {}) or {}).get("mdn")


def save_session(s):
    keys = ("sfas_session", "access_token", "sfpas_session")
    best, be = None, None
    for k in keys:
        v = s.get(k)
        e = jwt_exp(v or "") if isinstance(v, str) else None
        if isinstance(v, str) and v and e is not None and (be is None or e > be):
            best, be = v, e
    if best is None:
        best = next((s.get(k) for k in keys if isinstance(s.get(k), str) and s.get(k)), None)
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



def ensure():
    t = tok()
    if not t:
        return False
    r = remaining()
    if r != -1 and r >= 120:
        return True
    now = time.time()
    key = (sess() or {}).get("mdn") or "-"
    if now - _REFRESH_GUARD.get(key, 0.0) < REFRESH_COOLDOWN:
        return r != -1 and r > 0
    _REFRESH_GUARD[key] = now
    try:
        refresh(quiet=False)
    except Exception as e:
        print(Dm("  refresh error: ") + str(e)[:90])
    t = tok()
    r = remaining()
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
    if ns and ns != tok():
        s = sess()
        s["sfas_session"] = ns
        s["access_token"] = ns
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



def show_quota():
    hdr("KUOTA")
    if not ensure():
        print(Rd("  sesi mati — login dulu (1)"))
        return
    rc, bars, aggr, packs = quota_data(force=True)
    if not rc:
        print(Rd("  gagal ambil data"))
        return
    if packs:
        grouped = {}
        for p in packs:
            nm = (p.get("packName") or "-").split(" #")[0].strip()
            ex = (p.get("exp") or "").strip().split(" ")[0]
            key = (nm, ex) if nm.lower().startswith("masa aktif") else nm
            grouped.setdefault(key, []).append(ex)

        rows = []
        for key, exs in grouped.items():
            nm = key[0] if isinstance(key, tuple) else key
            dts = []
            for d in exs:
                try:
                    dts.append(datetime.strptime(d, "%d/%m/%Y"))
                except Exception:
                    pass
            rows.append((max(dts) if dts else None, nm, len(exs)))
        rows.sort(key=lambda r: (r[0] is None, r[0] or datetime.now()))

        print()
        print(B("  paket aktif ") + Dm("· %d paket · %d baris" % (len(packs), len(rows))))
        hr(54)
        for dt, nm, n in rows:
            short = nm
            if len(short) > 28:
                short = short[:28].rsplit(" ", 1)[0] + "…"
            label = short + (" ×%d" % n if n > 1 else "")
            if not dt:
                print("    " + label.ljust(30) + Dm("—"))
                continue
            left = (dt - datetime.now()).days
            ex = dt.strftime("%d/%m/%Y")
            if left < 0:
                tag = Dm(ex)
            elif left <= 3:
                tag = Rd("%s · %d hari" % (ex, left))
            elif left <= 14:
                tag = Y("%s · %d hari" % (ex, left))
            else:
                tag = Dm(ex)
            print("    " + label.ljust(30) + tag)
        hr(54)
    if bars:
        print()
        print(B("  sisa kuota"))
        for b in bars:
            m = Gh("●") if b.get("status") == 1 else Dm("○")
            line = "    %s %-16s %-13s" % (
                m, (b.get("label") or "")[:16],
                ((b.get("amount") or "") + " " + (b.get("unit") or "")).strip())
            exp = b.get("expDate") or ""
            print((line + " " + Dm(exp)).rstrip() if exp else line.rstrip())
    _bl = {(b.get("label") or "").strip().lower() for b in (bars or [])}
    _bl.discard("")
    aggr = [a for a in (aggr or [])
            if (a.get("label") or a.get("benName") or "").strip().lower() not in _bl]
    if aggr:
        print()
        print(B("  benefit"))
        for a in aggr:
            print(("    %-22s %-10s %s" % ((a.get("label") or a.get("benName") or "")[:22],
                                           a.get("benAmount"),
                                           Dm(a.get("benRemExpDate") or ""))).rstrip())


def _table(rows, page, per=12):
    total = len(rows)
    pages = max(1, (total + per - 1) // per)
    page = max(0, min(page, pages - 1))
    lo, hi = page * per, min(page * per + per, total)

    if not rows:
        print()
        print(Rd("  daftar promo kosong — server nggak jawab"))
        print(Dm("  cek CLOUD[\"base\"] / CLOUD[\"key\"] di script"))
        return

    print()
    print(Dm("  %2s  %10s  %-9s  %s" % ("#", "HARGA", "MASA", "KETERANGAN")))
    print(Dm("  " + "─" * 58))
    for i in range(lo, hi):
        p = rows[i]
        star = ""
        pay = (" " + Gh("Q")) if p.get("pay") == "qris" else ""
        ket = p.get("name") or ""
        print("  %2d  %10s  %-9s  %s%s%s" % (
            i + 1, "Rp" + format(p.get("price") or 0, ","),
            (p.get("validity") or "")[:9], ket[:28].ljust(28), star, pay))
    print(Dm("  " + "─" * 58))
    print(Dm("  %d paket · hal %d/%d" % (total, page + 1, pages)))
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


def cloud_promos():
    if not cloud_on():
        return []
    try:
        j = cloud_get("/promo").json()
        return j.get("promos") or []
    except Exception:
        return []


def cloud_opts(oid, price=0):
    try:
        j = cloud_get("/opts", json={"id": oid, "price": int(price),
                                     "refresh": (sess() or {}).get("refresh_token")}).json()
    except Exception:
        return []
    if not j.get("online"):
        return []
    return [(m.get("group") or "", m.get("method") or "") for m in j.get("methods") or []]


def cloud_qr(oid, price, method="QRIS"):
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
    print(Gh("\n  \u2713 order dibuat ") + Dm("Rp" + format(int(price), ",")))
    link = j.get("link") or ""
    if link:
        print("\n  " + B("QR / link bayar:"))
        print("  " + Cy(link))
    if j.get("expires"):
        print("  %-12s %s (%ss)" % ("expires", j["expires"], j.get("timer")))
    return True


def cloud_buy(price, oid=""):
    s = sess()
    try:
        r = cloud_get("/buy", json={"price": int(price), "id": oid or "",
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
    h.append({"ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
              "mdn": s.get("mdn", ""), "code": "", "price": int(price),
              "ok": ok, "msg": msg[:110]})
    jsave(HIST, h[-300:])
    quota_invalidate()
    return ok


def preset_unli5g28(pk):
    cp = cloud_promos()
    if cp:
        return sorted([{"code": "", "price": int(p.get("price") or 0),
                        "name": p.get("desc") or "", "category": "promo",
                        "sub": "", "validity": p.get("validity") or "",
                        "pay": p.get("pay") or "", "cloud": True,
                        "oid": p.get("id") or "",
                        "desc": "Promo dari server.", "benefits": []}
                       for p in cp if p.get("price")],
                      key=lambda x: x["price"])
    return []


def show_packages():
    hdr("DAFTAR PAKET")
    base = preset_unli5g28(None)
    if not base:
        print(Rd("  daftar promo kosong — server nggak jawab"))
        return
    pays = {(p.get("pay") or "pulsa").strip().lower() for p in base}
    label = "Promo server · " + ("pulsa + QRIS" if "qris" in pays else "pulsa")
    q, page = "", 0

    while True:
        if q:
            toks = [t for t in q.lower().replace(",", "").split() if t]
            rows = [p for p in base if all(
                t in ((p.get("name") or "") + " " + (p.get("code") or "") + " "
                      + str(p.get("price", ""))).lower() for t in toks)]
        else:
            rows = list(base)

        if not rows:
            print(Rd("\n  tidak ada hasil untuk \"%s\"" % q))
            q, page = "", 0
            continue

        print()
        print("  " + Dm(label) + Dm("  ·  %d paket" % len(rows)))
        _table(rows, page)
        print(Dm("  pilih nomor · x kembali · ? bantuan"))
        sel = input("  › ").strip().lower()

        if sel in ("x", "q", ""):
            return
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
            print(Dm("  p / n   halaman         m       beli pakai harga"))
            print(Dm("  v       cek SKU         x       keluar"))
            continue
        if sel == "m":
            v = input("  harga (Rp): ").strip()
            if not v.isdigit() or int(v) <= 0:
                print(Rd("  harga harus angka"))
                continue
            cand = [p for p in base if int(p.get("price") or 0) == int(v)]
            if not cand:
                print(Rd("  nggak ada paket di harga itu"))
                continue
            if len(cand) == 1:
                p = cand[0]
                return buy(p.get("code"), p.get("price"), True, detail=p)
            for i, p in enumerate(cand, 1):
                print("  %d) %-9s %s" % (i, "Rp" + format(p["price"], ","), p["name"]))
            n = input("  nomor: ").strip()
            if not (n.isdigit() and 1 <= int(n) <= len(cand)):
                continue
            p = cand[int(n) - 1]
            return buy(p.get("code"), p.get("price"), True, detail=p)
        if sel == "v":
            c = input("  kode yang mau dicek: ").strip().upper()
            if not c:
                continue
            v = input("  harga (Rp): ").strip()
            if not v.isdigit():
                print(Rd("  harga harus angka"))
                continue
            probe_code(c, int(v))
            continue
        if sel.isdigit():
            i = int(sel) - 1
            if 0 <= i < len(rows):
                p = rows[i]
                return buy(p.get("code"), p.get("price"), True, detail=p)
            print(Rd("  nomor di luar halaman"))
            continue
        print(Rd("  perintah tidak dikenal"))


def probe_code(code, price):
    code = (code or "").strip().upper()
    if not code:
        print(Rd("  kode kosong"))
        return
    if not ensure():
        print(Rd("  sesi mati — login dulu (sf.py)"))
        return
    try:
        rc, _, _, _ = quota_data(force=True)
    except Exception:
        rc = None
    if not isinstance(rc, dict) or not rc:
        print(Rd("  gagal cek saldo — probe dibatalkan"))
        return
    saldo = int(rc.get("balance") or 0)
    if saldo > 0:
        print(Rd("  saldo Rp%s — probe bisa kepotong pulsa, dibatalkan" % format(saldo, ",")))
        return
    s = tok()
    if not s:
        print(Rd("  sesi kosong — login dulu"))
        return

    def _one():
        _, j = req("POST", PURCHASE + "/buy-package-by-balance?buyPackageByBalance",
                   {"id": str(int(time.time() * 1000)), "jsonrpc": "2.0",
                    "method": "buyPackageByBalance",
                    "params": [s, "", "id", "", code, int(price), ""]},
                   {"Authorization": "Session " + s})
        if not isinstance(j, dict):
            return ""
        if j.get("_error"):
            return "ERR " + str(j["_error"])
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
        return str(res.get("msg") or raw or j.get("_text") or "")

    msg = _one()
    if msg.startswith("ERR"):
        print(Rd("  gagal hubungi gateway") + Dm(" — " + msg[4:][:110]))
        return
    if "mencukupi" not in msg:
        time.sleep(2.0)
        msg = _one()
    if "mencukupi" in msg:
        print(Gh("  ✓ VALID") + Dm(" — SKU diterima, cuma saldo kurang"))
    else:
        print(Rd("  ✗ DITOLAK") + Dm(" — " + (msg[:110] or "(tanpa pesan)")))


def buy(code, price=None, confirm=True, detail=None):
    rec = detail or {}
    if not rec.get("cloud"):
        print(Rd("  paket tidak dikenal"))
        return False
    oid = rec.get("oid") or ""
    price = int(price or rec.get("price") or 0)
    if price <= 0:
        print(Rd("  harga tidak valid"))
        return False
    if confirm:
        print()
        print("  " + B(rec.get("name") or "paket"))
        print("  " + Dm("─" * 46))
        print("  %-9s %s" % ("kode", "•••• (di server)"))
        if rec.get("validity"):
            print("  %-9s %s" % ("masa", rec["validity"]))
        if rec.get("category"):
            print("  %-9s %s" % ("tipe", rec["category"]))
        print()
        print("  %-9s %s" % ("harga", "Rp" + format(price, ",")))
        pm = cloud_opts(oid, price)
        pay = (rec.get("pay") or "pulsa").strip().lower()
        print("  " + Dm("─" * 44))
        if pay != "qris":
            print("   1  Pulsa")
        else:
            print("   " + Dm("1  Pulsa · khusus QRIS, nggak bisa"))
        if pm:
            print("   2  Online  " + Dm("· QRIS / e-wallet / VA / kartu"))
        print("   0  Batal")
        a = input("  pilih › ").strip()
        if a in ("", "0", "n"):
            print(Dm("  batal"))
            return False
        if a == "1" and pay == "qris":
            print(Rd("  paket ini cuma bisa lewat QRIS / online"))
            return False
        if a == "2" and pm:
            print()
            for i, (g, meth) in enumerate(pm, 1):
                print("   %d  %-18s %s" % (i, meth, Dm(g)))
            b = input("  metode › ").strip()
            if not b.isdigit() or not (1 <= int(b) <= len(pm)):
                print(Dm("  batal"))
                return False
            return pay_online("", price, pm[int(b) - 1][1], oid)
        if a != "1":
            print(Dm("  batal"))
            return False
    if not ensure():
        print(Rd("  sesi mati — login dulu"))
        return False
    return cloud_buy(price, oid)


def pay_online(code, price, method="QRIS", oid=""):
    if not cloud_on():
        print(Rd("  server belum diset"))
        return False
    if not ensure():
        print(Rd("  sesi mati — login dulu"))
        return False
    return cloud_qr(oid, price, method)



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
    print(Gh("  berhasil! poin %s (delta %s)" % (j.get("points"), j.get("delta"))))
    for v in j.get("voucherDetails") or []:
        print("  voucher: %s" % v.get("title"))


def poin_preset(jwt):
    try:
        j = cloud_get("/v1/poin/preset", json={"jwt": jwt}).json()
    except Exception:
        return []
    if not j.get("ok"):
        print(Dm("  daftar hadiah: %s" % (j.get("message") or "gagal")))
        return []
    rows = j.get("rows") or []
    print()
    print(Dm("  %2s  %-40s %5s %-5s %s" % ("#", "hadiah", "poin", "stok", "status")))
    print(Dm("  " + "─" * 60))
    for x in rows:
        n = int(x.get("n") or 0)
        if x.get("missing"):
            print("  %2d  %s" % (n, Dm("(tidak tersedia)")))
            continue
        tag = Cy("PUNYA") if x.get("owned") else Gh("bisa")
        print("  %2d  %-40s %5s %-5s %s" % (
            n, (x.get("name") or "")[:40], x.get("price"), x.get("stock"), tag))
    return rows


def poin_menu():
    hdr("SmartPoin")
    if not ensure():
        print(Rd("  sesi mati — login dulu (1)"))
        return
    ctx = poin_ctx()
    if not ctx:
        return
    jwt, pts, tier = ctx
    while True:
        print("  %-6s %s" % (Dm("poin"), B(str(pts)) + Dm("  ·  " + str(tier))))
        rows = poin_preset(jwt)
        if not rows:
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
            return
        jwt, pts, tier = ctx


W = 40


def accounts_menu():
    while True:
        hdr("AKUN")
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
            continue
        if c in ("s", "d") and acts:
            n = input("  nomor: ").strip()
            if not n.isdigit() or not (1 <= int(n) <= len(acts)):
                continue
            mdn = acts[int(n) - 1]["mdn"]
            if c == "s":
                acct_switch(mdn)
            else:
                if input("  hapus %s? (YA/n): " % mdn).strip().upper() == "YA":
                    acct_del(mdn)


def favorites():
    while True:
        hdr("FAVORIT")
        fav = jload(FAVS, [])
        if not fav:
            print(Dm("  belum ada favorit"))
        else:
            print(Dm("  %2s  %-11s  %-28s %s" % ("#", "harga", "nama", "id")))
            print(Dm("  " + "─" * 58))
        for i, f in enumerate(fav, 1):
            print("  %2d  %-11s  %-28s %s" %
                  (i, "Rp" + format(f.get("price") or 0, ","),
                   (f.get("name") or "")[:28], Dm(f.get("oid") or "")))
        print()
        print("  " + kt("a", 7) + ("%-16s" % "tambah") + kt("b", 7) +
              ("beli" if fav else "-"))
        print("  " + kt("d", 7) + ("%-16s" % ("hapus" if fav else "-")) +
              kt("0", 7) + "kembali")
        c = input("  › ").strip().lower()
        if c in ("0", "", "x"):
            return
        if c == "a":
            rows = preset_unli5g28(None)
            if not rows:
                print(Rd("  daftar promo kosong — server nggak jawab"))
                continue
            for i, p in enumerate(rows, 1):
                print("  %d) %-9s %s" % (i, "Rp" + format(p["price"], ","), p["name"]))
            n = input("  nomor: ").strip()
            if not n.isdigit() or not (1 <= int(n) <= len(rows)):
                continue
            p = rows[int(n) - 1]
            fav.append({"oid": p["oid"], "price": p["price"], "name": p["name"],
                        "validity": p.get("validity") or "",
                        "pay": p.get("pay") or "",
                        "category": p.get("category") or "promo"})
            jsave(FAVS, fav)
            print(Gh("  ✓ ditambah"))
        elif c == "d":
            n = input("  nomor: ").strip()
            if n.isdigit() and 1 <= int(n) <= len(fav):
                fav.pop(int(n) - 1)
                jsave(FAVS, fav)
                print(Gh("  ✓ dihapus"))
        elif c == "b":
            n = input("  nomor: ").strip()
            if not (n.isdigit() and 1 <= int(n) <= len(fav)):
                continue
            f = fav[int(n) - 1]
            rec = {"cloud": True, "oid": f.get("oid"), "price": f.get("price"),
                   "name": f.get("name"), "validity": f.get("validity") or "28 Hari",
                   "category": f.get("category") or "promo", "pay": f.get("pay") or ""}
            if not rec["pay"]:
                for p in (preset_unli5g28(None) or []):
                    if p.get("oid") == rec["oid"]:
                        rec["pay"] = p.get("pay") or ""
                        rec["validity"] = p.get("validity") or rec["validity"]
                        break
            buy("", rec["price"], True, detail=rec)


def history():
    hdr("RIWAYAT")
    h = jload(HIST, [])
    if not h:
        print(Dm("  belum ada"))
    if h:
        print(Dm("  %2s  %-15s %-11s %s" % ("#", "waktu", "harga", "hasil")))
        print(Dm("  " + "─" * 58))
    for n, it in enumerate(reversed(h[-20:]), 1):
        print("  %2d  %s %-13s %-11s %s" %
              (n, Gh("✓") if it.get("ok") else Rd("✗"),
               (it.get("ts") or "")[5:16],
               "Rp" + format(it.get("price") or 0, ","),
               Dm((it.get("msg") or "")[:32])))
    if h:
        print(Dm("\n  total %d transaksi" % len(h)))


def draw():
    mdn = sess().get("mdn") or "-"
    ok = ensure()          # refresh dulu, biar sisa sesi akurat
    left = remaining()
    left = ("%dm %02ds" % (left // 60, left % 60)) if left > 0 else "habis"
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
    os.system("clear")
    print()
    for line in BANNER:
        print("  " + Cy(line))
    print("  " + Dm("mysf cli") + Dm("  ·  ") + Dm("powered by @enzlupi · 2027"))
    print()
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
    print("   %-2s %s" % ("0", "Keluar"))
    print(Dm("  " + "─" * (W + 2)))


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
        elif c == "3":
            show_packages()
        elif c == "4":
            favorites()
        elif c == "5":
            history()
        elif c == "6":
            poin_menu()
        elif c in ("0", "q"):
            print(Dm("\n  bye\n"))
            return
        else:
            continue
        try:
            input(Dm("\n  [enter] "))
        except EOFError:
            return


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
                print(Rd("  sesi mati — login dulu (sf.py)"))
        elif a and a[0] in ("paket", "packages", "p"):
            if ensure():
                show_packages()
            else:
                print(Rd("  sesi mati — login dulu (sf.py)"))
        elif a and a[0] in ("poin", "point", "pt"):
            if ensure():
                poin_menu()
            else:
                print(Rd("  sesi mati — login dulu (sf.py)"))
        elif a and a[0] in ("help", "-h", "--help", "h"):
            print()
            print(B("  mysf cli") + Dm("  ·  powered by @enzlupi · 2027"))
            print(Dm("  ──────────────────────────────"))
            print("  sf.py            menu")
            print("  sf.py status     status akun")
            print("  sf.py kuota      cek kuota")
            print("  sf.py paket      daftar paket")
            print("  sf.py poin       smartpoin")
            print()
        else:
            main()
    except (KeyboardInterrupt, EOFError):
        print(Dm("\n  batal\n"))
    except requests.RequestException as e:
        print(Rd("\n  jaringan bermasalah — ") + str(e)[:120])
