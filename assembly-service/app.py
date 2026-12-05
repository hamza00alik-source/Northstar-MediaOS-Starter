import json, os, tempfile, subprocess
from pathlib import Path
from urllib.parse import urlencode, urlsplit
import httpx
from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

SUPABASE_URL=os.environ['SUPABASE_URL'].rstrip('/')
SUPABASE_KEY=os.environ['SUPABASE_ANON_KEY']
app=FastAPI(title='Northstar temporary assembler')
app.add_middleware(CORSMiddleware,allow_origins=['https://northstar-mediaos.pages.dev'],allow_methods=['POST','GET','OPTIONS'],allow_headers=['Authorization','Content-Type','apikey'])
class Assemble(BaseModel):
    job_ids:list[str]=Field(min_length=2,max_length=12)
@app.get('/health')
def health(): return {'ok':True}
def probe(p):
    r=subprocess.run(['ffprobe','-v','error','-show_entries','stream=codec_type,codec_name,width,height,r_frame_rate','-of','json',str(p)],capture_output=True,text=True,timeout=20)
    if r.returncode: raise HTTPException(422,'Invalid video clip')
    streams=json.loads(r.stdout).get('streams',[])
    v=next((x for x in streams if x.get('codec_type')=='video'),None)
    if not v: raise HTTPException(422,'Clip has no video stream')
    return (v.get('codec_name'),v.get('width'),v.get('height'),v.get('r_frame_rate'))
@app.post('/assemble')
def assemble(data:Assemble,authorization:str=Header(default='')):
    if not authorization.startswith('Bearer '): raise HTTPException(401,'Sign in required')
    token=authorization[7:]
    headers={'apikey':SUPABASE_KEY,'Authorization':'Bearer '+token}
    ids=list(dict.fromkeys(data.job_ids))
    with httpx.Client(timeout=30,follow_redirects=False) as c:
        u=c.get(SUPABASE_URL+'/auth/v1/user',headers=headers)
        if u.status_code!=200 or not u.json().get('id'): raise HTTPException(401,'Invalid session')
        q=urlencode({'select':'id,project_id,status,result_data,model','id':'in.('+','.join(ids)+')'})
        r=c.get(SUPABASE_URL+'/rest/v1/generation_jobs?'+q,headers=headers)
        if r.status_code!=200: raise HTTPException(403,'Cannot read selected jobs')
        rows={x['id']:x for x in r.json()}
        if len(rows)!=len(ids): raise HTTPException(404,'One or more jobs not found')
        jobs=[rows[x] for x in ids]
        if len({x['project_id'] for x in jobs})!=1 or any(x['status']!='completed' for x in jobs): raise HTTPException(409,'Choose completed clips from one project')
        if any(x.get('model')!='agnes-video-2.5-flash' for x in jobs): raise HTTPException(422,'Only Agnes Flash clips are supported')
        urls=[]
        for x in jobs:
            raw=(x.get('result_data') or {}).get('url')
            if not isinstance(raw,str): raise HTTPException(422,'Clip URL missing')
            p=urlsplit(raw); h=(p.hostname or '').lower()
            if p.scheme!='https' or not h.endswith('.agnes-ai.space') or p.username or p.password or (p.port and p.port!=443) or not p.path.lower().endswith('.mp4'): raise HTTPException(422,'Provider URL rejected')
            urls.append(raw)
    tmp=tempfile.TemporaryDirectory(prefix='northstar-'); root=Path(tmp.name)
    try:
        clips=[]; total=0
        with httpx.Client(timeout=httpx.Timeout(120,connect=20),follow_redirects=False) as c:
            for i,url in enumerate(urls):
                p=root/f'clip-{i:02d}.mp4'; n=0
                with c.stream('GET',url,headers={'Accept':'video/mp4'}) as r:
                    if r.status_code!=200: raise HTTPException(502,'Provider clip download failed')
                    with p.open('wb') as out:
                        for chunk in r.iter_bytes(1024*1024):
                            n+=len(chunk); total+=len(chunk)
                            if n>500*1024*1024 or total>900*1024*1024: raise HTTPException(413,'Assembly size limit exceeded')
                            out.write(chunk)
                with p.open('rb') as f:
                    f.seek(4)
                    if f.read(4)!=b'ftyp': raise HTTPException(422,'Invalid MP4 file')
                clips.append(p)
        profiles=[probe(p) for p in clips]
        if any(x!=profiles[0] for x in profiles[1:]): raise HTTPException(422,'Clips use different video formats; direct joining is not safe')
        manifest=root/'concat.txt'
        manifest.write_text(''.join("file '"+p.name+"'\\n" for p in clips))
        out=root/'northstar-film.mp4'
        run=subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-f','concat','-safe','0','-i',str(manifest),'-c','copy','-movflags','+faststart',str(out)],cwd=root,capture_output=True,timeout=180)
        if run.returncode or not out.exists(): raise HTTPException(500,'FFmpeg assembly failed')
        probe(out)
    except Exception:
        tmp.cleanup(); raise
    def body():
        try:
            with out.open('rb') as f:
                while chunk:=f.read(1024*1024): yield chunk
        finally: tmp.cleanup()
    return StreamingResponse(body(),media_type='video/mp4',headers={'Content-Disposition':'attachment; filename=northstar-film.mp4','Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})
