import json
from pathlib import Path

pages = json.loads(Path("scripts/msp_flow_pages.json").read_text(encoding="utf-8"))
print("count", len(pages))
for i, pg in enumerate(pages, 1):
    radios = list((pg.get("radios") or {}).keys())[:8]
    print(
        f"{i:02d}. {pg.get('h1')!r} stuck={pg.get('stuck')} "
        f"fields={len(pg.get('fields') or [])} radios={radios}"
    )
    if pg.get("errors"):
        print("   errors:", pg["errors"][:8])
    if pg.get("checks"):
        checked = [c for c in pg["checks"] if c.get("checked")]
        print("   checked:", checked[:6])
    body = (pg.get("body") or "").splitlines()
    interesting = [ln.strip() for ln in body if ln.strip() and len(ln.strip()) < 140][:10]
    for ln in interesting:
        print("  |", ln)
