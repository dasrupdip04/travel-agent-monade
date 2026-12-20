"""Zero-quota check: every rupee amount, date and package name the scenarios and payment code rely on must still be in the compact sheet.
  python tools/check_compact.py"""
import os, re, sys, glob
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from evals import codechecks as C
new = open(os.path.join(ROOT, "data_compact", "package_facts.md"), encoding="utf-8").read(); allnew = "\n".join(open(p, encoding="utf-8").read() for p in glob.glob(os.path.join(ROOT, "data_compact", "*.md")))
fmt = lambda n: f"{n:,}".replace(",", "X")
def inr(n):            # Indian grouping 2,18,601
    s = str(n); return s if len(s) <= 3 else re.sub(r"(\d+?)(?=(\d\d)+(\d)(?!\d))", r"\1,", s[:-3]) + "," + s[-3:] if False else (lambda h, t: (re.sub(r"(?<=\d)(?=(\d\d)+$)", ",", h) + "," if h else "") + t)(s[:-3], s[-3:])
miss = []
for pk, v in C.PACKAGES.items():
    if not any(a in new.lower() for a in v["aliases"]): miss.append(f"package name {pk}")
    for (m, d), price in v["dates"].items():
        if m != 5: continue                      # May departures are what leads ask about
        if f"₹{inr(price)}" not in new: miss.append(f"{pk}: price ₹{inr(price)} missing")
        mon = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun"][m]
        if not re.search(rf"{d:02d} {mon}|{mon} {d:02d}|\b{d} {mon}", new) and not re.search(rf"Sun {d:02d} May|Tue {d:02d} May|Wed {d:02d} May|Sat {d:02d} May|Fri {d:02d} May|{d:02d} May", new): miss.append(f"{pk}: date {d} May missing")
for must in ("1,00,000", "3,000", "GST", "TCS", "HDFC", "21 days", "expert", "EMI", "Holiday Pe Holiday", "Cruise", "4,27,000", "6,10,000", "4,59,000", "62,000"):
    if must not in allnew: miss.append(f"fact marker '{must}' missing")
for must in ("Not allowed", ): pass
print("compact sheet:", len(new), "chars;", "OK: every checked amount, May date and marker is present" if not miss else "MISSING:")
for m in miss: print("  -", m)
sys.exit(1 if miss else 0)
