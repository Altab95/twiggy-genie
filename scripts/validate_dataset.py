"""Validate the canonical catalogue JSON files used by the application."""
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent.parent
REQUIRED={
 "restaurants": {"id","name","city","cuisine","rating","is_open","lat","lng","prep_minutes"},
 "dishes": {"id","restaurant_id","name","cuisine","veg_type","jain_friendly","spice_level","allergens","price","prep_minutes"},
}
def main():
    errors=[]; counts={}
    for name,required in REQUIRED.items():
        path=ROOT/"data"/(name+".json")
        try: rows=json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"{path}: cannot read JSON: {exc}"); continue
        if not isinstance(rows,list): errors.append(f"{path}: top-level JSON must be an array"); continue
        counts[name]=len(rows)
        seen=set()
        for i,row in enumerate(rows):
            if not isinstance(row,dict): errors.append(f"{name}[{i}] must be an object"); continue
            missing=required-set(row)
            if missing: errors.append(f"{name}[{i}] missing: {', '.join(sorted(missing))}")
            rid=row.get("id")
            if rid in seen: errors.append(f"{name}[{i}] duplicate id: {rid}")
            seen.add(rid)
            if name=="dishes":
                if not isinstance(row.get("allergens"),list): errors.append(f"dishes[{i}].allergens must be an array")
                if row.get("veg_type") not in {"veg","egg","nonveg"}: errors.append(f"dishes[{i}].veg_type invalid")
                try:
                    if float(row.get("price",0))<=0: errors.append(f"dishes[{i}].price must be positive")
                except Exception: errors.append(f"dishes[{i}].price must be numeric")
    if counts.get("restaurants") and counts.get("dishes"):
        restaurant_ids={x.get("id") for x in json.loads((ROOT/"data/restaurants.json").read_text())}
        for i,d in enumerate(json.loads((ROOT/"data/dishes.json").read_text())):
            if d.get("restaurant_id") not in restaurant_ids: errors.append(f"dishes[{i}] references unknown restaurant_id")
    print("Counts:",counts)
    if errors:
        print(f"FAILED: {len(errors)} validation error(s)")
        for e in errors[:100]: print("-",e)
        raise SystemExit(1)
    print("PASS: canonical restaurant and dish data are structurally valid")
if __name__=="__main__": main()
