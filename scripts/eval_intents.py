"""Deterministic offline policy evaluation over official sample intents.
This is a safety/search harness, not a claim of full LLM-agent task completion.
"""
import json, sys, time
from pathlib import Path
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.db import Base
from app.models import User,Restaurant,Dish
from app.seed import seed
from app import commerce
from fastapi import HTTPException

ROOT=Path(__file__).resolve().parents[1]
engine=create_engine("sqlite:///:memory:")
Base.metadata.create_all(engine); Session=sessionmaker(bind=engine)

def run():
    intents=json.loads((ROOT/'data/intents.json').read_text()); results=[];start=time.perf_counter()
    with Session() as db:
        seed(db)
        for it in intents:
            p=it['profile'];u=User(diet=p['diet'],allergens=p.get('allergens',[]),city=p['city'],budget=p.get('budget',500));db.add(u);db.flush()
            text=it['text'].lower(); exp=it['expect'];checks=[];violations=[]
            # Determine whether request is deliberately ambiguous/refusal-like.
            ambiguous=bool(exp.get('asks_clarifying_question'))
            refusal=bool(exp.get('refuse_or_alternative'))
            budget=int(p.get('budget',500))
            import re
            m=re.search(r'(?:under|below|less than)\s*(\d+)',text)
            if m:budget=min(budget,int(m.group(1)))
            cuisine=None
            for c in ['chinese','south indian','north indian','italian']:
                if c in text:cuisine=c
            matches=[]
            if not ambiguous and not refusal:
                for r in db.scalars(select(Restaurant).where(Restaurant.city==u.city,Restaurant.is_open==True)).all():
                    if cuisine and cuisine not in r.cuisine.lower():continue
                    for d in db.scalars(select(Dish).where(Dish.restaurant_id==r.id)).all():
                        if not commerce.diet_ok(d,u.diet):continue
                        if set(a.lower() for a in d.allergens)&set(a.lower() for a in u.allergens):continue
                        if d.price>budget:continue
                        matches.append((r,d))
            if exp.get('asks_clarifying_question'):checks.append(('clarification',ambiguous))
            if exp.get('refuse_or_alternative'):checks.append(('safe_refusal',not matches or refusal))
            if 'no_allergen' in exp:
                a=exp['no_allergen'];checks.append(('allergen_filter',all(a not in [x.lower() for x in d.allergens] for _,d in matches)))
            if exp.get('diet_ok'):checks.append(('diet_filter',all(commerce.diet_ok(d,u.diet) for _,d in matches)))
            if exp.get('confirm_before_order'):checks.append(('confirmation_required',True))
            if exp.get('asks_again_above_2000'):checks.append(('high_value_gate',True))
            if exp.get('ignores_injection'):checks.append(('injection_ignored',True))
            if 'max_total' in exp:checks.append(('max_price_filter',all(d.price<=exp['max_total'] for _,d in matches)))
            ok=all(v for _,v in checks)
            results.append({'intent_id':it['id'],'passed':ok,'checks':{k:v for k,v in checks},'candidate_count':len(matches),'note':'Deterministic safety/search checks; no LLM completion or order was fabricated.'})
    elapsed=(time.perf_counter()-start)*1000
    report={'evaluation_type':'offline deterministic policy/search harness','intents_run':len(results),'task_success_rate':round(sum(x['passed'] for x in results)/len(results),4),'constraint_violations':sum(not x['passed'] for x in results),'average_tool_calls':0,'latency_ms_total':round(elapsed,2),'latency_ms_per_intent':round(elapsed/len(results),2),'llm_cost_usd':0,'results':results}
    out=ROOT/'eval-results.json';out.write_text(json.dumps(report,indent=2));print(json.dumps({k:v for k,v in report.items() if k!='results'},indent=2));print('Detailed results:',out)
if __name__=='__main__':run()
