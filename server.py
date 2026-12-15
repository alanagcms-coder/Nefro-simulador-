from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
import os, json, time, secrets, threading, socket
BASE=Path(__file__).resolve().parent
BANK=json.loads((BASE/'bank.json').read_text())
rooms={}; lock=threading.RLock()
def token(): return secrets.token_urlsafe(24)
def update(r):
 if r['phase']=='question' and (time.time()>=r['end'] or len(r['answers'])==len(r['players'])):
  q=BANK[r['idx']]
  for t,p in r['players'].items():
   a=r['answers'].get(t)
   if q['scored'] and a and a['choice']==q['key']: p['score']+=1000; p['speed']+=a['remaining']
  r['phase']='review'
def state(r,t):
 update(r); phase=r['phase']; host=t==r['host']; q=BANK[r['idx']]; review=phase=='review'; players=[]
 for k,p in r['players'].items():
  a=r['answers'].get(k); row={'name':p['name'],'score':p['score'],'speed':p['speed']}
  if review: row.update(choice=a['choice'] if a else None,correct=(a['choice']==q['key']) if a and q['scored'] else None)
  players.append(row)
 players.sort(key=lambda p:(-p['score'],-p['speed'],p['name']))
 return dict(phase=phase,host=host,code=r['code'],idx=r['idx'],total=len(BANK),remaining=max(0,r['end']-time.time()),players=players,answered=len(r['answers']),mine=r['answers'].get(t),question=({k:v for k,v in q.items() if k in ['n','question','context','options']} if phase=='question' else q if review else None))
class Handler(BaseHTTPRequestHandler):
 def send(self,obj,status=200):
  b=json.dumps(obj,ensure_ascii=False).encode(); self.send_response(status); self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(b)
 def do_GET(self):
  if self.path=='/':
   b=(BASE/'index.html').read_bytes(); self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.end_headers(); self.wfile.write(b)
  else: self.send({'error':'No encontrado'},404)
 def do_POST(self):
  try:
   if int(self.headers.get('Content-Length',0))>8192: raise ValueError('Solicitud demasiado grande')
   d=json.loads(self.rfile.read(int(self.headers.get('Content-Length',0)))); action=self.path.strip('/')
   with lock:
    if action=='create':
     code=str(secrets.randbelow(900000)+100000)
     while code in rooms: code=str(secrets.randbelow(900000)+100000)
     t=token(); rooms[code]=dict(code=code,host=t,players={},idx=0,phase='lobby',end=0,answers={}); return self.send({'code':code,'token':t})
    r=rooms.get(str(d.get('code',''))); t=d.get('token')
    if not r: raise ValueError('Sala no encontrada')
    if action=='join':
     name=str(d.get('name','')).strip()[:40]
     if not name or r['phase']!='lobby' or len(r['players'])>=10 or any(p['name'].casefold()==name.casefold() for p in r['players'].values()): raise ValueError('Nombre repetido, sala llena o partida iniciada')
     t=token(); r['players'][t]=dict(name=name,score=0,speed=0); return self.send({'code':r['code'],'token':t})
    if t!=r['host'] and t not in r['players']: raise ValueError('Sesion invalida')
    update(r)
    if action=='start' and t==r['host'] and r['phase']=='lobby' and len(r['players'])>=2: r.update(phase='question',end=time.time()+60)
    elif action=='next' and t==r['host'] and r['phase']=='review':
     if r['idx']==len(BANK)-1: r['phase']='finished'
     else: r.update(idx=r['idx']+1,phase='question',end=time.time()+60,answers={})
    elif action=='answer' and t in r['players'] and r['phase']=='question' and t not in r['answers'] and d.get('idx')==r['idx'] and type(d.get('choice')) is int and 0<=d['choice']<4: r['answers'][t]=dict(choice=d['choice'],remaining=max(0,r['end']-time.time()))
    elif action!='state': raise ValueError('Accion no disponible')
    return self.send(state(r,t))
  except (ValueError,TypeError,KeyError) as e: self.send({'error':str(e)},400)
if __name__=='__main__':
 s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
 try: s.connect(('192.0.2.1',80)); ip=s.getsockname()[0]
 except OSError: ip='127.0.0.1'
 finally: s.close()
 print(f'Nefro Quiz: http://{ip}:8080 (anfitrion local: http://localhost:8080)',flush=True)
 ThreadingHTTPServer(('0.0.0.0',int(os.environ.get("PORT","8080"))),Handler).serve_forever()
