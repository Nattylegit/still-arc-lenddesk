import os, json, uuid
import requests
s=requests.Session()
base='http://localhost:8001/api'
def call(method,path,body=None,expected=200):
    r=s.request(method,base+path,json=body,timeout=30)
    assert r.status_code==expected,(path,r.status_code,r.text[:300])
    return r.json() if 'application/json' in r.headers.get('content-type','') else r.text
call('GET','/partners',expected=401)
call('POST','/auth/login',{'email':os.environ['ADMIN_EMAIL'],'password':os.environ['ADMIN_PASSWORD']})
print('PASS authentication')
suffix=uuid.uuid4().hex[:8]
p=call('POST','/partners',{'name':'Verification CPA '+suffix,'category':'cpa'})
c=call('POST','/companies',{'name':'Verification Welding '+suffix,'segment':'trades','referral_partner_id':p['id']})
o=call('POST','/opportunities',{'company_id':c['id'],'requested_amount':10000})
t=call('POST','/tasks',{'title':'Verification task '+suffix,'due_date':'2026-11-05'})
assert call('GET','/partners/'+p['id'])['linked']['companies'][0]['id']==c['id']
assert call('GET','/opportunities/'+o['id'])['segment']=='trades'
call('PUT','/tasks/'+t['id'],{'title':t['title'],'status':'done'})
call('GET','/dashboard')
call('GET','/export/partners?fmt=csv')
call('GET','/export/companies?fmt=json')
print('PASS linked referral, company, opportunity, task, dashboard and exports')
call('POST','/research/fetch',{'url':'http://127.0.0.1'},expected=422)
print('PASS private-network research protection')
call('DELETE','/tasks/'+t['id'])
call('DELETE','/opportunities/'+o['id'])
call('DELETE','/companies/'+c['id'])
with open('/tmp/lenddesk-verification.json','w') as f: json.dump({'partner':p['id'],'name':p['name']},f)
print('Persistence marker prepared; other verification records removed')
