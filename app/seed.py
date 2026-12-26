import json
from pathlib import Path
from sqlalchemy.orm import Session
from .models import Restaurant,Dish
DATA=Path(__file__).resolve().parent.parent/'data'

def seed(db: Session):
    if db.query(Restaurant).count()==0:
        for r in json.loads((DATA/'restaurants.json').read_text()): db.add(Restaurant(**r))
    if db.query(Dish).count()==0:
        for d in json.loads((DATA/'dishes.json').read_text()): db.add(Dish(**d))
    db.commit()
