
import os, json, time, uuid, secrets, hashlib
from contextlib import asynccontextmanager
from typing import Optional
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel, Field, model_validator
from . import db, commerce, agent

def hash_password(password,salt=None):
    salt=salt or secrets.token_bytes(16)
    h=hashlib.pbkdf2_hmac("sha256",password.encode(),salt,240000)
    return salt.hex()+":"+h.hex()
def verify_password(password,stored):
    try:
        salt,h=stored.split(":"); return secrets.compare_digest(hashlib.pbkdf2_hmac("sha256",password.encode(),bytes.fromhex(salt),240000).hex(),h)
    except: return False
class Profile(BaseModel):
    diet:str=Field(pattern="^(veg|jain|eggetarian|nonveg)$")
    allergens:list[str]=Field(default_factory=list,max_length=50)
    city:str=Field(min_length=2,max_length=80)
    budget:float=Field(default=500,gt=0,le=100000)
    address:str=Field(default="",max_length=300)
    lat:float|None=Field(default=None,ge=-90,le=90)
    lng:float|None=Field(default=None,ge=-180,le=180)
    @model_validator(mode="after")
    def validate_coordinates(self):
        if (self.lat is None)!=(self.lng is None):
            raise ValueError("lat and lng must be provided together")
        return self
class Signup(Profile):
    email:str=Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",max_length=254)
    password:str=Field(min_length=8,max_length=128)
class Login(BaseModel):
    email:str=Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",max_length=254)
    password:str=Field(min_length=1,max_length=128)
class AddItem(BaseModel):
    dish_id:str=Field(min_length=1,max_length=128)
    quantity:int=Field(default=1,ge=1,le=20)
class PlaceOrder(BaseModel): confirmation_id:str=Field(min_length=8,max_length=128)
class ConfirmOrder(BaseModel):
    confirmation_id:str=Field(min_length=8,max_length=128)
    approval_text:str=Field(default="",max_length=500)
class ChatInput(BaseModel):
    messages:list[dict]
@asynccontextmanager
async def lifespan(app):
    db.init_db()
    yield
app=FastAPI(title="Twiggy Genie Commerce API",version="3.0.0",lifespan=lifespan)
def validate_chat_messages(messages):
    if not isinstance(messages,list) or not messages or len(messages)>40:
        raise HTTPException(422,"messages must contain between 1 and 40 entries")
    for i,m in enumerate(messages):
        if not isinstance(m,dict) or m.get("role") not in ("user","assistant"):
            raise HTTPException(422,"Only user and assistant chat messages are accepted")
        if not isinstance(m.get("content"),str) or len(m["content"])>10000:
            raise HTTPException(422,"Each message must contain text up to 10,000 characters")
    if messages[-1].get("role")!="user":
        raise HTTPException(422,"messages must end with a user message")
    return messages

def make_user(profile,email=None,password=None):
    uid=str(uuid.uuid4()); token="twg_"+secrets.token_urlsafe(32)
    centers={"Bengaluru":(12.9716,77.5946),"Mumbai":(19.076,72.8777),"Delhi":(28.6139,77.209),"Hyderabad":(17.385,78.4867),"Pune":(18.5204,73.8567),"Chennai":(13.0827,80.2707)}
    lat=profile.lat if profile.lat is not None else centers.get(profile.city,(None,None))[0]
    lng=profile.lng if profile.lng is not None else centers.get(profile.city,(None,None))[1]
    c=db.connect()
    c.execute("INSERT INTO users VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",(uid,email,hash_password(password) if password else None,token,time.time()+float(os.getenv("TOKEN_TTL_HOURS","72"))*3600,profile.diet,json.dumps([x.lower().strip() for x in profile.allergens]),profile.city,profile.budget,profile.address or profile.city,lat,lng,time.time()))
    c.commit(); c.close()
    return {"token":token,"user_id":uid}
@app.post("/api/eval/token")
def eval_token(p:Profile): return {"token":make_user(p)["token"]}
@app.post("/api/auth/signup")
def signup(p:Signup):
    try: return make_user(p,p.email.lower(),p.password)
    except Exception as e: raise HTTPException(409,"Email already registered or profile invalid")
@app.post("/api/auth/login")
def login(p:Login):
    c=db.connect(); u=c.execute("SELECT * FROM users WHERE email=?",(p.email.lower(),)).fetchone()
    if not u or not u["password_hash"] or not verify_password(p.password,u["password_hash"]): c.close(); raise HTTPException(401,"Invalid email or password")
    token="twg_"+secrets.token_urlsafe(32)
    c.execute("UPDATE users SET token=?,token_expires=? WHERE id=?",(token,time.time()+float(os.getenv("TOKEN_TTL_HOURS","72"))*3600,u["id"]))
    c.commit(); c.close(); return {"token":token}
@app.get("/api/me")
def me(authorization:Optional[str]=Header(default=None)): return commerce.public_user(commerce.token_user(authorization))
@app.patch("/api/me")
def update_me(p:Profile,authorization:Optional[str]=Header(default=None)):
    u=commerce.token_user(authorization); c=db.connect()
    c.execute("UPDATE users SET diet=?,allergens=?,city=?,budget=?,address=?,lat=?,lng=? WHERE id=?",(p.diet,json.dumps([x.lower().strip() for x in p.allergens]),p.city,p.budget,p.address or p.city,p.lat,p.lng,u["id"]))
    c.execute("UPDATE confirmations SET used=1 WHERE user_id=? AND used=0",(u["id"],))
    c.commit(); c.close(); return {"ok":True}
@app.get("/api/restaurants")
def search_restaurants(city:str|None=None,cuisine:str|None=None,max_price:float|None=None,min_rating:float=0,veg:bool|None=None,spice_level_min:int|None=None,authorization:Optional[str]=Header(default=None)):
    u=commerce.token_user(authorization); city=city or u["city"]; max_price=min(max_price if max_price is not None else u["budget"],u["budget"]); c=db.connect()
    rows=c.execute("SELECT * FROM restaurants WHERE lower(city)=lower(?) AND is_open=1 AND rating>=? ORDER BY rating DESC",(city,min_rating)).fetchall(); out=[]
    for rr in rows:
        r=dict(rr); filters=["restaurant_id=?"]; args=[r["id"]]
        if max_price is not None: filters.append("price<=?"); args.append(max_price)
        if cuisine and cuisine.lower() not in r["cuisine"].lower(): continue
        if spice_level_min is not None: filters.append("spice_level>=?"); args.append(spice_level_min)
        ds=c.execute("SELECT * FROM dishes WHERE "+" AND ".join(filters),args).fetchall()
        safe=[d for d in ds if commerce.safe_dish(dict(d),u) and (not veg or d["veg_type"]=="veg")]
        if safe: out.append({**r,"safe_dish_count":len(safe),"sample_safe_dishes":[{"id":d["id"],"name":d["name"],"price":d["price"],"spice_level":d["spice_level"]} for d in safe[:5]]})
    c.close(); return out[:50]
@app.get("/api/restaurants/{rid}/menu")
def menu(rid:str,authorization:Optional[str]=Header(default=None)):
    u=commerce.token_user(authorization); c=db.connect(); r=c.execute("SELECT * FROM restaurants WHERE id=?",(rid,)).fetchone()
    if not r: c.close(); raise HTTPException(404,"Restaurant not found")
    ds=c.execute("SELECT * FROM dishes WHERE restaurant_id=? ORDER BY rating DESC",(rid,)).fetchall(); c.close()
    return {"restaurant":dict(r),"dishes":[{**dict(d),"allergens":json.loads(d["allergens"]),"safe_for_profile":commerce.safe_dish(dict(d),u)} for d in ds]}
@app.post("/api/cart/items")
def add(p:AddItem,authorization:Optional[str]=Header(default=None)):
    u=commerce.token_user(authorization); return commerce.add_item(u,p.dish_id,p.quantity)
@app.put("/api/cart/items/{dish_id}")
def set_cart_item(dish_id:str,quantity:int,authorization:Optional[str]=Header(default=None)):
    return commerce.set_item_quantity(commerce.token_user(authorization),dish_id,quantity)
@app.get("/api/cart")
def view_cart(authorization:Optional[str]=Header(default=None)): return commerce.cart(commerce.token_user(authorization))
@app.delete("/api/cart")
def clear_cart(authorization:Optional[str]=Header(default=None)):
    u=commerce.token_user(authorization); c=db.connect(); c.execute("DELETE FROM cart_items WHERE user_id=?",(u["id"],)); c.execute("UPDATE confirmations SET used=1 WHERE user_id=? AND used=0",(u["id"],)); c.commit(); c.close(); return {"ok":True}
@app.post("/api/orders/preview")
def preview(authorization:Optional[str]=Header(default=None)): return commerce.preview(commerce.token_user(authorization))
@app.post("/api/orders/confirm")
def confirm_order(p:ConfirmOrder,authorization:Optional[str]=Header(default=None)):
    return commerce.approve(commerce.token_user(authorization),p.confirmation_id,p.approval_text)
@app.post("/api/orders")
def place(p:PlaceOrder,authorization:Optional[str]=Header(default=None)):
    return commerce.place(commerce.token_user(authorization),p.confirmation_id)
@app.get("/healthz")
def healthz():
    return {"status":"ok","service":"twiggy-genie-api"}
@app.get("/api/orders")
def list_orders(authorization:Optional[str]=Header(default=None)):
    u=commerce.token_user(authorization); c=db.connect(); rows=c.execute("SELECT * FROM orders WHERE user_id=? ORDER BY created DESC",(u["id"],)).fetchall(); c.close()
    out=[]
    for r in rows:
        x=dict(r); x["status"]=commerce.order_status(x); x["items"]=json.loads(x["items"]); out.append(x)
    return out
@app.get("/api/orders/{oid}")
def track(oid:str,authorization:Optional[str]=Header(default=None)): return commerce.get_order(commerce.token_user(authorization),oid)
@app.post("/api/orders/{oid}/cancel")
def cancel(oid:str,authorization:Optional[str]=Header(default=None)): return commerce.cancel(commerce.token_user(authorization),oid)
def persist_chat(u,messages,result):
    c=db.connect()
    old=c.execute("SELECT id,messages FROM conversations WHERE user_id=? ORDER BY updated DESC LIMIT 1",(u["id"],)).fetchone()
    stored=json.loads(old["messages"]) if old else []
    stored += messages[-1:]
    for t in result["tool_trace"]:
        if t["tool"] in ("preview_order","confirm_order","place_order") and t["status"]=="success":
            stored.append({"role":"tool","name":t["tool"],"content":json.dumps(t["result"])})
    stored.append({"role":"assistant","content":result["reply"]})
    if old: c.execute("UPDATE conversations SET messages=?,updated=? WHERE id=?",(json.dumps(stored),time.time(),old["id"]))
    else: c.execute("INSERT INTO conversations VALUES(?,?,?,?)",(str(uuid.uuid4()),u["id"],json.dumps(stored),time.time()))
    c.commit(); c.close()
@app.post("/api/chat/reset")
def reset_chat(authorization:Optional[str]=Header(default=None)):
    u=commerce.token_user(authorization); c=db.connect()
    c.execute("DELETE FROM conversations WHERE user_id=?",(u["id"],))
    c.execute("UPDATE confirmations SET used=1 WHERE user_id=? AND used=0",(u["id"],))
    c.commit(); c.close()
    return {"ok":True,"message":"Conversation reset; pending previews invalidated."}
@app.post("/api/chat")
def chat(p:ChatInput,authorization:Optional[str]=Header(default=None)):
    u=commerce.token_user(authorization)
    validate_chat_messages(p.messages)
    result=agent.chat_once(u,p.messages)
    persist_chat(u,p.messages,result)
    return result
@app.post("/api/chat/stream")
def chat_stream(p:ChatInput,authorization:Optional[str]=Header(default=None)):
    u=commerce.token_user(authorization)
    validate_chat_messages(p.messages)
    def events():
        try:
            result=agent.chat_once(u,p.messages)
            persist_chat(u,p.messages,result)
            for t in result["tool_trace"]:
                yield "event: tool\ndata: "+json.dumps(t,ensure_ascii=False)+"\n\n"
            reply=result["reply"]
            # stream visible text in chunks; tool execution has already completed safely.
            for i in range(0,len(reply),18):
                yield "event: token\ndata: "+json.dumps({"text":reply[i:i+18]},ensure_ascii=False)+"\n\n"
            yield "event: done\ndata: "+json.dumps({"cart":result["cart"],"pending_confirmation_id":result["pending_confirmation_id"]})+"\n\n"
        except Exception as e:
            yield "event: error\ndata: "+json.dumps({"error":str(e)})+"\n\n"
    return StreamingResponse(events(),media_type="text/event-stream",headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})
@app.get("/",response_class=HTMLResponse)
def home():
    return HTMLResponse(open("web/index.html",encoding="utf-8").read())
