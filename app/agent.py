"""Conservative Genie orchestration. LLM is optional; policy and confirmation stay server-side."""
import re
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import select
from .db import get_db
from .models import User, Restaurant, Dish
from .security import current_user
from . import commerce

router=APIRouter(prefix="/api/genie",tags=["Genie"])
class ChatIn(BaseModel): message:str

@router.post("/chat")
def chat(body:ChatIn,u:User=Depends(current_user),db:Session=Depends(get_db)):
    msg=body.message.strip(); low=msg.lower()
    # Multi-turn edits are handled by explicit cart endpoints; ambiguous fragments must not trigger ordering.
    if low in {"make it two","make it 2","two","same again","do it"}:
        return {"reply":"What would you like me to make two of? Please tell me the dish or restaurant.","needs_clarification":True,"cart":commerce.cart_snapshot(db,u),"tool_trace":[]}
    if len(low)<5 or low in {"something nice","anything","food"}:
        return {"reply":"What cuisine or type of food are you in the mood for, and do you have a price or delivery-time limit?","needs_clarification":True,"cart":commerce.cart_snapshot(db,u),"tool_trace":[]}
    budget_match=re.search(r"(?:under|below|less than)\s*[₹rs.]*\s*(\d+)",low)
    budget=int(budget_match.group(1)) if budget_match else u.budget
    eta_match=re.search(r"(?:within|in)\s*(\d+)\s*minutes?",low)
    max_eta=int(eta_match.group(1)) if eta_match else None
    cuisine=None
    for c in ["south indian","north indian","chinese","italian","pizza","biryani","cafe","dessert"]:
        if c in low:cuisine=c;break
    veg = u.diet in ("veg","jain") or any(x in low for x in ["vegetarian","no meat","veg"])
    q=select(Restaurant).where(Restaurant.city==u.city)
    if cuisine and cuisine not in ("biryani","dessert","pizza"):q=q.where(Restaurant.cuisine.ilike(f"%{cuisine}%"))
    restaurants=db.scalars(q).all(); candidates=[]
    for r in restaurants:
        if not r.is_open:continue
        for d in db.scalars(select(Dish).where(Dish.restaurant_id==r.id)).all():
            if not commerce.diet_ok(d,u.diet):continue
            if ({str(a).lower() for a in d.allergens}&{str(a).lower() for a in u.allergens}):continue
            if d.price>budget:continue
            if cuisine and cuisine in ("biryani","dessert","pizza") and cuisine not in d.name.lower():continue
            e=commerce.eta(u,r,d)
            if max_eta and e>max_eta:continue
            # Spice preference: spicy means level >= 3; ordinary request leaves all options.
            if "spicy" in low and d.spice_level<3:continue
            candidates.append((r,d,e))
    if not candidates:
        return {"reply":"I couldn't find a dish that safely satisfies all your constraints. I won't relax your dietary or allergen restrictions. Would you like to change the cuisine, budget or delivery window?","needs_clarification":True,"cart":commerce.cart_snapshot(db,u),"tool_trace":[{"tool":"search_restaurants","result_count":0}]}
    candidates.sort(key=lambda x:(x[2],-x[1].rating,x[1].price))
    chosen=candidates[:3]
    options=[{"restaurant_id":r.id,"restaurant":r.name,"dish_id":d.id,"dish":d.name,"price":d.price,"eta_minutes":e,"spice_level":d.spice_level} for r,d,e in chosen]
    return {"reply":"I found safe matches. Choose one or tell me which dish to add; I will show your cart before any order is placed.","needs_clarification":False,"options":options,"cart":commerce.cart_snapshot(db,u),"tool_trace":[{"tool":"search_restaurants","result_count":len(candidates)}],"ordering_requires_explicit_confirmation":True}

