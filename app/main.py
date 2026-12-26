from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import select, or_
from .db import Base,engine,get_db
from .models import User,Restaurant,Dish,CartItem,Order
from .schemas import SignupIn,LoginIn,ProfileIn,CartAddIn,SearchIn,PlaceIn
from .security import current_user,issue_token,hash_password,verify_password
from .seed import seed
from . import commerce

app=FastAPI(title="Twiggy Genie Commerce API",version="1.0.0",description="Dataset-backed commerce and authenticated MCP tools for Twiggy Genie")
app.add_middleware(CORSMiddleware,allow_origins=["*"],allow_credentials=True,allow_methods=["*"],allow_headers=["*"])

@app.on_event("startup")
def startup():
    Base.metadata.create_all(bind=engine)
    with next(get_db()) as db: seed(db)

@app.get("/health")
def health(db:Session=Depends(get_db)):
    return {"ok":True,"restaurants":db.query(Restaurant).count(),"dishes":db.query(Dish).count()}

@app.post("/api/eval/token")
def eval_token(profile:ProfileIn,db:Session=Depends(get_db)):
    user=User(name="Evaluation User",diet=profile.diet,allergens=profile.allergens,city=profile.city,budget=profile.budget)
    db.add(user);db.commit();db.refresh(user)
    return {"token":issue_token(user.id)}

@app.post("/api/auth/signup")
def signup(body:SignupIn,db:Session=Depends(get_db)):
    if db.scalar(select(User).where(User.email==body.email)): raise HTTPException(409,"Email already registered")
    u=User(email=body.email,password_hash=hash_password(body.password),name=body.name,address=body.address,city=body.city,diet=body.diet,allergens=body.allergens,budget=body.budget)
    db.add(u);db.commit();db.refresh(u)
    return {"token":issue_token(u.id),"user":profile_view(u)}

@app.post("/api/auth/login")
def login(body:LoginIn,db:Session=Depends(get_db)):
    u=db.scalar(select(User).where(User.email==body.email))
    if not u or not u.password_hash or not verify_password(body.password,u.password_hash): raise HTTPException(401,"Invalid email or password")
    return {"token":issue_token(u.id),"user":profile_view(u)}

def profile_view(u): return {"id":u.id,"name":u.name,"email":u.email,"address":u.address,"city":u.city,"diet":u.diet,"allergens":u.allergens,"budget":u.budget}

@app.get("/api/profile")
def get_profile(u:User=Depends(current_user)): return profile_view(u)

@app.patch("/api/profile")
def update_profile(body:ProfileIn,u:User=Depends(current_user),db:Session=Depends(get_db)):
    u.diet=body.diet;u.allergens=body.allergens;u.city=body.city;u.budget=body.budget;db.commit();return profile_view(u)

@app.post("/api/restaurants/search")
def search(body:SearchIn,u:User=Depends(current_user),db:Session=Depends(get_db)):
    city=body.city or u.city
    q=select(Restaurant).where(Restaurant.city==city)
    if body.cuisine:q=q.where(Restaurant.cuisine.ilike(f"%{body.cuisine}%"))
    if body.min_rating is not None:q=q.where(Restaurant.rating>=body.min_rating)
    if body.query:q=q.where(or_(Restaurant.name.ilike(f"%{body.query}%"),Restaurant.cuisine.ilike(f"%{body.query}%")))
    rows=db.scalars(q).all();out=[]
    for r in rows:
        dishes=db.scalars(select(Dish).where(Dish.restaurant_id==r.id)).all()
        eligible=[]
        for d in dishes:
            if not commerce.diet_ok(d,u.diet):continue
            if {str(a).lower() for a in (d.allergens or [])}&{str(a).lower() for a in (u.allergens or [])}:continue
            e=commerce.eta(u,r,d)
            if body.max_price is not None and d.price>body.max_price:continue
            if body.max_eta is not None and e>body.max_eta:continue
            if body.vegetarian is True and d.veg_type!="veg":continue
            eligible.append((d,e))
        if body.max_price is not None or body.max_eta is not None or body.vegetarian is True:
            if not eligible:continue
        out.append({"id":r.id,"name":r.name,"city":r.city,"cuisine":r.cuisine,"rating":r.rating,"is_open":r.is_open,"open_hours":r.open_hours,"price_band":r.price_band,"eligible_dish_count":len(eligible),"min_eligible_price":min((x[0].price for x in eligible),default=None),"min_eligible_eta":min((x[1] for x in eligible),default=None)})
    return {"restaurants":out,"count":len(out)}

@app.get("/api/restaurants/{restaurant_id}/menu")
def menu(restaurant_id:str,u:User=Depends(current_user),db:Session=Depends(get_db)):
    r=db.get(Restaurant,restaurant_id)
    if not r:raise HTTPException(404,"Restaurant not found")
    dishes=db.scalars(select(Dish).where(Dish.restaurant_id==restaurant_id)).all()
    return {"restaurant":{"id":r.id,"name":r.name,"city":r.city,"cuisine":r.cuisine,"rating":r.rating,"is_open":r.is_open,"open_hours":r.open_hours},"dishes":[{"id":d.id,"name":d.name,"veg_type":d.veg_type,"jain_friendly":d.jain_friendly,"spice_level":d.spice_level,"allergens":d.allergens,"price":d.price,"prep_minutes":d.prep_minutes,"rating":d.rating,"eligible":commerce.diet_ok(d,u.diet) and not ({str(a).lower() for a in (d.allergens or [])}&{str(a).lower() for a in (u.allergens or [])})} for d in dishes]}

@app.post("/api/cart/items")
def add_cart(body:CartAddIn,u:User=Depends(current_user),db:Session=Depends(get_db)):
    d=db.get(Dish,body.dish_id)
    if not d:raise HTTPException(404,"Dish not found")
    commerce.safe_dish(db,u,d)
    row=db.scalar(select(CartItem).where(CartItem.user_id==u.id,CartItem.dish_id==d.id))
    if row:row.quantity+=body.quantity
    else:db.add(CartItem(user_id=u.id,dish_id=d.id,quantity=body.quantity))
    db.commit();return commerce.cart_snapshot(db,u)

@app.get("/api/cart")
def view_cart(u:User=Depends(current_user),db:Session=Depends(get_db)):return commerce.cart_snapshot(db,u)

@app.patch("/api/cart/items/{item_id}")
def update_cart(item_id:int,quantity:int=Query(ge=0,le=50),u:User=Depends(current_user),db:Session=Depends(get_db)):
    row=db.scalar(select(CartItem).where(CartItem.id==item_id,CartItem.user_id==u.id))
    if not row:raise HTTPException(404,"Cart item not found")
    if quantity==0:db.delete(row)
    else:row.quantity=quantity
    db.commit();return commerce.cart_snapshot(db,u)

@app.delete("/api/cart/items/{item_id}")
def delete_cart(item_id:int,u:User=Depends(current_user),db:Session=Depends(get_db)):
    row=db.scalar(select(CartItem).where(CartItem.id==item_id,CartItem.user_id==u.id))
    if not row:raise HTTPException(404,"Cart item not found")
    db.delete(row);db.commit();return commerce.cart_snapshot(db,u)

@app.post("/api/orders/preview")
def preview(u:User=Depends(current_user),db:Session=Depends(get_db)):return commerce.preview(db,u)

@app.post("/api/orders/place")
def place(body:PlaceIn,u:User=Depends(current_user),db:Session=Depends(get_db)):return commerce.place(db,u,body.confirmation_id)

@app.get("/api/orders")
def orders(u:User=Depends(current_user),db:Session=Depends(get_db)):
    return {"orders":[commerce.order_view(o) for o in db.scalars(select(Order).where(Order.user_id==u.id).order_by(Order.id.desc())).all()]}

@app.get("/api/orders/{order_id}")
def track(order_id:int,u:User=Depends(current_user),db:Session=Depends(get_db)):
    commerce.advance_orders(db)
    o=db.scalar(select(Order).where(Order.id==order_id,Order.user_id==u.id))
    if not o:raise HTTPException(404,"Order not found")
    return commerce.order_view(o)

@app.post("/api/orders/{order_id}/cancel")
def cancel(order_id:int,u:User=Depends(current_user),db:Session=Depends(get_db)):
    o=db.scalar(select(Order).where(Order.id==order_id,Order.user_id==u.id))
    if not o:raise HTTPException(404,"Order not found")
    if o.status not in ("PLACED","ACCEPTED"):raise HTTPException(409,"Order can no longer be cancelled")
    o.status="CANCELLED";db.commit();return commerce.order_view(o)
from .agent import router as genie_router
app.include_router(genie_router)

@app.patch("/api/cart/items/by-dish")
def update_cart_by_dish(body:dict,u:User=Depends(current_user),db:Session=Depends(get_db)):
    dish_id=str(body.get("dish_id",""));quantity=int(body.get("quantity",0))
    if quantity<1 or quantity>50:raise HTTPException(422,"Quantity must be 1-50")
    row=db.scalar(select(CartItem).where(CartItem.user_id==u.id,CartItem.dish_id==dish_id))
    if not row:raise HTTPException(404,"Cart item not found")
    row.quantity=quantity;db.commit();return commerce.cart_snapshot(db,u)

@app.post("/api/cart/remove-dish")
def remove_cart_by_dish(body:dict,u:User=Depends(current_user),db:Session=Depends(get_db)):
    dish_id=str(body.get("dish_id",""))
    row=db.scalar(select(CartItem).where(CartItem.user_id==u.id,CartItem.dish_id==dish_id))
    if not row:raise HTTPException(404,"Cart item not found")
    db.delete(row);db.commit();return commerce.cart_snapshot(db,u)
from fastapi.staticfiles import StaticFiles
from pathlib import Path
app.mount("/app",StaticFiles(directory=str(Path(__file__).resolve().parent.parent/"web"),html=True),name="web")
