import json, os, requests
s=requests.Session()
r=s.post('http://localhost:8001/api/auth/login',json={'email':os.environ['ADMIN_EMAIL'],'password':os.environ['ADMIN_PASSWORD']})
assert r.status_code==200
with open('/tmp/lenddesk-verification.json') as f: p=json.load(f)
url='http://localhost:8001/api/partners/'+p['partner']
r=s.get(url)
assert r.status_code==200 and r.json()['name']==p['name']
assert s.delete(url).status_code==200
print('PASS record persisted through app restart; verification partner removed')
