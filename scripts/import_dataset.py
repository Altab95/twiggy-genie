
"""Import organiser JSON/CSV files into the expected canonical JSON files.
Usage:
 python scripts/import_dataset.py --restaurants restaurants.json --dishes dishes.csv --intents intents.json
CSV columns must match README field list; allergens may be JSON array or semicolon-separated.
"""
import argparse,csv,json
from pathlib import Path
def load(path):
 p=Path(path)
 if p.suffix.lower()==".json": return json.loads(p.read_text())
 with p.open(newline="",encoding="utf-8-sig") as f:
  rows=list(csv.DictReader(f))
 for r in rows:
  for k in ("price","rating","prep_minutes","spice_level","lat","lng"):
   if k in r and r[k] not in ("",None):
    try:r[k]=float(r[k]) if k in ("price","rating","lat","lng") else int(float(r[k]))
    except:pass
  for k in ("is_open","jain_friendly"):
   if k in r:r[k]=str(r[k]).lower() in ("1","true","yes","y")
  if "allergens" in r and isinstance(r["allergens"],str):
   try:r["allergens"]=json.loads(r["allergens"])
   except:r["allergens"]=[x.strip().lower() for x in r["allergens"].split(";") if x.strip()]
 return rows
def main():
 a=argparse.ArgumentParser();a.add_argument("--restaurants",required=True);a.add_argument("--dishes",required=True);a.add_argument("--intents")
 a.add_argument("--reset-database",action="store_true",help="clear carts/orders/catalogue rows before reseeding; stop the app first")
 x=a.parse_args()
 root=Path(__file__).resolve().parent.parent
 for src,dst in [(x.restaurants,root/"data/restaurants.json"),(x.dishes,root/"data/dishes.json")]:
  rows=load(src)
  if not isinstance(rows,list): raise SystemExit(f"{src} must contain a JSON array or CSV rows")
  dst.write_text(json.dumps(rows,indent=2));print(dst,len(rows))
 if x.intents:
  rows=load(x.intents);(root/"data/intents.json").write_text(json.dumps(rows,indent=2));print("data/intents.json",len(rows))
 if x.reset_database:
  import sys
  sys.path.insert(0,str(root))
  from app import db
  db.init_db()
  c=db.connect()
  for table in ("cart_items","confirmations","orders","conversations","dishes","restaurants"):
   c.execute(f"DELETE FROM {table}")
  c.commit();c.close()
  db.init_db()
  print("Database catalogue reseeded. Existing carts, orders and conversations were cleared; user profiles remain.")
if __name__=="__main__":main()
