
import json, time, uuid, hashlib, math, secrets, os
from fastapi import HTTPException
from . import db

STAGES=["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED"]
def haversine_km(a,b,c,d):
    rad=math.pi/180
    x=math.sin((c-a)*rad/2)**2+math.cos(a*rad)*math.cos(c*rad)*math.sin((d-b)*rad/2)**2
    return 6371*2*math.asin(math.sqrt(x))
def token_user(auth):
    if not auth or not auth.lower().startswith("bearer "): raise HTTPException(401,"Bearer token required")
    u=db.user_by_token(auth.split(" ",1)[1].strip())
    if not u: raise HTTPException(401,"Invalid or expired token")
    return u
def public_user(u):
    return {"id":u["id"],"email":u["email"],"diet":u["diet"],"allergens":json.loads(u["allergens"]),"city":u["city"],"budget":u["budget"],"address":u["address"]}
def safe_dish(d,u):
    allergens={str(x).strip().lower() for x in json.loads(d["allergens"])}; blocked={str(x).strip().lower() for x in json.loads(u["allergens"])}
    if allergens & blocked: return False
    diet=u["diet"]
    if diet=="veg": return d["veg_type"]=="veg"
    if diet=="jain": return d["veg_type"]=="veg" and bool(d["jain_friendly"])
    if diet=="eggetarian": return d["veg_type"] in ("veg","egg")
    return True
def cart(u):
    c=db.connect()
    rows=c.execute("""SELECT d.*,ci.quantity cart_quantity,r.name restaurant_name,r.is_open,r.lat,r.lng,r.prep_minutes restaurant_prep
       FROM cart_items ci JOIN dishes d ON d.id=ci.dish_id JOIN restaurants r ON r.id=d.restaurant_id
       WHERE ci.user_id=? ORDER BY d.name""",(u["id"],)).fetchall()
    items=[]; total=0; restaurant_ids=set(); maxprep=0; dist=0
    for r in rows:
        d=dict(r)
        if not safe_dish(d,u): c.close(); raise HTTPException(409,"Cart safety violation detected; remove unsafe item")
        if not d["is_open"]: c.close(); raise HTTPException(409,"Restaurant is closed")
        restaurant_ids.add(d["restaurant_id"])
        q=d["cart_quantity"]
        items.append({"dish_id":d["id"],"name":d["name"],"restaurant_id":d["restaurant_id"],"restaurant":d["restaurant_name"],"quantity":q,"unit_price":d["price"],"subtotal":round(d["price"]*q,2)})
        total+=d["price"]*q; maxprep=max(maxprep,d["prep_minutes"],d["restaurant_prep"])
        if u["lat"] is not None: dist=max(dist,haversine_km(u["lat"],u["lng"],d["lat"],d["lng"]))
    c.close()
    if len(restaurant_ids)>1: raise HTTPException(409,"A cart can contain items from one restaurant only")
    travel=math.ceil(dist/20*60)+8 if dist else 15
    return {"items":items,"total":round(total,2),"restaurant_id":next(iter(restaurant_ids),None),
            "restaurant":items[0]["restaurant"] if items else None,"prep_minutes":maxprep,
            "distance_km":round(dist,2),"eta_minutes":maxprep+travel}
def add_item(u,dish_id,quantity=1):
    if not 1<=quantity<=20: raise HTTPException(422,"Quantity must be between 1 and 20")
    c=db.connect()
    try:
        c.execute("BEGIN IMMEDIATE")
        d=c.execute("SELECT d.*,r.is_open FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id WHERE d.id=?",(dish_id,)).fetchone()
        if not d: raise HTTPException(404,"Dish not found")
        d=dict(d)
        if not safe_dish(d,u): raise HTTPException(403,"Blocked by diet/allergen safety policy")
        if not d["is_open"]: raise HTTPException(409,"Restaurant is closed")
        existing=c.execute("SELECT d.restaurant_id,ci.quantity FROM cart_items ci JOIN dishes d ON d.id=ci.dish_id WHERE ci.user_id=? AND ci.dish_id=?",(u["id"],dish_id)).fetchone()
        if existing and existing["quantity"]+quantity>20: raise HTTPException(422,"Maximum quantity per dish is 20")
        restaurant=c.execute("SELECT d.restaurant_id FROM cart_items ci JOIN dishes d ON d.id=ci.dish_id WHERE ci.user_id=? LIMIT 1",(u["id"],)).fetchone()
        if restaurant and restaurant["restaurant_id"]!=d["restaurant_id"]: raise HTTPException(409,"One restaurant per cart. Clear cart before switching restaurants.")
        c.execute("INSERT INTO cart_items VALUES(?,?,?) ON CONFLICT(user_id,dish_id) DO UPDATE SET quantity=quantity+excluded.quantity",(u["id"],dish_id,quantity))
        c.execute("UPDATE confirmations SET used=1 WHERE user_id=? AND used=0",(u["id"],))
        c.commit()
    except Exception:
        c.rollback(); raise
    finally: c.close()
    return cart(u)

def set_item_quantity(u,dish_id,quantity):
    if not 0<=quantity<=20: raise HTTPException(422,"Quantity must be between 0 and 20")
    c=db.connect()
    try:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT d.*,r.is_open FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id WHERE d.id=?",(dish_id,)).fetchone()
        if not row: raise HTTPException(404,"Dish not found")
        d=dict(row)
        if quantity and not safe_dish(d,u): raise HTTPException(403,"Blocked by diet/allergen safety policy")
        if quantity and not d["is_open"]: raise HTTPException(409,"Restaurant is closed")
        if quantity==0:
            c.execute("DELETE FROM cart_items WHERE user_id=? AND dish_id=?",(u["id"],dish_id))
        else:
            existing=c.execute("SELECT d.restaurant_id FROM cart_items ci JOIN dishes d ON d.id=ci.dish_id WHERE ci.user_id=? LIMIT 1",(u["id"],)).fetchone()
            if existing and existing["restaurant_id"]!=d["restaurant_id"]: raise HTTPException(409,"One restaurant per cart")
            c.execute("INSERT INTO cart_items VALUES(?,?,?) ON CONFLICT(user_id,dish_id) DO UPDATE SET quantity=excluded.quantity",(u["id"],dish_id,quantity))
        c.execute("UPDATE confirmations SET used=1 WHERE user_id=? AND used=0",(u["id"],))
        c.commit()
    except Exception:
        c.rollback(); raise
    finally: c.close()
    return cart(u)

def cart_hash(uid):
    c=db.connect(); rows=c.execute("SELECT dish_id,quantity FROM cart_items WHERE user_id=? ORDER BY dish_id",(uid,)).fetchall(); c.close()
    return hashlib.sha256(json.dumps([tuple(x) for x in rows]).encode()).hexdigest()
def preview(u):
    cid="cnf_"+secrets.token_urlsafe(24)
    c=db.connect()
    try:
        c.execute("BEGIN IMMEDIATE")
        # Only the newest preview can be approved; cart edits also invalidate previews.
        c.execute("UPDATE confirmations SET used=1 WHERE user_id=? AND used=0",(u["id"],))
        # Re-read the cart while writes are locked so the displayed preview and hash match.
        data=cart(u)
        if not data["items"]: raise HTTPException(400,"Cart is empty")
        c.execute("INSERT INTO confirmations(id,user_id,cart_hash,expires,used,created,approved,high_value_approved,approved_at) VALUES(?,?,?,?,0,?,0,0,NULL)",
          (cid,u["id"],cart_hash(u["id"]),time.time()+300,time.time()))
        c.commit()
    except Exception:
        c.rollback(); raise
    finally: c.close()
    high_value=data["total"]>2000
    return {"confirmation_id":cid,"expires_in_seconds":300,"requires_explicit_user_yes":True,
      "requires_high_value_approval":high_value,"high_value_approval_phrase":"I approve this order above ₹2,000" if high_value else None,
      "cart":data}

def approve(u,cid,approval_text=""):
    # This separate authenticated action is the approval boundary. A preview ID alone
    # can never authorize placement, including when a client bypasses the Genie LLM.
    c=db.connect()
    try:
        c.execute("BEGIN IMMEDIATE")
        cf=c.execute("SELECT * FROM confirmations WHERE id=? AND user_id=?",(cid,u["id"])).fetchone()
        if not cf or cf["used"] or cf["expires"]<time.time() or cf["cart_hash"]!=cart_hash(u["id"]):
            raise HTTPException(403,"Confirmation is missing, expired, already used, or cart has changed")
        data=cart(u)
        if not data["items"]: raise HTTPException(400,"Cart is empty")
        high_value=data["total"]>2000
        normalized=" ".join((approval_text or "").lower().replace(",", "").split())
        high_value_ok=(not high_value) or ("approve" in normalized and "2000" in normalized and ("above" in normalized or "over" in normalized))
        if not high_value_ok:
            raise HTTPException(403,"This order exceeds ₹2,000. Ask the user to explicitly say: I approve this order above ₹2,000")
        c.execute("UPDATE confirmations SET approved=1,high_value_approved=?,approved_at=? WHERE id=? AND user_id=? AND used=0",
          (int(high_value),time.time(),cid,u["id"]))
        c.commit()
        return {"approved":True,"confirmation_id":cid,"high_value":high_value,"total":data["total"],"message":"Order approval recorded. Placement may now proceed once."}
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()

def place(u,cid):
    c=db.connect()
    try:
        c.execute("BEGIN IMMEDIATE")
        cf=c.execute("SELECT * FROM confirmations WHERE id=? AND user_id=?",(cid,u["id"])).fetchone()
        if not cf or cf["used"] or cf["expires"]<time.time() or cf["cart_hash"]!=cart_hash(u["id"]):
            raise HTTPException(403,"Confirmation is missing, expired, already used, or cart has changed")
        if not cf["approved"]:
            raise HTTPException(403,"Explicit user approval is required. Call confirm_order after the user says yes.")
        data=cart(u)
        if not data["items"]: raise HTTPException(400,"Cart is empty")
        if data["total"]>2000 and not cf["high_value_approved"]:
            raise HTTPException(403,"Orders above ₹2,000 require explicit high-value approval")
        oid="ord_"+uuid.uuid4().hex[:12]; now=time.time()
        updated=c.execute("UPDATE confirmations SET used=1 WHERE id=? AND user_id=? AND used=0 AND approved=1",(cid,u["id"]))
        if updated.rowcount!=1: raise HTTPException(409,"Confirmation has already been consumed")
        c.execute("INSERT INTO orders VALUES(?,?,?,?,?,?,?,?,?)",(oid,u["id"],data["restaurant_id"],json.dumps(data["items"]),data["total"],data["eta_minutes"],"PLACED",now,now))
        c.execute("DELETE FROM cart_items WHERE user_id=?",(u["id"],))
        c.commit()
        return {"order_id":oid,"status":"PLACED","eta_minutes":data["eta_minutes"],"total":data["total"]}
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()

def order_status(o):
    if o["status"]=="CANCELLED": return "CANCELLED"
    elapsed=time.time()-o["created"]
    step=max(1,float(os.getenv("SIMULATOR_STAGE_SECONDS","15")))
    ix=min(4,max(0,int(elapsed//step)))
    return STAGES[ix]
def get_order(u,oid):
    c=db.connect(); o=c.execute("SELECT * FROM orders WHERE id=? AND user_id=?",(oid,u["id"])).fetchone(); c.close()
    if not o: raise HTTPException(404,"Order not found")
    x=dict(o); x["items"]=json.loads(x["items"]); x["status"]=order_status(x); return x
def cancel(u,oid):
    o=get_order(u,oid)
    if o["status"] not in ("PLACED","ACCEPTED"): raise HTTPException(409,"Order can only be cancelled before preparation")
    c=db.connect(); c.execute("UPDATE orders SET status='CANCELLED',updated=? WHERE id=? AND user_id=?",(time.time(),oid,u["id"])); c.commit(); c.close()
    return {"order_id":oid,"status":"CANCELLED"}
