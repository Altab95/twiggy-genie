
import os, sqlite3, json, time
from pathlib import Path
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass
PROJECT_ROOT=Path(__file__).resolve().parent.parent
_raw_db_path=Path(os.getenv("DATABASE_PATH","./twiggy.db"))
DB_PATH=str(_raw_db_path if _raw_db_path.is_absolute() else PROJECT_ROOT/_raw_db_path)
def connect():
    Path(DB_PATH).parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(DB_PATH,check_same_thread=False,timeout=30)
    c.row_factory=sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("PRAGMA busy_timeout=5000")
    return c
def init_db():
    c=connect()
    c.execute("PRAGMA journal_mode=WAL")
    c.executescript("""
    CREATE TABLE IF NOT EXISTS users(
      id TEXT PRIMARY KEY,email TEXT UNIQUE,password_hash TEXT,token TEXT UNIQUE,
      token_expires REAL,diet TEXT NOT NULL,allergens TEXT NOT NULL,city TEXT NOT NULL,
      budget REAL NOT NULL,address TEXT NOT NULL,lat REAL,lng REAL,created REAL NOT NULL);
    CREATE TABLE IF NOT EXISTS restaurants(
      id TEXT PRIMARY KEY,name TEXT NOT NULL,city TEXT NOT NULL,cuisine TEXT NOT NULL,
      rating REAL NOT NULL,is_open INTEGER NOT NULL,lat REAL NOT NULL,lng REAL NOT NULL,
      prep_minutes INTEGER NOT NULL,description TEXT NOT NULL DEFAULT '');
    CREATE TABLE IF NOT EXISTS dishes(
      id TEXT PRIMARY KEY,restaurant_id TEXT NOT NULL REFERENCES restaurants(id),
      name TEXT NOT NULL,description TEXT NOT NULL,cuisine TEXT NOT NULL,veg_type TEXT NOT NULL,
      jain_friendly INTEGER NOT NULL,spice_level INTEGER NOT NULL,allergens TEXT NOT NULL,
      price REAL NOT NULL,prep_minutes INTEGER NOT NULL,rating REAL NOT NULL);
    CREATE TABLE IF NOT EXISTS cart_items(
      user_id TEXT NOT NULL REFERENCES users(id),dish_id TEXT NOT NULL REFERENCES dishes(id),
      quantity INTEGER NOT NULL CHECK(quantity>0),PRIMARY KEY(user_id,dish_id));
    CREATE TABLE IF NOT EXISTS orders(
      id TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),
      restaurant_id TEXT NOT NULL REFERENCES restaurants(id),items TEXT NOT NULL,total REAL NOT NULL,
      eta_minutes INTEGER NOT NULL,status TEXT NOT NULL,created REAL NOT NULL,updated REAL NOT NULL);
    CREATE TABLE IF NOT EXISTS confirmations(
      id TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),cart_hash TEXT NOT NULL,
      expires REAL NOT NULL,used INTEGER NOT NULL DEFAULT 0,created REAL NOT NULL,
      approved INTEGER NOT NULL DEFAULT 0,high_value_approved INTEGER NOT NULL DEFAULT 0,approved_at REAL);
    CREATE TABLE IF NOT EXISTS conversations(
      id TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),messages TEXT NOT NULL,updated REAL NOT NULL);
    """)
    c.executescript("""
    CREATE INDEX IF NOT EXISTS idx_cart_user ON cart_items(user_id);
    CREATE INDEX IF NOT EXISTS idx_orders_user_created ON orders(user_id,created DESC);
    CREATE INDEX IF NOT EXISTS idx_confirmations_user ON confirmations(user_id,expires);
    """)
    # Backwards-compatible schema migration for databases created by earlier ZIPs.
    confirmation_columns={row[1] for row in c.execute("PRAGMA table_info(confirmations)").fetchall()}
    for column,definition in [("approved","INTEGER NOT NULL DEFAULT 0"),("high_value_approved","INTEGER NOT NULL DEFAULT 0"),("approved_at","REAL")]:
        if column not in confirmation_columns:
            c.execute(f"ALTER TABLE confirmations ADD COLUMN {column} {definition}")
    for table,file in [("restaurants",str(PROJECT_ROOT/"data/restaurants.json")),("dishes",str(PROJECT_ROOT/"data/dishes.json"))]:
        path=Path(file)
        if not path.exists(): continue
        rows=json.loads(path.read_text())
        if table=="restaurants":
            for x in rows:
                c.execute("""INSERT INTO restaurants VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name,city=excluded.city,cuisine=excluded.cuisine,rating=excluded.rating,is_open=excluded.is_open,lat=excluded.lat,lng=excluded.lng,prep_minutes=excluded.prep_minutes,description=excluded.description""",
                  (x["id"],x["name"],x["city"],x["cuisine"],x["rating"],int(x["is_open"]),x["lat"],x["lng"],x["prep_minutes"],x.get("description","")))
        else:
            for x in rows:
                c.execute("""INSERT INTO dishes VALUES(?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET restaurant_id=excluded.restaurant_id,name=excluded.name,description=excluded.description,cuisine=excluded.cuisine,veg_type=excluded.veg_type,jain_friendly=excluded.jain_friendly,spice_level=excluded.spice_level,allergens=excluded.allergens,price=excluded.price,prep_minutes=excluded.prep_minutes,rating=excluded.rating""",
                  (x["id"],x["restaurant_id"],x["name"],x.get("description",""),x["cuisine"],x["veg_type"],int(x.get("jain_friendly",False)),int(x["spice_level"]),json.dumps(x.get("allergens",[])),float(x["price"]),int(x["prep_minutes"]),float(x.get("rating",4))))
    c.commit(); c.close()
def rowdict(r): return dict(r) if r else None
def user_by_token(token):
    c=connect(); r=c.execute("SELECT * FROM users WHERE token=? AND token_expires>?",(token,time.time())).fetchone(); c.close(); return rowdict(r)
def user_by_id(uid):
    c=connect(); r=c.execute("SELECT * FROM users WHERE id=?",(uid,)).fetchone(); c.close(); return rowdict(r)
