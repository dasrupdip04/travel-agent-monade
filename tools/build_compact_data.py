"""Build data_compact/ from data/ (zero API calls). Keeps every price, Mumbai date, inclusion/exclusion, meal, visa/insurance,
payment/cancellation, GST/TCS and offer rule verbatim; drops day-by-day itineraries, hotel lists, winter/private packages (one line each),
company history, store list and the 44-row listing. Adds 2-3 one-line scenes per package taken from the package's own itinerary.
  python tools/build_compact_data.py   then   python tools/check_compact.py"""
import re, os, shutil
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = open(os.path.join(ROOT, "data", "package_details.md"), encoding="utf-8").read()
SCENES = {
 1: "Scenes: Eiffel Tower 2nd floor, Seine cruise and a Paris city tour; then train to Switzerland for Mt. Titlis and the Jungfraujoch 'Top of Europe' (with Swiss Pass).",
 2: "Scenes: Eiffel Tower 3rd level, a full day at Disneyland Paris, Mt. Titlis; all on one coach tour with a Tour Manager.",
 3: "Scenes: Eiffel Tower 2nd level, Mt. Titlis, Rhine Falls; the budget way to do Paris + Switzerland + Amsterdam.",
 4: "Scenes: Keukenhof tulips (till 9 May) or Madurodam (from 10 May), Eiffel Tower 2nd level with a Seine cruise, Mt. Titlis and Lucerne.",
 5: "Scenes: French Riviera days, Versailles Palace, Eiffel Tower 3rd level, Disneyland Paris, Glacier 3000 and the Golden Pass scenic train.",
 6: "Scenes: London, Versailles, Eiffel Tower 3rd level, Disneyland Paris, Golden Pass train and Jungfraujoch with a champagne lunch (included).",
 7: "Scenes: Swaminarayan Temple, Versailles, Eiffel Tower 3rd level, Lake Lucerne cruise, Jungfraujoch with lunch (included), Lindt Home of Chocolate; Jain/veg food only.",
 8: "Scenes: London Eye and Tower of London, Eiffel Tower 2nd floor with priority access, Mt. Titlis and Jungfraujoch (with Swiss Pass).",
}
ONE_LINE = {
 9: "## 9. Swiss With Paris - Private Journeys (WINTER, customised, private): not for May 2027; about Rs 4,51,800 per adult land-only. Do not offer for May.",
 10: "## 10. Swiss French Magic (WINTER, group): winter departures only (about Rs 2,97,700 per adult); not for May 2027. Do not offer for May.",
}
DROP = ("- **Package code", "- **Rating", "- **Badge", "- **Departure cities", "- **Departure city options", "- **Hotels", "- **Highlights text", "- **Grade / Tour Type")
blocks = re.split(r"(?m)^(?=## )", src); out = []
for b in blocks:
    h = b.split("\n")[0]; m = re.match(r"## (\d+)\.", h)
    if m:
        n = int(m.group(1))
        if n in ONE_LINE: out.append(ONE_LINE[n] + "\n"); continue
        keep, skip = [], False
        for ln in b.split("\n"):
            if ln.startswith("- **Day-by-day itinerary"): skip = True; continue
            if skip and ln.startswith("  - "): continue
            if not ln.startswith("  - "): skip = False
            if ln.startswith(DROP):
                skip = ln.startswith("- **Hotels") or ln.startswith("- **Grade"); continue
            if re.match(r"  - (Standard|Value|Premium) [–-]", ln): continue
            if re.match(r"- \*\*(Hotel|Transfers|Transfers / trains|Sightseeing included)", ln): continue
            ln = re.sub(r" \(was ₹[\d,]+\)", "", ln); ln = re.sub(r", strike-through ₹[\d,]+, \"\d+% OFF\"\. Earn \d+ points\.", ".", ln)
            keep.append(ln)
        out.append("\n".join(keep).rstrip() + "\n- " + SCENES[n] + "\n")
    elif h.startswith("## Thomas Cook company & policy facts"):
        tail = b
        for sec in ("Company background", "Contact / branches", "Forex", "Tour Manager (exact text)"):
            tail = re.sub(r"\*\*" + re.escape(sec) + r"\*\*\n(?:.*\n)*?(?=\n\*\*|\Z)", "", tail)
        out.append(tail.replace("## Thomas Cook company & policy facts", "## Thomas Cook policy facts\n- Thomas Cook India since 1881, CRISIL AA; toll free 1800-2099-100; WhatsApp +91-8879142236; 12 Mumbai stores (Juhu, Lower Parel, Borivali West, Andheri East, Tardeo, Khar West, Chembur...).\n- Forex card: borderless prepaid multicurrency, zero issuance and reload charges (no more detail in the data)."))
    else: out.append(b)
os.makedirs(os.path.join(ROOT, "data_compact"), exist_ok=True)
open(os.path.join(ROOT, "data_compact", "package_facts.md"), "w", encoding="utf-8").write("# Package facts (compact; Mumbai departures, per adult)\n\n" + "\n".join(out))
for f in ("company_facts.md", "custom_trip_builder_flow.md", "flight_fares_15dec.md", "price_guide.md"):
    shutil.copy(os.path.join(ROOT, "data", f), os.path.join(ROOT, "data_compact", f))            # paris_swiss_package_listing.md (44-row listing) is dropped
a = len(src); b2 = len(open(os.path.join(ROOT, "data_compact", "package_facts.md"), encoding="utf-8").read())
tot_old = sum(len(open(p, encoding="utf-8").read()) for p in __import__("glob").glob(os.path.join(ROOT, "data", "*.md")))
tot_new = sum(len(open(p, encoding="utf-8").read()) for p in __import__("glob").glob(os.path.join(ROOT, "data_compact", "*.md")))
print(f"package_details.md {a} -> package_facts.md {b2} chars; all data files {tot_old} -> {tot_new} chars ({100 * tot_new / tot_old:.0f}%)")
