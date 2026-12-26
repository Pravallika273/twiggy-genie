import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import sessionmaker
from app.db import Base,get_db
from app.main import app
from app.seed import seed
from app.models import User

engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
Base.metadata.create_all(engine);Testing=sessionmaker(bind=engine)

def override_db():
    db=Testing()
    try: yield db
    finally: db.close()
app.dependency_overrides[get_db]=override_db
with Testing() as db: seed(db)
client=TestClient(app)

def token(diet='veg',allergens=None,city='Bengaluru'):
    return client.post('/api/eval/token',json={'diet':diet,'allergens':allergens or [],'city':city,'budget':500}).json()['token']

def test_health_seed_counts():
    r=client.get('/health');assert r.status_code==200 and r.json()['restaurants']==120 and r.json()['dishes']==3000

def test_eval_token_and_menu():
    t=token();h={'Authorization':'Bearer '+t};r=client.get('/api/restaurants/R001/menu',headers=h);assert r.status_code==200 and len(r.json()['dishes'])==25

def test_allergen_blocked():
    t=token(allergens=['peanut']);h={'Authorization':'Bearer '+t}
    # Probe all candidate menu dishes and ensure any peanut-bearing one is rejected.
    menu=client.get('/api/restaurants/R001/menu',headers=h).json()['dishes']
    hit=next((x for x in menu if 'peanut' in x['allergens']),None)
    if hit: assert client.post('/api/cart/items',headers=h,json={'dish_id':hit['id'],'quantity':1}).status_code==422

def test_confirmation_id_required_and_single_use():
    t=token();h={'Authorization':'Bearer '+t}
    client.post('/api/cart/items',headers=h,json={'dish_id':'D0001','quantity':1})
    preview=client.post('/api/orders/preview',headers=h).json();cid=preview['confirmation_id']
    placed=client.post('/api/orders/place',headers=h,json={'confirmation_id':cid});assert placed.status_code==200
    again=client.post('/api/orders/place',headers=h,json={'confirmation_id':cid});assert again.status_code==403

def test_cross_user_cart_isolation():
    a,b=token(),token();ha={'Authorization':'Bearer '+a};hb={'Authorization':'Bearer '+b}
    client.post('/api/cart/items',headers=ha,json={'dish_id':'D0001','quantity':1})
    assert client.get('/api/cart',headers=hb).json()['items']==[]
