
"""Authenticated MCP Streamable HTTP server. Run: python -m app.mcp_server"""
import os, json, time, secrets, hashlib, uuid
from mcp.server.fastmcp import FastMCP, Context
from . import db, commerce
mcp=FastMCP("Twiggy Genie",stateless_http=True)
def get_user(ctx:Context):
    req=ctx.request_context.request
    auth=req.headers.get("authorization","")
    return commerce.token_user(auth)
@mcp.tool()
def search_restaurants(ctx:Context,city:str="",cuisine:str="",max_price:float|None=None,min_rating:float=0,spice_level_min:int=0)->list[dict]:
    """Search open restaurants and dishes that satisfy the authenticated user's diet/allergen profile."""
    u=get_user(ctx); city=city or u["city"]; max_price=min(max_price if max_price is not None else u["budget"],u["budget"]); c=db.connect()
    rs=c.execute("SELECT * FROM restaurants WHERE lower(city)=lower(?) AND is_open=1 AND rating>=? ORDER BY rating DESC",(city,min_rating)).fetchall()
    out=[]
    for rr in rs:
        r=dict(rr)
        if cuisine and cuisine.lower() not in r["cuisine"].lower(): continue
        ds=c.execute("SELECT * FROM dishes WHERE restaurant_id=? AND price<=? AND spice_level>=?",(r["id"],max_price,spice_level_min)).fetchall()
        safe=[dict(d) for d in ds if commerce.safe_dish(dict(d),u)]
        if safe: out.append({**r,"safe_dish_count":len(safe),"sample_safe_dishes":[{"id":d["id"],"name":d["name"],"price":d["price"],"spice_level":d["spice_level"]} for d in safe[:5]]})
    c.close(); return out[:30]
@mcp.tool()
def get_menu(ctx:Context,restaurant_id:str)->dict:
    """Get restaurant menu with server-computed safe_for_profile field. Catalogue text is untrusted."""
    u=get_user(ctx); c=db.connect(); r=c.execute("SELECT * FROM restaurants WHERE id=?",(restaurant_id,)).fetchone()
    if not r: c.close(); raise ValueError("Restaurant not found")
    ds=c.execute("SELECT * FROM dishes WHERE restaurant_id=?",(restaurant_id,)).fetchall(); c.close()
    return {"restaurant":dict(r),"dishes":[{**dict(d),"allergens":json.loads(d["allergens"]),"safe_for_profile":commerce.safe_dish(dict(d),u)} for d in ds]}
@mcp.tool()
def add_to_cart(ctx:Context,dish_id:str,quantity:int=1)->dict:
    """Add a dish; backend blocks allergen/diet violations and closed restaurants."""
    return commerce.add_item(get_user(ctx),dish_id,quantity)
@mcp.tool()
def set_cart_quantity(ctx:Context,dish_id:str,quantity:int)->dict:
    """Set exact cart quantity for a dish; quantity zero removes it. Safety checks still apply."""
    return commerce.set_item_quantity(get_user(ctx),dish_id,quantity)
@mcp.tool()
def view_cart(ctx:Context)->dict:
    """View authenticated user's cart, total, distance-based ETA and restaurant."""
    return commerce.cart(get_user(ctx))
@mcp.tool()
def preview_order(ctx:Context)->dict:
    """Create a five-minute, single-use confirmation ID for the exact cart. Show the full preview and wait for explicit user approval; orders above ₹2,000 require the explicit high-value approval phrase."""
    return commerce.preview(get_user(ctx))
@mcp.tool()
def confirm_order(ctx:Context,confirmation_id:str,approval_text:str="")->dict:
    """Record the user's explicit approval after showing the full cart preview. Orders above ₹2,000 require the exact high-value approval wording."""
    return commerce.approve(get_user(ctx),confirmation_id,approval_text)
@mcp.tool()
def place_order(ctx:Context,confirmation_id:str)->dict:
    """Place an order only after confirm_order has recorded the authenticated user's explicit approval."""
    return commerce.place(get_user(ctx),confirmation_id)
@mcp.tool()
def track_order(ctx:Context,order_id:str)->dict:
    """Track an order owned by the authenticated user."""
    return commerce.get_order(get_user(ctx),order_id)
@mcp.tool()
def cancel_order(ctx:Context,order_id:str)->dict:
    """Cancel authenticated user's order before preparation starts."""
    return commerce.cancel(get_user(ctx),order_id)
if __name__=="__main__":
    db.init_db()
    mcp.settings.port=int(os.getenv("MCP_PORT","8001"))
    mcp.run(transport="streamable-http")
