"""SIMULATED N20: quote and charge disagree during a rounding rollout."""
from decimal import ROUND_FLOOR, ROUND_HALF_UP, Decimal

from kasauti.configaccess import get_config
from kasauti.rollout.mixed import verify_mixed
from kasauti.verify.local_replay import snapshot


def _fee(event):
    rounding = get_config("pricing")["fees"]["rounding"]
    modes = {"floor": ROUND_FLOOR, "half_up": ROUND_HALF_UP}
    return str((Decimal(event["amount"]) * Decimal(event["rate"])).quantize(
        Decimal("0.01"), rounding=modes[rounding]))


def price_quote(event, context=None):
    return {"statusCode": 200, "body": {"quote_id": event["quote_id"], "quoted_fee": _fee(event)}}


def charge(event, context=None):
    return {"statusCode": 200, "body": {"quote_id": event["quote_id"], "charged_fee": _fee(event)}}


def fees_match(responses):
    quotes = {}
    charged = False
    for response in responses:
        body = response["body"]
        if "quoted_fee" in body:
            quotes[body["quote_id"]] = body["quoted_fee"]
        if "charged_fee" in body:
            charged = True
            if quotes.get(body["quote_id"]) != body["charged_fee"]:
                return False
    return charged


def run_n20():
    request = {"quote_id": "quote_demo", "amount": "10.00", "rate": "0.0185"}
    result = verify_mixed(
        [[("price_quote", request), ("charge", request)]],
        {"price_quote": price_quote, "charge": charge},
        snapshot("pricing", {"fees": {"rounding": "floor"}}, "old"),
        snapshot("pricing", {"fees": {"rounding": "half_up"}}, "new"),
        {"charged_fee_equals_quoted_fee": fees_match},
    )
    result["label"] = "SIMULATED"
    print("N20 (SIMULATED):", result["verdict"])
    for reason in result["reasons"]:
        print(reason["why"], reason["assignment"])
    return result
