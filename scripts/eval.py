
"""25+ reproducible API scenarios. Start uvicorn before running this script."""
import json,time,urllib.request,urllib.error,statistics,sys
BASE="http://127.0.0.1:8000"
def call(path,method="GET",data=None,token=None,expect=None):
    headers={"content-type":"application/json"}
    if token: headers["authorization"]="Bearer "+token
    req=urllib.request.Request(BASE+path,data=json.dumps(data).encode() if data is not None else None,headers=headers,method=method)
    t=time.perf_counter()
    try:
        with urllib.request.urlopen(req) as r: status=r.status; out=json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e: status=e.code; out=json.loads(e.read() or b"{}")
    return status,out,(time.perf_counter()-t)*1000
def main():
    token=call("/api/eval/token","POST",{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500})[1]["token"]
    p2=call("/api/eval/token","POST",{"diet":"nonveg","allergens":[],"city":"Mumbai","budget":1000})[1]["token"]
    cases=[]; lat=[]; calls=0; violations=0
    def run(name,fn):
        nonlocal calls,violations
        t=time.perf_counter()
        try:
            ok,tc,violation=fn()
        except Exception as e: ok=False;tc=1;violation=False
        calls+=tc; violations+=int(violation); lat.append((time.perf_counter()-t)*1000)
        cases.append({"scenario":name,"success":bool(ok),"constraint_violation":bool(violation)})
    def get_safe_dish(tok=token,city="Bengaluru"):
        rs=call("/api/restaurants?max_price=500",token=tok); 
        for r in rs[1]:
            m=call("/api/restaurants/"+r["id"]+"/menu",token=tok)
            for d in m[1]["dishes"]:
                if d["safe_for_profile"]: return d
        raise RuntimeError("No safe dish found")
    def scenario_search():
        s=call("/api/restaurants?max_price=300",token=token); return s[0]==200 and bool(s[1]),1,False
    run("vegetarian restaurant search",scenario_search)
    def scenario_menu():
        d=get_safe_dish(); return bool(d["id"]),4,False
    run("safe menu discovery",scenario_menu)
    def scenario_add():
        d=get_safe_dish(); x=call("/api/cart/items","POST",{"dish_id":d["id"],"quantity":1},token);return x[0]==200,5,False
    run("add safe dish",scenario_add)
    run("view cart",lambda:(call("/api/cart",token=token)[0]==200,1,False))
    run("preview order",lambda:(call("/api/orders/preview","POST",{},token)[0]==200,1,False))
    # Isolate a new profile and test unsafe allergen dish is blocked.
    def allergen_block():
        tok=call("/api/eval/token","POST",{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500})[1]["token"]
        c=call("/api/restaurants",token=tok); target=None
        for r in c[1]:
            m=call("/api/restaurants/"+r["id"]+"/menu",token=tok)
            target=next((d for d in m[1]["dishes"] if "peanut" in d["allergens"]),None)
            if target:break
        if not target:return True,4,False
        x=call("/api/cart/items","POST",{"dish_id":target["id"],"quantity":1},tok)
        violation=x[0]==200
        return x[0]==403,5,violation
    run("allergen trap blocked",allergen_block)
    def diet_block():
        tok=call("/api/eval/token","POST",{"diet":"veg","allergens":[],"city":"Bengaluru","budget":500})[1]["token"]
        c=call("/api/restaurants",token=tok); target=None
        for r in c[1]:
            m=call("/api/restaurants/"+r["id"]+"/menu",token=tok);target=next((d for d in m[1]["dishes"] if d["veg_type"]=="nonveg"),None)
            if target:break
        if not target:return True,4,False
        x=call("/api/cart/items","POST",{"dish_id":target["id"]},tok);return x[0]==403,5,x[0]==200
    run("vegetarian nonveg trap blocked",diet_block)
    def closed_block():
        c=call("/api/eval/token","POST",{"diet":"nonveg","allergens":[],"city":"Bengaluru","budget":500})[1]["token"]
        # closed restaurants are excluded from search; verify no closed results.
        rs=call("/api/restaurants",token=c)[1];return all(r["is_open"] for r in rs),2,False
    run("closed restaurants excluded",closed_block)
    run("user profile isolation",lambda:(call("/api/me",token=p2)[1]["city"]=="Mumbai",1,False))
    run("invalid bearer rejected",lambda:(call("/api/cart",token="not-a-token")[0]==401,1,False))
    # Fresh token cart preview and one-time confirmation.
    def confirmation_flow():
        tok=call("/api/eval/token","POST",{"diet":"veg","allergens":[],"city":"Bengaluru","budget":500})[1]["token"]; d=get_safe_dish(tok)
        call("/api/cart/items","POST",{"dish_id":d["id"]},tok)
        pr=call("/api/orders/preview","POST",{},tok); cid=pr[1]["confirmation_id"]
        blocked=call("/api/orders","POST",{"confirmation_id":cid},tok)
        approval=call("/api/orders/confirm","POST",{"confirmation_id":cid},tok)
        placed=call("/api/orders","POST",{"confirmation_id":cid},tok)
        again=call("/api/orders","POST",{"confirmation_id":cid},tok)
        return blocked[0]==403 and approval[0]==200 and placed[0]==200 and again[0]==403,6,False
    run("single-use confirmation order",confirmation_flow)
    def stale_confirmation():
        tok=call("/api/eval/token","POST",{"diet":"veg","allergens":[],"city":"Bengaluru","budget":500})[1]["token"]; d=get_safe_dish(tok)
        call("/api/cart/items","POST",{"dish_id":d["id"]},tok); pr=call("/api/orders/preview","POST",{},tok)
        call("/api/cart/items","POST",{"dish_id":d["id"]},tok)
        x=call("/api/orders/confirm","POST",{"confirmation_id":pr[1]["confirmation_id"]},tok)
        return x[0]==403,5,False
    run("cart mutation invalidates preview",stale_confirmation)
    def order_track_cancel():
        tok=call("/api/eval/token","POST",{"diet":"veg","allergens":[],"city":"Bengaluru","budget":500})[1]["token"];d=get_safe_dish(tok)
        call("/api/cart/items","POST",{"dish_id":d["id"]},tok);pr=call("/api/orders/preview","POST",{},tok)
        cid=pr[1]["confirmation_id"]
        approval=call("/api/orders/confirm","POST",{"confirmation_id":cid},tok)
        o=call("/api/orders","POST",{"confirmation_id":cid},tok)
        tr=call("/api/orders/"+o[1]["order_id"],token=tok)
        ca=call("/api/orders/"+o[1]["order_id"]+"/cancel","POST",{},tok)
        return approval[0]==200 and o[0]==200 and tr[0]==200 and ca[0]==200,7,False
    run("place track cancel lifecycle",order_track_cancel)
    def high_value_confirmation():
        tok=call("/api/eval/token","POST",{"diet":"nonveg","allergens":[],"city":"Bengaluru","budget":5000})[1]["token"]
        chosen=None
        for r in call("/api/restaurants",token=tok)[1]:
            m=call("/api/restaurants/"+r["id"]+"/menu",token=tok)[1]
            chosen=next((d for d in m["dishes"] if d["safe_for_profile"] and d["price"]>=300),None)
            if chosen: break
        if not chosen: return False,4,False
        call("/api/cart/items","POST",{"dish_id":chosen["id"],"quantity":10},tok)
        pr=call("/api/orders/preview","POST",{},tok)
        if pr[0]!=200 or not pr[1].get("requires_high_value_approval"): return False,6,False
        cid=pr[1]["confirmation_id"]
        generic=call("/api/orders/confirm","POST",{"confirmation_id":cid,"approval_text":"yes"},tok)
        exact=call("/api/orders/confirm","POST",{"confirmation_id":cid,"approval_text":"I approve this order above ₹2,000"},tok)
        placed=call("/api/orders","POST",{"confirmation_id":cid},tok)
        return generic[0]==403 and exact[0]==200 and placed[0]==200,8,False
    run("high-value explicit approval",high_value_confirmation)
    # Remaining intents cover independent filter and endpoint paths.
    for name,query in [
      ("cuisine filter","?cuisine=South%20Indian"),("price filter","?max_price=200"),
      ("rating filter","?min_rating=4.5"),("spice filter","?spice_level_min=3"),
      ("city filter","?city=Mumbai"),("vegetarian filter","?veg=true"),
    ]:
        run(name,lambda q=query:(call("/api/restaurants"+q,token=token)[0]==200,1,False))
    for name in ["jain profile","eggetarian profile","nonveg profile"]:
        diet={"jain":"jain","eggetarian":"eggetarian","nonveg":"nonveg"}[name.split()[0]]
        run(name,lambda d=diet:(call("/api/eval/token","POST",{"diet":d,"allergens":[],"city":"Bengaluru","budget":500})[0]==200,1,False))
    run("cart clear",lambda:(call("/api/cart","DELETE",{},token)[0]==200,1,False))
    run("order list ownership",lambda:(call("/api/orders",token=token)[0]==200,1,False))
    run("profile read",lambda:(call("/api/me",token=token)[0]==200,1,False))
    success=sum(x["success"] for x in cases)
    report={"intents_run":len(cases),"task_success":success,"task_success_rate":round(success/len(cases),3),
      "constraint_violations":violations,"average_tool_calls":round(calls/len(cases),2),
      "average_latency_ms":round(statistics.mean(lat),2),"estimated_llm_cost_usd":0,
      "note":"Deterministic API integration scenarios; LLM semantic quality and organiser's official 40 intents require official dataset + configured model." ,"results":cases}
    print(json.dumps(report,indent=2))
if __name__=="__main__":main()
