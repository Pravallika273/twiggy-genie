
import json
from pathlib import Path
from sqlalchemy.orm import Session
from .models import Restaurant, Dish

DATA = Path(__file__).resolve().parent.parent / "data"


def seed(db: Session):
    # Insert restaurants first.
    if db.query(Restaurant).count() == 0:
        restaurants = json.loads(
            (DATA / "restaurants.json").read_text()
        )
        db.add_all([Restaurant(**r) for r in restaurants])

        # Ensure parent restaurant records exist
        # before inserting dishes that reference them.
        db.flush()

    # Insert dishes after restaurants.
    if db.query(Dish).count() == 0:
        dishes = json.loads(
            (DATA / "dishes.json").read_text()
        )
        db.add_all([Dish(**d) for d in dishes])

    db.commit()
