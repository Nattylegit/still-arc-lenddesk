import os, sys, asyncio
from pathlib import Path
os.environ.update(MONGO_URL='mongodb://localhost:27017', DB_NAME='test', JWT_SECRET='test-secret-only-not-for-deployment', ADMIN_EMAIL='admin@stillarcfunding.com', ADMIN_PASSWORD='Test-only-password-2026', COOKIE_SECURE='false')
sys.path.insert(0, str(Path(__file__).parents[1] / 'backend'))
from mongomock_motor import AsyncMongoMockClient
from fastapi.testclient import TestClient
import server, auth, crm, db, research
mock = AsyncMongoMockClient().test
for module in (server, auth, crm, db, research): module.db = mock

def test_core_flow():
 with TestClient(server.app) as c:
  assert c.get('/api/partners').status_code == 401
  assert c.post('/api/auth/login',json={'email':os.environ['ADMIN_EMAIL'],'password':'bad'}).status_code == 401
  assert c.post('/api/auth/login',json={'email':os.environ['ADMIN_EMAIL'],'password':os.environ['ADMIN_PASSWORD']}).status_code == 200
  assert c.get('/').status_code == 200
  p=c.post('/api/partners',json={'name':'Partner CPA','category':'cpa'}); assert p.status_code==200,p.text
  pid=p.json()['id']
  assert c.post('/api/partners',json={'name':'Partner CPA LLC','category':'cpa'}).status_code==409
  company=c.post('/api/companies',json={'name':'Arc Welding','segment':'trades','referral_partner_id':pid,'next_action':'Call owner','next_action_due':'2020-01-01'});assert company.status_code==200,company.text
  cid=company.json()['id']
  opp=c.post('/api/opportunities',json={'company_id':cid,'requested_amount':10000,'expected_commission':500});assert opp.status_code==200,opp.text
  oid=opp.json()['id']
  assert c.get('/api/partners/'+pid).json()['linked']['companies'][0]['id']==cid
  assert c.get('/api/opportunities/'+oid).json()['segment']=='trades'
  assert c.post('/api/opportunities/'+oid+'/stage',json={'stage':'funded'}).status_code==400
  assert c.post('/api/opportunities/'+oid+'/commission',json={'commission_status':'paid','confirm':True,'received_commission':500}).status_code==400
  assert c.post('/api/opportunities/'+oid+'/stage',json={'stage':'funded','confirm':True}).status_code==200
  assert c.post('/api/opportunities/'+oid+'/commission',json={'commission_status':'paid','received_commission':500}).status_code==400
  assert c.post('/api/opportunities/'+oid+'/commission',json={'commission_status':'paid','confirm':True,'received_commission':500}).status_code==200
  assert c.post('/api/opportunities/'+oid+'/stage',json={'stage':'lead'}).status_code==409
  t=c.post('/api/tasks',json={'title':'Call CPA','due_date':'2020-01-01'}).json()
  fus=c.get('/api/followups').json();assert any(f.get('task',{}).get('id')==t['id'] for f in fus)
  assert c.put('/api/tasks/'+t['id'],json={**t,'status':'done'}).status_code==200
  assert c.post('/api/activities',json={'entity_type':'partners','entity_id':pid,'kind':'call','summary':'Introduced financing resource'}).status_code==200
  assert c.post('/api/followups/complete',json={'entity_type':'companies','entity_id':cid}).status_code==200
  d=c.get('/api/dashboard').json();assert d['commissions']['received']==500
  assert c.get('/api/export/partners?fmt=csv').status_code==200
  assert c.get('/api/export/companies?fmt=json').status_code==200
  assert c.post('/api/research/fetch',json={'url':'http://127.0.0.1'}).status_code==422
  assert c.post('/api/companies',json={'name':'','email':'bad'}).status_code==422
  assert c.post('/api/auth/change-password',json={'current_password':os.environ['ADMIN_PASSWORD'],'new_password':'Replacement-password-2026'}).status_code==200
  c.post('/api/auth/logout')
  assert c.get('/api/partners').status_code==401
  assert c.post('/api/auth/login',json={'email':os.environ['ADMIN_EMAIL'],'password':'Replacement-password-2026'}).status_code==200

def test_merge_resynchronizes_segment():
 with TestClient(server.app) as c:
  c.post('/api/auth/login',json={'email':os.environ['ADMIN_EMAIL'],'password':'Replacement-password-2026'})
  a=c.post('/api/companies',json={'name':'Merge Source','segment':'trades'}).json()
  b=c.post('/api/companies',json={'name':'Merge Target','segment':'general'}).json()
  o=c.post('/api/opportunities',json={'company_id':a['id']}).json()
  assert c.post('/api/companies/'+b['id']+'/merge',json={'source_id':a['id']}).status_code==200
  linked=c.get('/api/opportunities/'+o['id']).json()
  assert linked['company_id']==b['id'] and linked['segment']=='general'

def test_research_blocks_nonpublic_and_bad_schemes():
 import pytest
 from fastapi import HTTPException
 for url in ['http://127.0.0.1','http://169.254.169.254','http://0.0.0.0','file:///etc/passwd','https://user:pass@example.com']:
  with pytest.raises(HTTPException): research._get(url)

def test_research_extraction():
 x=research._extract('<html><title>Example</title><a href="mailto:hello@example.com">Email</a><h1>Equipment</h1></html>','https://example.com')
 assert x['page_title']=='Example' and x['emails']==['hello@example.com'] and x['name'] is None
