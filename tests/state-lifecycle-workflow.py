"""Isolated observer drain, authenticated heartbeats, repairs, settings and race IDs."""
import json,os,socket,sys,tempfile,threading,time
from pathlib import Path
from types import SimpleNamespace
from urllib.request import Request,urlopen,build_opener,ProxyHandler
from urllib.error import HTTPError
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'desktop'),str(ROOT/'scripts/proxy')]
from observer import RaceObserver,collection_route
from service import Service,LocalServer,make_handler
import service as service_module
from storage import atomic_json

def until(predicate,message,seconds=15):
 end=time.monotonic()+seconds
 while time.monotonic()<end:
  if predicate():return
  time.sleep(.02)
 raise AssertionError(message)

def port():
 with socket.socket() as s:s.bind(('127.0.0.1',0));return s.getsockname()[1]

# Limit normal decoding to supported routes. Debug capture is a separate explicit mode.
for suffix in ('load/index','trained_chara/load','single_mode_free/check_event','idle_single_mode/end',
               'room_match/get_saved_race_result_list','challenge_match/race_start','new_event/race_replay'):
 assert collection_route('/\x75mamusume/'+suffix+'?fixture=1')
for suffix in ('payment/index','circle_chat/index','user/settings','champions/get_race_history_info'):
 assert not collection_route('/\x75mamusume/'+suffix+'?fixture=race')
with tempfile.TemporaryDirectory(prefix='shop-capture-') as name:
 root=Path(name)
 o=RaceObserver();o.output_path=str(root/'races');o.settings_path=str(root/'settings.json')
 route='/\x75mamusume/single_mode_venus/check_event'
 payload=json.dumps(dict(data=dict(chara_info=dict(turn=78,single_mode_chara_id=3,start_time=1,card_id=100101,
                    viewer_id='private',skill_array=[dict(skill_id=99,level=1,unneeded='private')]),private='private'))).encode()
 for mode in ('full','off'):
  atomic_json(root/'settings.json',dict(collectionEnabled=True,responseArchive=mode))
  o._export(payload,'',None,route=route)
  assert 'private' not in (root/'cache/final-shop.json').read_text()
  assert not (root/'cache/api-trace.jsonl').exists() and not (root/'cache/responses').exists()
 atomic_json(root/'settings.json',dict(collectionEnabled=False))
 before=(root/'cache/final-shop.json').read_bytes()
 o._export(payload.replace(b'100101',b'100102'),'',None,route=route)
 assert (root/'cache/final-shop.json').read_bytes()==before
 o.done()

# Exercise accepted response -> real extraction -> atomic race files -> graceful drain.
with tempfile.TemporaryDirectory(prefix='capture-drain-') as name:
 o=RaceObserver();o.output_path=name
 started,release=threading.Event(),threading.Event();original=o._export
 def delayed(*args,**kwargs):started.set();assert release.wait(5);return original(*args,**kwargs)
 o._export=delayed
 o.stage='inspect'
 route='/\x75mamusume/room_match/result'
 for i in range(5):
  f=SimpleNamespace(id=str(i),client_conn=SimpleNamespace(id='fixture-client',sni='api.games.\x75mamusume.com'),request=SimpleNamespace(host_header='api.games.\x75mamusume.com',method='POST',scheme='https',port=443,host='api.games.\x75mamusume.com',path=route),response=SimpleNamespace(status_code=200,raw_content=json.dumps({'data':{'race_scenario':'synthetic-'+str(i)}}).encode(),headers={}))
  o.response(f)
 assert started.wait(2) and len(o.pending)==5
 closed=threading.Thread(target=o.done);closed.start()
 time.sleep(.05);assert closed.is_alive(),'Shutdown did not wait for accepted exports'
 release.set();closed.join(5);assert not closed.is_alive()
 races=[json.loads(p.read_text()) for p in Path(name).glob('*.json')]
 assert len(races)==5 and {r['race_scenario'] for r in races}=={'synthetic-'+str(i) for i in range(5)}
 assert not list(Path(name).glob('*.partial'))

# Unchanged observer status is still delivered as a heartbeat, even if the first is lost.
o=RaceObserver();receiver=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);receiver.bind(('127.0.0.1',0));receiver.settimeout(2)
o.status_udp_port=receiver.getsockname()[1]
o._write_status(force=True);receiver.recvfrom(16384)
o._write_status(force=True);assert json.loads(receiver.recvfrom(16384)[0])['status']['state']=='starting'
o.done();receiver.close()

with tempfile.TemporaryDirectory(prefix='state-lifecycle-') as name:
 data=Path(name)/'isolated-data';app=Service(data,no_proxy=True,proxy_port=port())
 app.game_active=lambda:False;app.updater.game_active=app.game_active
 server=LocalServer(('127.0.0.1',0),make_handler(app));app.server=server
 assert server.server_port not in (4317,4327)
 thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
 opener=build_opener(ProxyHandler({}));url=f'http://127.0.0.1:{server.server_port}'
 def api(path,body=None):
  headers={'Origin':url,'X-UmaTrace-CSRF':app.csrf,'Content-Type':'application/json'}
  request=Request(url+'/api/'+path,data=None if body is None else json.dumps(body).encode(),headers=headers)
  try:
   with opener.open(request,timeout=5) as response:return response.status,json.load(response)
  except HTTPError as e:return e.code,json.load(e)
 supervisor=None
 try:
  before=api('settings')[1];disk=app.settings_path.read_bytes()
  assert api('settings',{'collectionEnabled':False,'exportDirectory':'relative-folder'})[0]==400
  assert api('settings')[1]==before and app.settings_path.read_bytes()==disk
  def denied(path,*args,**kwargs):
   if path==app.settings_path:raise OSError('synthetic disk failure')
   return atomic_json(path,*args,**kwargs)
  with patch.object(service_module,'atomic_json',denied):
   assert api('settings',{'collectionEnabled':False})[0]==500
   assert api('preferences',{'theme':'light'})[0]==500
  assert api('settings')[1]==before and app.settings_path.read_bytes()==disk
  assert api('settings',{'anonymizeExports':False})[0]==200

  app.inbox.joinpath('bundle.json').write_text(json.dumps([{'title':x} for x in ['A','B','C']]))
  rows=api('races?summary=1')[1]['races'];prior=next(r for r in rows if r['id']=='bundle~1')
  tags={'capture-bundle~1':['B-tag'],'capture-bundle~2':['C-tag']}
  assert api('preferences',{'raceTags':tags})[0]==200
  assert api('races/delete',{'id':'bundle~0'})[0]==200
  rows=api('races?summary=1')[1]['races'];assert {r['id'] for r in rows}=={'bundle~1','bundle~2'}
  assert next(r for r in rows if r['id']=='bundle~1')['sha256']==prior['sha256']
  assert api('races/bundle~1')[1]['data'][0]['title']=='B'
  assert api('preferences')[1]['raceTags']==tags
  assert api('races/delete',{'id':'bundle~0'})[0]==400
  assert api('races/delete',{'id':'bundle~1'})[0]==200
  assert api('races/bundle~2')[1]['data'][0]['title']=='C'
  assert api('races/delete',{'id':'bundle~2'})[0]==200 and not app.inbox.joinpath('bundle.json').exists()

  # Slots survive deleting the last race and restoring the bundle out of order.
  def bin_api(action='list', **fields):
   return api('races/recycle-bin',dict(action=action,**fields))
  items=bin_api()[1]['items']
  tokens={item['entry']['id']:item['token'] for item in items}
  assert len(tokens)==3
  # A damaged item must not lock users out of the remaining archived races.
  damaged=data/'recycle-bin'/('0'*32+'.race')
  damaged.write_bytes(b'incomplete')
  snapshot=bin_api()[1]
  assert snapshot['unreadable']==1 and len(snapshot['items'])==3
  assert bin_api('empty',revision=snapshot['revision'],confirm='empty')[0]==400
  for i in (1,2,0):
   restored=bin_api('restore',token=tokens[f'bundle~{i}'])
   assert restored[0]==200 and restored[1]['entry']['id']==f'bundle~{i}',restored
   assert api(f'races/bundle~{i}')[1]['data'][0]['title']=='ABC'[i]
  assert damaged.read_bytes()==b'incomplete'
  damaged.unlink()
  assert api('races/bundle~1')[1]['sha256']==prior['sha256']
  assert api('preferences')[1]['raceTags']==tags
  assert bin_api('restore',token=tokens['bundle~1'])[0]==400
  assert bin_api('restore',token='../bundle')[0]==400
  assert not bin_api()[1]['items']
  assert api('races/delete',{'id':'bundle~1','sha256':'0'*64})[0]==400
  with patch('race_recycle.atomic_bytes',side_effect=OSError('disk full')):
   assert api('races/delete',{'id':'bundle~1'})[0]==500
  assert api('races/bundle~1')[1]['sha256']==prior['sha256'] and not bin_api()[1]['items']
  # A reused ID never silently overwrites a live race. Keep exact original bytes.
  single=app.inbox/'observed-test.json'
  original_bytes=b'{"title": "old", "id": 9007199254740993}\n'
  single.write_bytes(original_bytes)
  stamp=single.stat().st_mtime_ns
  token=bin_api('move',id='observed-test~0')[1]['token']
  assert not single.exists()
  single.write_bytes(b'{"title":"new"}')
  assert bin_api('restore',token=token)[0]==400
  assert single.read_bytes()==b'{"title":"new"}'
  first=bin_api()[1]
  other=bin_api('move',id='observed-test~0')[1]['token']
  assert bin_api('empty',revision=first['revision'],confirm='empty')[0]==400
  assert bin_api('purge',token=other)[0]==400
  assert bin_api('purge',token=other,confirm='purge')[0]==200
  assert bin_api('restore',token=token)[0]==200
  assert single.read_bytes()==original_bytes and single.stat().st_mtime_ns==stamp
  assert api('races/delete',{'id':'observed-test~0'})[0]==200
  assert bin_api('empty',revision=bin_api()[1]['revision'],confirm='empty')[0]==200
  assert not bin_api()[1]['items'] and not single.exists()

  # Expiry counts from deletion. An old race, a bad clock or a failed
  # settings write can never opt a user into cleanup.
  from datetime import datetime,timedelta,timezone
  assert before['recycleBinDays']==0
  for invalid in (1,True,30.0,'30',None,-1):
   assert api('settings',{'recycleBinDays':invalid})[0]==400
  def removed(name,when):
   (app.inbox/(name+'.json')).write_text('{"title":"Old race","raced_at":"2019-01-01T00:00:00Z"}')
   key=bin_api('move',id=name+'~0')[1]['token']
   path=data/'recycle-bin'/(key+'.race')
   line,raw=path.read_bytes().split(b'\n',1)
   header=json.loads(line)
   header['deletedAt']=when
   path.write_bytes(json.dumps(header).encode()+b'\n'+raw)
   return path
  now=datetime.now(timezone.utc)
  old=removed('old-race',(now-timedelta(days=65)).isoformat())
  recent=removed('recent',(now-timedelta(days=29)).isoformat())
  unknown=removed('unknown','not a timestamp')
  damaged=removed('corrupt',(now-timedelta(days=35)).isoformat())
  damaged.write_bytes(damaged.read_bytes()+b'changed')
  app.recycle_bin.expire(now+timedelta(days=90))
  assert old.exists() and recent.exists()
  with patch.object(service_module,'atomic_json',denied):
   assert api('settings',{'recycleBinDays':30})[0]==500
  assert api('settings')[1]['recycleBinDays']==0 and old.exists()
  assert api('settings',{'recycleBinDays':30})[1]['recycleBinDays']==30
  assert not old.exists() and recent.exists() and unknown.exists() and damaged.exists()
  app.recycle_bin.expire(now+timedelta(days=1)-timedelta(microseconds=1))
  assert recent.exists()
  app.recycle_bin.expire(now+timedelta(days=1))
  assert not recent.exists() and unknown.exists() and damaged.exists()
  assert api('settings',{'recycleBinDays':0})[1]['recycleBinDays']==0
  kept=removed('retained',(now-timedelta(days=100)).isoformat())
  assert len(bin_api()[1]['items'])==3 and kept.exists()
  assert bin_api('empty',revision=bin_api()[1]['revision'],confirm='empty')[0]==200

  # A race beyond the first summary page comes back to its original slot.
  archive=app.inbox/'archive.json'
  archive.write_text(json.dumps([{'title':str(i)} for i in range(205)]))
  old=bin_api('move',id='archive~203')[1]['token']
  assert bin_api('restore',token=old)[1]['entry']['title']=='203'
  assert api('races/archive~203')[1]['data']==[{'title':'203'}]
  archive.unlink()

  # Repair through the actual API resumes the same supervisor after startup failed.
  calls=[]
  def ensure():
   calls.append(1)
   if len(calls)==1:raise ValueError('synthetic certificate fault')
  app.ensure_certificate=ensure;app.certificate=lambda **kwargs:{'exists':True,'trusted':False}
  app.no_proxy=False
  def command(*args):return [sys.executable,str(ROOT/'tests/collector-lifecycle-child.py'),*args]
  if os.name=='nt':(data/'cache/fixture-nested').touch()
  with patch.object(service_module,'command',command):
   supervisor=threading.Thread(target=app.supervise,daemon=True);supervisor.start()
   until(lambda:app.proxy_state=='certificate_error','Certificate fault was not surfaced')
   time.sleep(1.1);assert len(calls)==1 and supervisor.is_alive(),'Supervisor retried prompts or exited'
   import capture_store
   with patch.object(capture_store,'load_store',lambda *a,**k:None):assert api('certificate/prepare',{})[0]==200
   until(lambda:app.proxy_status()['listening'],'Certificate repair did not restart collection')
   child=app.proxy;assert child is not None
   nested=int((data/'cache/fixture-started').read_text())
   if os.name=='nt':assert nested!=child.pid,'The bootloader-style fixture did not fork'
   # Malformed/unauthenticated updates cannot extend a collector lease.
   time.sleep(.2);previous=app.collector_status_at
   sender=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
   sender.sendto(json.dumps({'token':'wrong','status':{'state':'running'}}).encode(),app.status_socket.getsockname());sender.close()
   # Force a synthetic transport stall; only this owned test child is terminated.
   with app.lock:
    (data/'cache/fixture-stall').touch()
    until(lambda:app.proxy_status()['state']=='stalled','Stale collector was still reported ready',9)
    status=api('health')[1]['proxy'];assert not status['listening'] and not status['gameConnected']
    (data/'cache/fixture-stall').unlink()
    # A fresh heartbeat recovers a transient stall before supervision intervenes.
    until(lambda:app.proxy_status()['listening'],'Fresh heartbeat did not recover readiness')
   assert app.proxy is child and child.poll() is None
   # A persistent stall is restarted by the supervisor, using only its own child.
   (data/'cache/fixture-stall').touch()
   until(lambda:child.poll() is not None,'Stalled child was not stopped',20)
   if os.name=='nt':
    import ctypes
    kernel=ctypes.WinDLL('kernel32');kernel.OpenProcess.argtypes=[ctypes.c_uint32,ctypes.c_int,ctypes.c_uint32];kernel.OpenProcess.restype=ctypes.c_void_p;kernel.WaitForSingleObject.argtypes=[ctypes.c_void_p,ctypes.c_uint32];kernel.CloseHandle.argtypes=[ctypes.c_void_p]
    handle=kernel.OpenProcess(0x100000,False,nested)
    if handle:
     try:assert kernel.WaitForSingleObject(handle,0)==0,'A frozen-worker descendant was left running'
     finally:kernel.CloseHandle(handle)
   (data/'cache/fixture-stall').unlink(missing_ok=True)
   until(lambda:app.proxy is not None and app.proxy is not child and app.proxy_status()['listening'],'Collector did not restart',20)
   (data/'cache/fixture-drain').touch()
   app.closed.set();supervisor.join(12);assert not supervisor.is_alive()
   assert (data/'cache/fixture-drained').exists(),'Service killed a fresh drain after its normal stop timeout'
 finally:
  app.shutdown();server.shutdown();server.server_close();app.status_socket.close()
  if supervisor:supervisor.join(12)
print('State lifecycle: accepted exports drained; fresh authenticated heartbeats, stalled-child recovery, certificate repair, atomic settings, and stable race IDs passed.')
