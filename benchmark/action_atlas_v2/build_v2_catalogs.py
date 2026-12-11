"""Build Action Atlas v2 catalogs: primary (Jira+GitHub+Slack), held-out (Stripe+PagerDuty+Twilio), and 2,376-tool full stack."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ATLAS_DIR = ROOT.parent.parent / 'action_atlas'
RAW_DIR = ROOT.parent / 'action_atlas' / 'raw'
sys.path.insert(0, str(ATLAS_DIR))
import ingest

CORE_STRIPE = {
    'STRIPE_GETCUSTOMERS', 'STRIPE_POSTCUSTOMERS', 'STRIPE_GETCUSTOMERSCUSTOMER',
    'STRIPE_POSTPAYMENTINTENTS', 'STRIPE_GETPAYMENTINTENT', 'STRIPE_POSTPAYMENTINTENTSINTENTCANCEL',
    'STRIPE_POSTREFUNDS', 'STRIPE_GETCHARGES', 'STRIPE_GETCHARGESCHARGE',
    'STRIPE_POSTINVOICES', 'STRIPE_GETINVOICES', 'STRIPE_POSTSUBSCRIPTIONS',
}
CORE_PAGERDUTY = {
    'PAGERDUTY_LISTINCIDENTS', 'PAGERDUTY_CREATEINCIDENT', 'PAGERDUTY_GETINCIDENT', 'PAGERDUTY_UPDATEINCIDENT',
    'PAGERDUTY_LISTSERVICES', 'PAGERDUTY_GETSERVICE', 'PAGERDUTY_LISTUSERS', 'PAGERDUTY_GETUSER',
    'PAGERDUTY_LISTESCALATIONPOLICIES', 'PAGERDUTY_LISTONCALLS',
}
CORE_TWILIO = {
    'TWILIO_LISTMESSAGE', 'TWILIO_CREATEMESSAGE', 'TWILIO_FETCHMESSAGE', 'TWILIO_DELETEMESSAGE',
    'TWILIO_LISTCALL', 'TWILIO_CREATECALL', 'TWILIO_LISTINCOMINGPHONENUMBER',
}


def main():
    out = ROOT / 'catalogs'
    out.mkdir(parents=True, exist_ok=True)

    jira = ingest.ingest_file(Path(r'E:\litmusreal\dep-graph\tests\fixtures\jira_catalog.json'))
    github = ingest.ingest_file(Path(r'E:\litmusreal\dep-graph\github_catalog.json'))
    slack = ingest.ingest_file(RAW_DIR / 'slack_openapi.json', 'slack')
    stripe = ingest.ingest_file(RAW_DIR / 'stripe_openapi.json', 'stripe')
    pagerduty = ingest.ingest_file(RAW_DIR / 'pagerduty_openapi.json', 'pagerduty')
    twilio = ingest.ingest_file(RAW_DIR / 'twilio_openapi.json', 'twilio')

    # 1. Full 6-service 2,376-tool catalog
    full_2376 = jira + slack + github + stripe + pagerduty + twilio
    p_full = out / 'catalog_2376_full.json'
    p_full.write_text(json.dumps(full_2376, separators=(',', ':')), encoding='utf-8')
    print(f"2376-tool stack: {len(full_2376)} tools, {p_full.stat().st_size} compact bytes")

    # 2. Held-out 100K catalog (Stripe + PagerDuty + Twilio, ~320KB)
    heldout_core = (
        [t for t in stripe if t['id'] in CORE_STRIPE]
        + [t for t in pagerduty if t['id'] in CORE_PAGERDUTY]
        + [t for t in twilio if t['id'] in CORE_TWILIO]
    )
    core_ids = {t['id'] for t in heldout_core}
    rest = (
        [t for t in stripe if t['id'] not in core_ids]
        + [t for t in pagerduty if t['id'] not in core_ids]
        + [t for t in twilio if t['id'] not in core_ids]
    )
    selected = list(heldout_core)
    used = len(json.dumps(selected, separators=(',', ':')).encode('utf-8'))
    # Interleave remaining tools from stripe, pagerduty, twilio up to 310KB
    s_rest = [t for t in stripe if t['id'] not in core_ids]
    p_rest = [t for t in pagerduty if t['id'] not in core_ids]
    t_rest = [t for t in twilio if t['id'] not in core_ids]
    idx = 0
    while used < 310_000 and (idx < len(s_rest) or idx < len(p_rest) or idx < len(t_rest)):
        for arr in (s_rest, p_rest, t_rest):
            if idx < len(arr):
                item = arr[idx]
                sz = len(json.dumps(item, separators=(',', ':')).encode('utf-8')) + 1
                if used + sz <= 310_000:
                    selected.append(item)
                    used += sz
        idx += 1
    p_held = out / 'catalog_heldout_100k.json'
    p_held.write_text(json.dumps(selected, separators=(',', ':')), encoding='utf-8')
    counts = {}
    for t in selected:
        counts[t['toolkit']] = counts.get(t['toolkit'], 0) + 1
    print(f"Held-out 100K: {len(selected)} tools {counts}, {p_held.stat().st_size} compact bytes")

    # Inspect core IDs in held-out to ensure exact slug spelling for ground truth
    print("Held-out core IDs:", sorted(core_ids))


if __name__ == '__main__':
    main()
