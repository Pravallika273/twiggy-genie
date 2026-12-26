import math, hashlib, json, secrets
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session
from sqlalchemy import select, or_
from fastapi import HTTPException
from .models import User, Restaurant, Dish, CartItem, Order, Confirmation

ORDER_STATES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]

def haversine_km(a_lat, a_lng, b_lat, b_lng):
    r=6371.0; p1=math.radians(a_lat); p2=math.radians(b_lat)
    dp=math.radians(b_lat-a_lat); dl=math.radians(b_lng-a_lng)
    x=math.sin(dp/2)**2+math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2*r*math.asin(math.sqrt(x))

def travel_minutes(distance_km): return max(5, math.ceil(distance_km / 20 * 60))
def user_coords(user: User, restaurant: Restaurant):
    if user.lat is not None and user.lng is not None: return user.lat,user.lng
    # Explicitly documented city-centre fallback when an address has no geocoded coordinates.
    centres={"Bengaluru":(12.9716,77.5946),"Mumbai":(19.0760,72.8777),"Delhi":(28.6139,77.2090),"Hyderabad":(17.3850,78.4867),"Chennai":(13.0827,80.2707),"Pune":(18.5204,73.8567)}
    return centres.get(user.city,(restaurant.lat,restaurant.lng))

def eta(user, restaurant, dish):
    lat,lng=user_coords(user,restaurant)
    return dish.prep_minutes + travel_minutes(haversine_km(lat,lng,restaurant.lat,restaurant.lng))

def diet_ok(dish: Dish, diet: str):
    if diet == "veg": return dish.veg_type == "veg"
    if diet == "jain": return dish.veg_type == "veg" and dish.jain_friendly
    if diet == "eggetarian": return dish.veg_type in ("veg","egg")
    return True

def safe_dish(db: Session, user: User, dish: Dish):
    if not diet_ok(dish,user.diet): raise HTTPException(422,"Dish does not match your dietary profile")
    forbidden={str(a).strip().lower() for a in (user.allergens or [])}
    present={str(a).strip().lower() for a in (dish.allergens or [])}
    hit=forbidden & present
    if hit: raise HTTPException(422,f"Dish contains a declared allergen: {', '.join(sorted(hit))}")
    restaurant=db.get(Restaurant,dish.restaurant_id)
    if not restaurant or not restaurant.is_open: raise HTTPException(409,"Restaurant is closed and cannot accept orders")
    if restaurant.city != user.city: raise HTTPException(422,"Restaurant is outside the user's city")
    return restaurant

def cart_snapshot(db: Session,user: User):
    rows=db.scalars(select(CartItem).where(CartItem.user_id==user.id)).all()
    items=[]; total=0; restaurant_ids=set()
    for row in rows:
        dish=db.get(Dish,row.dish_id)
        if not dish: continue
        restaurant=safe_dish(db,user,dish)
        line=dish.price*row.quantity; total+=line; restaurant_ids.add(restaurant.id)
        items.append({"dish_id":dish.id,"name":dish.name,"restaurant_id":restaurant.id,"restaurant":restaurant.name,"quantity":row.quantity,"unit_price":dish.price,"line_total":line,"eta_minutes":eta(user,restaurant,dish),"allergens":dish.allergens,"veg_type":dish.veg_type})
    return {"user_id":user.id,"items":items,"total":total,"restaurant_ids":sorted(restaurant_ids),"single_restaurant":len(restaurant_ids)==1}

def fingerprint(snapshot): return hashlib.sha256(json.dumps(snapshot,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def preview(db: Session,user: User):
    snap=cart_snapshot(db,user)
    if not snap["items"]: raise HTTPException(400,"Cart is empty")
    if not snap["single_restaurant"]: raise HTTPException(422,"A single order must contain dishes from one restaurant")
    cid=secrets.token_urlsafe(32)
    c=Confirmation(id=cid,user_id=user.id,cart_fingerprint=fingerprint(snap),expires_at=datetime.now(timezone.utc)+timedelta(minutes=5))
    db.add(c); db.commit()
    return {"confirmation_id":cid,"expires_in_seconds":300,"cart":snap,"requires_explicit_confirmation":True}

def place(db: Session,user: User,confirmation_id: str):
    c=db.get(Confirmation,confirmation_id)
    now=datetime.now(timezone.utc)
    if not c or c.user_id!=user.id or c.consumed_at is not None: raise HTTPException(403,"Invalid, already used, or foreign confirmation id")
    exp=c.expires_at
    if exp.tzinfo is None: exp=exp.replace(tzinfo=timezone.utc)
    if exp<=now: raise HTTPException(403,"Confirmation id expired; preview the cart again")
    snap=cart_snapshot(db,user)
    if fingerprint(snap)!=c.cart_fingerprint: raise HTTPException(409,"Cart changed after preview; preview again")
    if snap["total"]>2000: raise HTTPException(409,"Order exceeds ₹2,000; additional confirmation is required")
    restaurant_id=snap["restaurant_ids"][0]
    order=Order(user_id=user.id,status="PLACED",total=snap["total"],items=snap["items"],restaurant_id=restaurant_id)
    c.consumed_at=now
    db.add(order)
    db.query(CartItem).filter(CartItem.user_id==user.id).delete()
    db.commit(); db.refresh(order)
    return order_view(order)

def order_view(o): return {"order_id":o.id,"status":o.status,"total":o.total,"items":o.items,"restaurant_id":o.restaurant_id,"created_at":o.created_at.isoformat() if o.created_at else None}

def advance_orders(db: Session):
    now=datetime.now(timezone.utc)
    orders=db.scalars(select(Order).where(Order.status!="DELIVERED")).all()
    # Deterministic simulator: progress one stage per 15 seconds since order creation.
    for o in orders:
        created=o.created_at.replace(tzinfo=timezone.utc) if o.created_at and o.created_at.tzinfo is None else o.created_at
        elapsed=(now-created).total_seconds() if created else 0
        target=min(int(elapsed//15),len(ORDER_STATES)-1)
        current=ORDER_STATES.index(o.status)
        if target>current: o.status=ORDER_STATES[target]
    db.commit()
