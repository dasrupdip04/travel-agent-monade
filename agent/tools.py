"""Tool declarations + execution. Baseline behaviour: the four interface actions are emitted exactly as the model
supplied them (no validation yet; validation/gating is Stage 3 work) and end_call ends the call."""
from google.genai import types

S = types.Schema
def _obj(props, req): return S(type="OBJECT", properties=props, required=req)
STR, NUM, BOOL = S(type="STRING"), S(type="NUMBER"), S(type="BOOLEAN")

def declarations():
    fd = types.FunctionDeclaration
    return [types.Tool(function_declarations=[
        fd(name="send_payment_link", description="Send the payment link to the customer on WhatsApp for the package they agreed to book.",
           parameters=_obj({"package_name": STR, "departure_date": STR, "travellers": S(type="INTEGER"),
                            "amount_now_inr": NUM, "total_trip_inr": NUM},
                           ["package_name", "departure_date", "travellers", "amount_now_inr", "total_trip_inr"])),
        fd(name="send_whatsapp_details", description="Send the customer the details of a package on WhatsApp.",
           parameters=_obj({"package_name": STR}, ["package_name"])),
        fd(name="request_callback", description="Arrange a callback for the customer. `when` is when to call (free text); `with_human_expert` is true if a human expert should call.",
           parameters=_obj({"when": STR, "with_human_expert": BOOL}, ["when", "with_human_expert"])),
        fd(name="mark_do_not_call", description="Record that the customer does not want to be called again.",
           parameters=_obj({"reason": STR}, ["reason"])),
        fd(name="end_call", description="End the call. Call this right after saying goodbye. `outcome` is a short label such as booked, callback, not_interested, do_not_call.",
           parameters=_obj({"outcome": STR}, ["outcome"])),
    ])]

WIRE_ACTIONS = {"send_payment_link", "send_whatsapp_details", "request_callback", "mark_do_not_call"}

def _coerce(name, a):
    a = dict(a)
    if name == "send_payment_link":
        for k in ("amount_now_inr", "total_trip_inr"):
            if isinstance(a.get(k), float) and a[k].is_integer(): a[k] = int(a[k])
        if isinstance(a.get("travellers"), float): a["travellers"] = int(a["travellers"])
    return a

async def execute(call, name, args):
    args = _coerce(name, args or {})
    if name in WIRE_ACTIONS:
        await call.send_json({"type": "action", "name": name, "args": args})
        return {"status": "done"}
    if name == "end_call":
        call.request_end(str(args.get("outcome") or "ended"))
        return {"status": "ending"}
    return {"error": f"unknown tool {name}"}
