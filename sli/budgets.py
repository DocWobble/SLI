"""Conservative reservations prevent queued work from silently exceeding inference budgets."""
import json

def reserve(store,config,tokens):
    group=config.get('budget_group','default'); ceiling=config.get('experiment_token_budget')
    store.db.execute('CREATE TABLE IF NOT EXISTS usage(group_id TEXT PRIMARY KEY,tokens INTEGER NOT NULL)')
    store.db.execute('BEGIN IMMEDIATE')
    row=store.db.execute('SELECT tokens FROM usage WHERE group_id=?',(group,)).fetchone(); current=row[0] if row else 0
    if ceiling is not None and current+tokens>ceiling:
        store.db.rollback(); raise ValueError('Experiment token budget exhausted for '+group)
    store.db.execute('INSERT OR REPLACE INTO usage VALUES(?,?)',(group,current+tokens));store.db.commit()
    return group

def reconcile(store,group,reserved,actual):
    store.db.execute('UPDATE usage SET tokens=tokens+? WHERE group_id=?',(actual-reserved,group)); store.db.commit()
