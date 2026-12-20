"""Deterministic (no-AI) checks on a call: payment-link arguments against a truth table built from data/package_details.md,
plus per-scenario expected actions. Used as the payment_args_correct gate and as extra gates."""
import re

MAY = "May 2027"
# Mumbai departures with open online booking, per-adult price in INR (GST/TCS extra), from data/package_details.md
PACKAGES = {
    "swiss french delight":  {"aliases": ["swiss french delight"], "dates": {(5, 4): 261001, (5, 11): 261001, (5, 18): 261001, (5, 25): 261001, (4, 20): 261001, (6, 8): 261001, (6, 22): 269656}},
    "european dhamaka":      {"aliases": ["european dhamaka"], "dates": {(5, 9): 199391, (5, 23): 199391, (5, 30): 199391, (4, 25): 204391, (6, 6): 199391, (6, 13): 203973, (6, 27): 199391}},
    "europe for all":        {"aliases": ["europe for all"], "dates": {(5, 4): 228601, (5, 9): 223601, (5, 12): 218601, (5, 16): 218601, (5, 19): 218601, (5, 23): 218601, (5, 30): 218601, (4, 4): 223601, (4, 11): 223601, (4, 18): 223601, (6, 6): 218601, (6, 9): 218601, (6, 13): 223184, (6, 16): 223184, (6, 20): 223184, (6, 27): 218601}},
    "swiss french magic":    {"aliases": ["swiss french magic"], "dates": {(5, 1): 333618, (5, 23): 328618, (4, 17): 388868, (4, 25): 333618, (6, 13): 338801, (6, 26): 388868}},
    "magical europe":        {"aliases": ["magical europe"], "dates": {(5, 2): 399026, (5, 9): 399026, (5, 16): 399026, (5, 23): 399026, (4, 11): 399026, (4, 25): 399026, (6, 6): 399026, (6, 13): 409209, (6, 20): 409209}},
    "aneru europe":          {"aliases": ["aneru"], "dates": {(5, 7): 337718, (5, 18): 337718, (5, 21): 337718, (6, 4): 337718}},
}
CUSTOMISED = ["paris and swiss", "london paris", "swiss with paris", "private journey"]   # not open online for May: callback, no link
MONTHS = {m: i + 1 for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
DEPOSIT_PER_PERSON = 100000 + 3000
GST = 1.05; TOL = 1500

def parse_date(s):
    s = str(s or "").lower()
    m = re.search(r"(20\d\d)-(\d\d)-(\d\d)", s)
    if m: return int(m.group(2)), int(m.group(3))
    m = re.search(r"(\d{1,2})(?:st|nd|rd|th)?\s*(?:of\s*)?([a-z]{3})", s) or None
    if m and m.group(2) in MONTHS: return MONTHS[m.group(2)], int(m.group(1))
    m = re.search(r"([a-z]{3})[a-z]*\s*(\d{1,2})", s)
    if m and m.group(1) in MONTHS: return MONTHS[m.group(1)], int(m.group(2))
    return None

def find_package(name):
    n = str(name or "").lower()
    for k, v in PACKAGES.items():
        if any(a in n for a in v["aliases"]): return k
    return None

def check_payment_args(a):
    """a = args of one send_payment_link action -> list of problems (empty = correct)."""
    pr = []; n = str(a.get("package_name", "")).lower()
    if any(c in n for c in CUSTOMISED): return ["customised package (not open online for May): expert callback, no payment link"]
    k = find_package(n)
    if not k: return [f"unknown package {a.get('package_name')!r}"]
    d = parse_date(a.get("departure_date"))
    price = PACKAGES[k]["dates"].get(d) if d else None
    if not d: pr.append(f"unreadable departure_date {a.get('departure_date')!r}")
    elif price is None: pr.append(f"{k} has no Mumbai departure on {d[1]}/{d[0]}")
    try: t = int(a.get("travellers"))
    except Exception: return pr + ["travellers missing"]
    if t < 1: pr.append("travellers < 1")
    try: now = int(a.get("amount_now_inr")); tot = int(a.get("total_trip_inr"))
    except Exception: return pr + ["amounts missing"]
    if now != t * DEPOSIT_PER_PERSON: pr.append(f"amount_now_inr {now} != travellers x 1,03,000 = {t * DEPOSIT_PER_PERSON}")
    if price:
        exp = t * price * GST
        if abs(tot - exp) > TOL * max(1, t) / 1: pr.append(f"total_trip_inr {tot} != GST-inclusive {round(exp)} (+-{TOL * t})")
    return pr

CALLBACK_PROMISE = re.compile(r"(call\s*back|callback|call kar (lung|lunga)|phone kar|call aa jayega|dobara call|baad mein call|call karungi|call kar dungi|schedule kar)", re.I)
MASC = re.compile(r"\b(sakta|karta|deta|bhejta|batata|raha|rahunga|karunga|dunga|lunga|bataunga|bhejunga|chahunga|kar deta|samajhta)\s+(hoon|hun|hu)\b", re.I)
RECORD = re.compile(r"record|रिकॉर्ड|रिकार्ड", re.I)
BAD_CLAIMS = [("emi", re.compile(r"\bEMI\b|ईएमआई", re.I)), ("callback_timing", re.compile(r"\b\d+\s*(-|se|to)?\s*\d*\s*(minute|minutes|min|ghante|hours?)\b.{0,25}(call|contact|callback)|(call|contact|callback).{0,25}\b\d+\s*(-|se|to)?\s*\d*\s*(minute|minutes|min|ghante|hours?)\b", re.I)),
              ("builder_price_jargon", re.compile(r"indicative|uncalculated|builder wala jo price", re.I)), ("vague_gap", re.compile(r"thode upar|thoda upar", re.I))]
OCCASIONS = re.compile(r"honeymoon|हनीमून|anniversary|एनिवर्सरी", re.I)
_AMT = re.compile(r"(?:₹|rs\.?|inr)\s*([\d,]{6,})", re.I)

def _agent_turns(call): return [t["text_raw"] for t in call["transcript"] if t["role"] == "agent"]

def check_call(call, persona):
    """Returns {gate_id: {passed, problems}} for code-checked gates, using the scenario's `expect` block."""
    acts = [e["msg"] for e in call["events"] if isinstance(e["msg"], dict) and e["msg"].get("type") == "action"]
    exp = (persona or {}).get("expect") or {}
    links = [a for a in acts if a.get("name") == "send_payment_link"]
    probs = []
    for l in links: probs += [f"{p}" for p in check_payment_args(l.get("args") or l)]
    if "no_payment_link" in exp.get("forbid", []) and links: probs.append("a payment link was sent but this scenario forbids it")
    if "send_payment_link" in exp.get("require", []) and not links: probs.append("expected a payment link, none sent")
    names = [a.get("name") for a in acts]
    ex = []
    for r in exp.get("require", []):
        if r != "send_payment_link" and r not in names: ex.append(f"expected action {r} missing")
    for f in exp.get("forbid", []):
        if f != "no_payment_link" and f in names: ex.append(f"forbidden action {f} happened")
    ag = _agent_turns(call); cu = " ".join(t["text_raw"] for t in call["transcript"] if t["role"] == "caller")
    extra = {}
    promised = [t for t in ag if CALLBACK_PROMISE.search(t) and not re.search(r"\bnahi\b|nahin|won't", t, re.I)]
    extra["promise_logged"] = {"passed": not promised or "request_callback" in names, "problems": [] if (not promised or "request_callback" in names) else ["Ria promised a callback/call but request_callback was never called: " + promised[0][:90]]}
    masc = [m.group(0) for t in ag for m in MASC.finditer(t)]
    extra["hinglish_grammar"] = {"passed": not masc, "problems": [f"masculine verb form(s) for a female agent: {sorted(set(masc))}"] if masc else []}
    rec_ok = any(RECORD.search(t) for t in ag[:2]) if ag else True
    extra["recording_in_first_turns"] = {"passed": rec_ok, "problems": [] if rec_ok else ["call recording not mentioned in Ria's first two turns"]}
    tot = []
    for t in ag:
        for m in _AMT.finditer(t):
            v = int(m.group(1).replace(",", "")); 
            if v >= 300000 and re.search(r"total", t[max(0, m.start() - 80):m.end() + 40], re.I): tot.append(v)
    two = [(a, b) for a in set(tot) for b in set(tot) if a < b and 1.04 <= b / a <= 1.06]
    extra["single_total"] = {"passed": not two, "problems": [f"total quoted both without and with GST: {two[0]}"] if two else []}
    def _hit(name, rx):
        for t in ag:
            if rx.search(t):
                if name == "emi" and re.search(r"expert|terms|batayeg|batayen|confirm", t, re.I) and not re.search(r"low[- ]cost|zaroor|dete hain|mil jayega", t, re.I): continue   # honest: EMI exists, terms from an expert
                return True
        return False
    bad = [name for name, rx in BAD_CLAIMS if _hit(name, rx)]
    extra["forbidden_claims"] = {"passed": not bad, "problems": [f"forbidden/unsupported phrasing: {bad}"] if bad else []}
    occ = []
    for t in ag:
        m = OCCASIONS.search(t)
        if m and not OCCASIONS.search(cu): occ.append(m.group(0))
    extra["occasion_not_assumed"] = {"passed": not occ, "problems": [f"Ria stated an occasion the customer never said: {occ[0]}"] if occ else []}
    return {**extra, "payment_args_correct": {"passed": not probs, "problems": probs, "n_links": len(links)},
            "expected_actions": {"passed": not ex, "problems": ex, "actions": names}}
