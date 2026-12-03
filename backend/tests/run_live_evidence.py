"""Live API + independent read-only PostgreSQL evidence. Does not touch training/Test data.

Run from repository root with Python containing httpx, psycopg2 and python-dotenv.
Creates only clearly named test cases through the public API; retains them as evidence.
"""
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import statistics
import time
from datetime import datetime, timezone

import httpx
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'reports/integration-20261108'
OUT.mkdir(exist_ok=True, parents=True)
CONFIG = {**dotenv_values(ROOT / '.env'), **os.environ}
BASE = os.environ.get('EVIDENCE_API_URL', 'http://localhost:8000')
ML = os.environ.get('EVIDENCE_ML_URL', 'http://localhost:8001')
INPUTS = dict(AMT_CREDIT=227520, AMT_ANNUITY=13189.5, DAYS_BIRTH=-12298,
              DAYS_EMPLOYED=-946, NAME_CONTRACT_TYPE='Cash loans', OCCUPATION_TYPE='Laborers', amount_unit='HOME_CREDIT_SOURCE')
log = dict(started_at=datetime.now(timezone.utc).isoformat(), api=BASE, ml=ML, mocked=False, checks=[], requests=[])

def call(method, path, headers=None, payload=None, base=BASE):
    start = time.perf_counter()
    r = httpx.request(method, base+path, headers=headers, json=payload, timeout=30)
    # Do not persist credentials, authorization headers or login response.
    if '/auth/' not in path:
        log['requests'].append(dict(method=method,path=path,status=r.status_code,ms=round((time.perf_counter()-start)*1000,2)))
    return r

def check(ok, name, **details):
    log['checks'].append(dict(name=name,pass_=bool(ok),**details))
    if not ok:
        raise AssertionError(name)

def login(role):
    email=CONFIG.get('ADMIN_EMAIL','admin@credit-risk.com') if role=='admin' else 'officer@credit-risk.com'
    password=CONFIG.get('ADMIN_PASSWORD','Admin@123456') if role=='admin' else 'Officer@123456'
    r=call('POST','/api/auth/login',payload=dict(email=email,password=password))
    if r.status_code!=200: raise AssertionError('Login failed: '+role)
    return {'Authorization':'Bearer '+r.json()['access_token']},r.json()

def run():
    officer,_=login('officer')
    admin,identity=login('admin')
    check(call('GET','/api/credit-cases').status_code==401,'TC07 missing Bearer')
    check(call('GET','/api/users',officer).status_code==403,'TC08 officer API forbidden')
    r=call('POST','/api/users',admin,dict(email='evidence-admin-rejected@example.com',full_name='Evidence rejected admin',password='TestOnly@123456',role='ADMIN',is_active=True))
    check(r.status_code==400,'TC09 cannot create ADMIN',status=r.status_code)
    user_id=identity['user']['id']
    r=call('PUT',f'/api/users/{user_id}',admin,dict(is_active=False))
    check(r.status_code==400,'TC09 cannot disable ADMIN',status=r.status_code)
    for name,payload,expected in [('TC01 valid',INPUTS,200),('TC02 missing',{k:v for k,v in INPUTS.items() if k!='AMT_CREDIT'},422),('TC03 forbidden',{**INPUTS,'TARGET':1,'SK_ID_CURR':100001},422)]:
        r=call('POST','/predict',payload=payload,base=ML)
        check(r.status_code==expected,name,status=r.status_code,response=r.json())
    browser=json.loads((OUT/'browser-real-stack.json').read_text(encoding='utf-8'))
    assert not browser.get('error'), 'Browser evidence contains a failure'
    case_id=browser['case_id']
    history=call('GET',f'/api/credit-cases/{case_id}/predictions',officer).json()
    direct=[]
    for row in history:
        r=call('POST','/predict',payload=row['inputs_snapshot'],base=ML).json()
        check(r['model_version']==row['model_version'] and abs(float(row['payment_difficulty_probability'])-r['payment_difficulty_probability'])<1e-9,'TC12 backend saved result equals direct real ML',prediction_id=row['id'])
        direct.append(r)
    created=call('POST','/api/credit-cases',officer,dict(display_name='EVIDENCE CONCURRENT '+str(time.time_ns()),inputs=INPUTS))
    check(created.status_code==201,'TC15 create dedicated concurrent fixture')
    race_id=created.json()['id'];log['concurrent_case_id']=race_id
    import threading
    barrier=threading.Barrier(2)
    def update(amount):
        barrier.wait()
        r=call('PUT',f'/api/credit-cases/{race_id}/inputs',officer,dict(expected_revision=1,inputs={**INPUTS,'AMT_CREDIT':amount}))
        return dict(status=r.status_code,amount=amount)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(update,[310000,320000]))
    saved=call('GET',f'/api/credit-cases/{race_id}',officer).json()
    winner=next((x for x in results if x['status']==200),{})
    check(sorted(x['status'] for x in results)==[200,409] and saved['input_revision']==2 and saved['inputs_json']['AMT_CREDIT']==winner.get('amount'),'TC15 concurrent PUT same revision',results=results,saved_revision=saved['input_revision'])
    # A short read-only benchmark. No SLA is inferred from a small local sample.
    start=time.perf_counter()
    def read(_):
        t=time.perf_counter();r=call('GET',f'/api/credit-cases/{case_id}',officer)
        return dict(status=r.status_code,ms=(time.perf_counter()-t)*1000)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        samples=list(pool.map(read,range(40)))
    elapsed=time.perf_counter()-start
    values=sorted(x['ms'] for x in samples)
    log['benchmark']=dict(requests=40,concurrency=4,endpoint=f'GET /api/credit-cases/{case_id}',p50_ms=statistics.median(values),p95_ms=values[int(.95*len(values))-1],throughput_rps=40/elapsed,errors=sum(x['status']!=200 for x in samples),elapsed_seconds=elapsed,samples=samples,scope='HTTP client creation and round trip included; local short read-only smoke; no SLA supplied')
    # Independent SQL session, SELECT only, restricted to the evidence fixture.
    url=CONFIG.get('DATABASE_URL','')
    if url:
        dsn=url.replace('postgresql+psycopg2://','postgresql://').replace('@postgres:', '@localhost:')
        conn=psycopg2.connect(dsn,connect_timeout=10)
    else:
        conn=psycopg2.connect(host='localhost',port=CONFIG.get('POSTGRES_PORT',5432),dbname=CONFIG.get('POSTGRES_DB','credit_risk'),user=CONFIG.get('POSTGRES_USER','credit_user'),password=CONFIG.get('POSTGRES_PASSWORD','credit_password_demo'),connect_timeout=10)
    conn.set_session(readonly=True)
    sql=dict(case_id=case_id)
    with conn,conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute('SELECT version() AS version, current_database() AS database');sql['server']=dict(cur.fetchone())
        cur.execute('SELECT id, display_name, input_revision, inputs_json FROM credit_cases WHERE id=%s',(case_id,));sql['case']=dict(cur.fetchone())
        cur.execute('SELECT id, case_id, input_revision, inputs_snapshot, model_version, payment_difficulty_probability FROM credit_predictions WHERE case_id=%s ORDER BY id DESC',(case_id,));sql['predictions']=[dict(x) for x in cur.fetchall()]
        cur.execute("SELECT action,entity_id,details_json FROM audit_logs WHERE entity_type='credit_case' AND entity_id=%s ORDER BY id",(case_id,));sql['audit']=[dict(x) for x in cur.fetchall()]
    conn.close()
    check(len(sql['predictions'])==2 and [r['id'] for r in sql['predictions']]==[r['id'] for r in history] and all(r['inputs_snapshot']==h['inputs_snapshot'] for r,h in zip(sql['predictions'],history)),'TC12 independent PostgreSQL equals browser history')
    check(sum(r['action']=='SCORE_CREDIT_CASE' for r in sql['audit'])==2,'TC12 SQL audit has both score events')
    (OUT/'postgresql-verification.json').write_text(json.dumps(sql,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
    artifact=ROOT/'ml-service/artifacts/versions/home-credit-v1-20261108/credit_pipeline.joblib'
    log['local_artifact_sha256']=hashlib.sha256(artifact.read_bytes()).hexdigest()

if __name__=='__main__':
    try: run()
    except Exception as e:
        log['error']=type(e).__name__+': '+str(e)
        raise
    finally:
        log['finished_at']=datetime.now(timezone.utc).isoformat()
        (OUT/'live-api-evidence.json').write_text(json.dumps(log,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
        print(json.dumps(dict(checks=len(log['checks']),failures=sum(not x['pass_'] for x in log['checks']),benchmark=log.get('benchmark',{}),error=log.get('error')),ensure_ascii=False))
