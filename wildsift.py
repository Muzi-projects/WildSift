import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
import threading, queue, shutil, csv, tempfile, json, time, hashlib
from datetime import datetime
from PIL import ImageDraw
from PIL import Image, ImageTk, ImageOps

IMG={'.jpg','.jpeg','.png','.webp','.tif','.tiff','.bmp'}
RAW={'.raw','.dng','.cr2','.cr3','.nef','.arw','.orf','.rw2','.raf'}

def scan(root):
    groups={}
    for p in sorted(root.rglob('*')):
        if p.is_file() and p.suffix.lower() in IMG|RAW:
            groups.setdefault((p.parent,p.stem.casefold()),[]).append(p)
    return list(groups.values())

def classify(score, threshold=.35):
    return 'Animales' if score>=threshold else 'Revisar' if score>=.10 else 'Sin detección'

def score_image(model, image, precise):
    w,h=image.size
    regions=[(image,0,0)]
    if precise:
        regions += [(image.crop((int(w*x),int(h*y),int(w*min(x+.6,1)),int(h*min(y+.6,1)))),int(w*x),int(h*y)) for x in (0,.4) for y in (0,.4)]
    best=0.; boxes=[]
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/'image.jpg'
        for region,ox,oy in regions:
            region.save(p,quality=95)
            result=model.single_image_detection(str(p),det_conf_thres=.05)
            det=result['detections']
            if hasattr(det,'class_id'):
                scores=[float(c) for k,c in zip(det.class_id,det.confidence) if int(k)==0]
                if hasattr(det,"xyxy"):
                    for k,c,b in zip(det.class_id,det.confidence,det.xyxy):
                        if int(k)==0: boxes.append([float(b[0])+ox,float(b[1])+oy,float(b[2])+ox,float(b[3])+oy,float(c)])
            elif isinstance(det,list):
                scores=[float(x.get('confidence',x.get('conf'))) for x in det if str(x['category']).lower() in ('animal','0')]
            else: raise ValueError('Formato de detección desconocido')
            best=max([best]+scores)
    return best,boxes

TRANSLATIONS=[('Versión', 'Versió', 'Version'), ('Selecciona una carpeta de fotografías', 'Selecciona una carpeta de fotografies', 'Select a photo folder'), ('Abrir carpeta', 'Obrir carpeta', 'Open folder'), ('Modo preciso (sectores)', 'Mode precís (sectors)', 'Precise mode (tiles)'), ('Analizar', 'Analitzar', 'Analyze'), ('Detener', 'Aturar', 'Stop'), ('Exportar animales', 'Exportar animals', 'Export animals'), ('Preparado', 'Preparat', 'Ready'), ('Todas', 'Totes', 'All'), ('Animales', 'Animals', 'Animals'), ('Revisar', 'Revisar', 'Review'), ('Sin detección', 'Sense detecció', 'No detection'), ('Error', 'Error', 'Error'), ('Archivo', 'Fitxer', 'File'), ('Estado', 'Estat', 'Status'), ('Puntuación', 'Puntuació', 'Score'), ('Selecciona una fotografía', 'Selecciona una fotografia', 'Select a photo'), ('Deshacer', 'Desfer', 'Undo'), ('Avanzar al clasificar', 'Avançar en classificar', 'Auto advance'), ('Ctrl / Mayús: selección múltiple · Flechas: navegar', 'Ctrl / Maj: selecció múltiple · Fletxes: navegar', 'Ctrl / Shift: multi-select · Arrows: navigate'), ('Umbral animal', 'Llindar animal', 'Animal threshold'), ('Ráfaga ± 10 s', 'Ràfega ± 10 s', 'Burst ± 10 s'), ('No se pudo guardar: ', 'No s’ha pogut desar: ', 'Could not save: '), ('Sesión recuperada: ', 'Sessió recuperada: ', 'Session restored: '), (' grupos', ' grups', ' groups'), ('Sesión', 'Sessió', 'Session'), ('Ráfaga', 'Ràfega', 'Burst'), ('No hay fecha EXIF de captura.', 'No hi ha data EXIF de captura.', 'No EXIF capture date.'), ('Repetir análisis y sustituir la sesión guardada?', 'Repetir l’anàlisi i substituir la sessió desada?', 'Repeat analysis and replace saved session?'), ('Cargando modelo (primera vez: descarga de pesos)…', 'Carregant el model (primer cop: descàrrega de pesos)…', 'Loading model (first run: downloading weights)…'), ('Procesadas: ', 'Processades: ', 'Processed: '), ('Restante aprox. ', 'Temps restant aprox. ', 'Remaining approx. '), ('Error de inicio', 'Error d’inici', 'Startup error'), ('Detenido', 'Aturat', 'Stopped'), ('Terminado', 'Acabat', 'Finished'), (' con animales', ' amb animals', ' with animals'), (' errores', ' errors', ' errors'), ('Vista previa no disponible', 'Previsualització no disponible', 'Preview unavailable'), ('Sin fotografías en esta vista', 'Sense fotografies en aquesta vista', 'No photos in this view'), ('Destino', 'Destinació', 'Destination'), ('Elige una carpeta fuera del origen', 'Tria una carpeta fora de l’origen', 'Choose a folder outside the source'), ('Exportación incompleta', 'Exportació incompleta', 'Incomplete export'), ('Exportación', 'Exportació', 'Export'), (' archivos copiados en ', ' fitxers copiats a ', ' files copied to ')]

class App:
    def __init__(self,root):
        self.root=root; self.lang='es'; self.labels={}; self.status_raw='Preparado';
        try: self.lang=json.loads((Path.home()/'.wildsift_language.json').read_text())
        except Exception: pass
        if self.lang not in ('es','ca','en'): self.lang='es'
        self.root=root; self.rows=[]; self.q=queue.Queue(); self.stop=threading.Event(); self.source=None; self.busy=False; self.history=[]; self.zoom=1.; self.started=0; self.threshold=tk.DoubleVar(value=.35); self.thumb_refs=[]; self.last_preview=None
        assets=Path(__file__).resolve().parent
        self.logo_image=Image.open(assets/'wildsift_logo.png').convert('RGBA')
        self.window_icon=ImageTk.PhotoImage(self.logo_image.resize((64,64),Image.Resampling.LANCZOS))
        root.iconphoto(True,self.window_icon)
        if __import__('sys').platform=='win32':
            root.iconbitmap(default=str(assets/'wildsift_v032.ico'))
        root.title('WildSift · Field Edition 1.0 RC2'); root.geometry('1100x720'); root.minsize(800,550)
        root.configure(bg='#20251c')
        style=ttk.Style(root); style.theme_use('clam')
        style.configure('.',background='#30372a',foreground='#e5e6d8',fieldbackground='#242a21',font=('Segoe UI',10))
        style.configure('TButton',background='#48583a',padding=6); style.map('TButton',background=[('active','#65764b')])
        style.configure('Treeview',background='#242a21',fieldbackground='#242a21',foreground='#e5e6d8',rowheight=27)
        style.map('Treeview',background=[('selected','#536841')]); style.configure('Treeview.Heading',background='#424b34')
        style.configure('Horizontal.TProgressbar',background='#9bb16d',troughcolor='#242a21')
        banner=tk.Canvas(root,height=22,bg='#454b32',highlightthickness=0); banner.pack(fill='x')
        def camo(e):
            banner.delete('all')
            for x in range(-40,e.width,100):
                banner.create_polygon(x,0,x+60,0,x+82,12,x+38,22,x+5,16,fill='#777956',outline='')
                banner.create_polygon(x+55,0,x+95,0,x+110,22,x+75,22,x+68,9,fill='#292e22',outline='')
        banner.bind('<Configure>',camo)
        top=ttk.Frame(root,padding=14); top.pack(fill='x')
        flags=ttk.Frame(top); flags.pack(anchor='e')
        self.flag_refs=[]
        for code in ('es','ca','en'):
            im=Image.new('RGB',(30,20),'#ffda44'); d=ImageDraw.Draw(im)
            if code=='es':
                d.rectangle((0,0,29,4),fill='#aa151b'); d.rectangle((0,15,29,19),fill='#aa151b')
            elif code=='ca':
                for y in (2,6,10,14): d.rectangle((0,y,29,y+1),fill='#da121a')
            else:
                d.rectangle((0,0,29,19),fill='#234078'); d.line((0,0,29,19),fill='white',width=5); d.line((0,19,29,0),fill='white',width=5); d.line((0,0,29,19),fill='#c8102e',width=2); d.line((0,19,29,0),fill='#c8102e',width=2); d.line((15,0,15,19),fill='white',width=7); d.line((0,10,29,10),fill='white',width=7); d.line((15,0,15,19),fill='#c8102e',width=4); d.line((0,10,29,10),fill='#c8102e',width=4)
            photo=ImageTk.PhotoImage(im); self.flag_refs.append(photo); ttk.Button(flags,image=photo,text=code.upper(),compound='left',command=lambda c=code:self.language(c)).pack(side='left')
        ttk.Label(top,text='WILDSIFT  /  FIELD EDITION',font=('Segoe UI',22,'bold')).pack(anchor='w')
        ttk.Label(top,text='Versión 1.0 RC2  ·  09/12/2026  ·  Muzi').pack(anchor='w')
        self.path=tk.StringVar(value='Selecciona una carpeta de fotografías')
        ttk.Label(top,textvariable=self.path).pack(anchor='w',pady=8)
        bar=ttk.Frame(top); bar.pack(fill='x')
        self.choose=ttk.Button(bar,text='Abrir carpeta',command=self.pick); self.choose.pack(side='left')
        self.precise=tk.BooleanVar(value=True); ttk.Checkbutton(bar,text='Modo preciso (sectores)',variable=self.precise).pack(side='left',padx=12)
        self.start=ttk.Button(bar,text='Analizar',command=self.run); self.start.pack(side='left')
        ttk.Button(bar,text='Detener',command=self.stop.set).pack(side='left',padx=5)
        self.export=ttk.Button(bar,text='Exportar animales',command=self.save); self.export.pack(side='right')
        self.header_logo=ImageTk.PhotoImage(self.logo_image.resize((64,64),Image.Resampling.LANCZOS))
        ttk.Label(bar,image=self.header_logo).pack(side='right',padx=8)
        self.status=tk.StringVar(value='Preparado'); ttk.Label(top,textvariable=self.status).pack(anchor='w',pady=8)
        self.progress=ttk.Progressbar(top); self.progress.pack(fill='x')
        pane=ttk.Panedwindow(root,orient='horizontal'); pane.pack(fill='both',expand=True,padx=14,pady=8)
        left=ttk.Frame(pane); right=ttk.Frame(pane); pane.add(left,weight=1); pane.add(right,weight=2)
        self.filter=tk.StringVar(value='Todas'); cb=ttk.Combobox(left,textvariable=self.filter,values=['Todas','Animales','Revisar','Sin detección','Error'],state='readonly'); self.cb=cb; cb.pack(fill='x'); cb.bind('<<ComboboxSelected>>',lambda e:self.filter_changed())
        self.tree=ttk.Treeview(left,columns=('state','score'),show='tree headings'); self.tree.heading('#0',text='Archivo'); self.tree.heading('state',text='Estado'); self.tree.heading('score',text='Puntuación'); self.tree.column('#0',width=160); self.tree.column('state',width=110); self.tree.column('score',width=80); self.tree.pack(side='left',fill='both',expand=True); scroll=ttk.Scrollbar(left,orient='vertical',command=self.tree.yview); scroll.pack(side='right',fill='y'); self.tree.configure(yscrollcommand=scroll.set); self.tree.tag_configure('Animales',foreground='#b8d78e'); self.tree.tag_configure('Revisar',foreground='#e3bd78'); self.tree.tag_configure('Error',foreground='#ff9b88'); self.tree.bind('<<TreeviewSelect>>',self.preview)
        self.right=right; self.pic=ttk.Label(right,text='Selecciona una fotografía',anchor='center'); self.pic.pack(fill='both',expand=True); self.pic.bind("<MouseWheel>",self.wheel); self.pic.bind("<Button-4>",self.wheel); self.pic.bind("<Button-5>",self.wheel)
        self.detail=tk.StringVar(); ttk.Label(right,textvariable=self.detail,wraplength=500).pack()
        buttons=ttk.Frame(right); buttons.pack(pady=8)
        for key,state in (('A','Animales'),('S','Sin detección'),('D','Revisar')):
            ttk.Button(buttons,text=key+' · '+state,command=lambda s=state:self.mark(s)).pack(side='left',padx=3)
            root.bind('<KeyPress-'+key.lower()+'>',lambda e,s=state:self.mark(s))
        ttk.Button(buttons,text='Deshacer',command=self.undo).pack(side='left')
        root.bind('<Control-z>',lambda e:self.undo())
        root.bind('<Left>',lambda e:self.move(-1)); root.bind('<Right>',lambda e:self.move(1))
        self.auto=tk.BooleanVar(value=True); ttk.Checkbutton(right,text='Avanzar al clasificar',variable=self.auto).pack()
        ttk.Label(right,text='Ctrl / Mayús: selección múltiple · Flechas: navegar').pack()
        tools=ttk.Frame(right); tools.pack(fill='x')
        ttk.Label(tools,text='Umbral animal').pack(side='left')
        ttk.Scale(tools,from_=.10,to=.95,variable=self.threshold,command=self.adjust).pack(side='left',fill='x',expand=True)
        self.threshold_label=ttk.Label(tools,text='0.35'); self.threshold_label.pack(side='left')
        ttk.Button(tools,text='Ráfaga ± 10 s',command=self.burst).pack(side='right')
        self.thumbs=ttk.Frame(right); self.thumbs.pack(fill='x')
        root.protocol('WM_DELETE_WINDOW',self.close)
        root.after(100,self.poll)
        self.collect_labels(root); self.language(self.lang)
    def tr(self,text):
        if self.lang=='es': return text
        for es,ca,en in sorted(TRANSLATIONS,key=lambda x:-len(x[0])):
            if text==es:return ca if self.lang=='ca' else en
        return text
    def dynamic(self,text):
        if self.lang=='es':return text
        import re
        mapping={a:(b if self.lang=='ca' else c) for a,b,c in TRANSLATIONS}
        return re.sub('|'.join(re.escape(k) for k in sorted(mapping,key=len,reverse=True)),lambda m:mapping[m.group()],text)
    def set_status(self,text):
        self.status_raw=text; self.status.set(self.dynamic(text))
    def collect_labels(self,w):
        for child in w.winfo_children():
            if isinstance(child,(ttk.Label,ttk.Button,ttk.Checkbutton)) and child.cget('text') and not (isinstance(child,ttk.Label) and child.cget('textvariable')):
                self.labels[child]=child.cget('text')
            self.collect_labels(child)
    def filter_key(self):
        return ('Todas','Animales','Revisar','Sin detección','Error')[max(0,self.cb.current())]
    def filter_changed(self):self.refresh(); self.select(None)
    def language(self,code):
        idx=max(0,self.cb.current()); sel=self.tree.selection(); self.lang=code
        for w,t in self.labels.items():
            if w.winfo_exists():w.configure(text=self.dynamic(t))
        self.cb.configure(values=[self.tr(t) for t in ('Todas','Animales','Revisar','Sin detección','Error')]); self.cb.current(idx)
        for k,t in (('#0','Archivo'),('state','Estado'),('score','Puntuación')):self.tree.heading(k,text=self.tr(t))
        if not self.source:self.path.set(self.tr('Selecciona una carpeta de fotografías'))
        self.set_status(self.status_raw); self.refresh()
        if sel:self.select(sel[0])
        try:(Path.home()/'.wildsift_language.json').write_text(json.dumps(code))
        except OSError:pass
    def cache(self):
        folder=Path.home()/'.wildsift'; folder.mkdir(exist_ok=True)
        return folder/(hashlib.sha256(str(self.source.resolve()).encode()).hexdigest()+'.json')
    def persist(self):
        if not self.source:return
        try:
            p=self.cache(); tmp=p.with_suffix('.tmp')
            data={'threshold':self.threshold.get(),'rows':[{**r,'path':str(r['path']),'files':[str(f) for f in r['files']]} for r in self.rows]}
            tmp.write_text(json.dumps(data),encoding='utf-8'); tmp.replace(p)
        except OSError as e:self.set_status('No se pudo guardar: '+str(e))
    def restore(self):
        p=self.cache()
        if not p.exists():return
        try:
            data=json.loads(p.read_text(encoding='utf-8')); self.threshold.set(data['threshold']); self.threshold_label.configure(text=f"{self.threshold.get():.2f}")
            self.rows=[{**r,'path':Path(r['path']),'files':[Path(f) for f in r['files']]} for r in data['rows'] if Path(r['path']).is_file()]; self.refresh(); self.set_status(f'Sesión recuperada: {len(self.rows)} grupos')
        except Exception as e:messagebox.showwarning(self.tr('Sesión'),str(e))
    def close(self):
        self.stop.set(); self.persist(); self.root.destroy()
    def adjust(self,value):
        self.threshold_label.configure(text=f'{float(value):.2f}')
        if self.busy:return
        sel=self.tree.selection()
        for r in self.rows:
            if r['score'] is not None and not r.get('manual'):r['state']=classify(r['score'],float(value))
        self.refresh(); self.select(sel[0] if sel else None); self.persist()
    def wheel(self,event):
        up=getattr(event,'num',0)==4 or getattr(event,'delta',0)>0
        self.zoom=max(1,min(6,self.zoom*(1.25 if up else .8))); self.preview()
    def burst(self):
        sel=self.tree.selection()
        if not sel:return
        r=self.rows[int(sel[0])]; t=r.get('capture')
        if t is None:messagebox.showinfo(self.tr('Ráfaga'),self.tr('No hay fecha EXIF de captura.')); return
        ids=[i for i in self.tree.get_children() if self.rows[int(i)].get('capture') is not None and self.rows[int(i)]['path'].parent==r['path'].parent and abs(self.rows[int(i)]['capture']-t)<=10]
        self.tree.selection_set(ids)
    def pick(self):
        if self.busy:return
        p=filedialog.askdirectory();
        if p:self.source=Path(p); self.path.set(p); self.rows=[]; self.history=[]; self.refresh(); self.restore()
    def run(self):
        if self.busy:return
        if not self.source:
            messagebox.showinfo('WildSift',self.tr('Selecciona una carpeta de fotografías'));return
        if self.rows and not messagebox.askyesno(self.tr('Analizar'),self.tr('Repetir análisis y sustituir la sesión guardada?')):return
        self.stop.clear(); self.started=time.monotonic(); self.busy=True; self.set_status('Cargando modelo (primera vez: descarga de pesos)…'); self.progress['value']=0
        threading.Thread(target=self.worker,args=(self.source,self.precise.get()),daemon=True).start()
    def worker(self,source,precise):
        try:
            import torch
            torch.set_num_threads(4)
            from PytorchWildlife.models import detection
            model=detection.MegaDetectorV6(device='cpu',version='MDV6-yolov9-c')
            groups=scan(source); self.q.put(('total',len(groups)))
            for files in groups:
                if self.stop.is_set():break
                p=next((p for p in files if p.suffix.lower() in IMG),files[0]); score=None; error=''; boxes=[]; capture=None
                try:
                    if p.suffix.lower() in RAW:
                        import rawpy
                        with rawpy.imread(str(p)) as raw: im=Image.fromarray(raw.postprocess())
                    else:
                        with Image.open(p) as src:
                            try: capture=datetime.strptime(src.getexif().get(36867) or src.getexif().get(306), '%Y:%m:%d %H:%M:%S').timestamp()
                            except (ValueError,TypeError):pass
                            im=ImageOps.exif_transpose(src).convert('RGB')
                    score,boxes=score_image(model,im,precise); state=classify(score)
                except Exception as e: state='Error'; error=str(e)
                self.q.put(('row',{'path':p,'files':files,'score':score,'state':state,'error':error,'boxes':boxes,'capture':capture,'manual':False}))
            self.q.put(('done',None))
        except Exception as e:self.q.put(('fatal',str(e)))
    def poll(self):
        try:
            while True:
                kind,v=self.q.get_nowait()
                if kind=='total':
                    self.rows=[]; self.history=[]; self.refresh(); self.progress['maximum']=max(1,v)
                elif kind=='row':
                    i=len(self.rows);
                    if v['score'] is not None:v['state']=classify(v['score'],self.threshold.get())
                    self.rows.append(v); self.insert(i,v); self.progress['value']=len(self.rows); remaining=max(0,(time.monotonic()-self.started)/len(self.rows)*(int(self.progress['maximum'])-len(self.rows))); self.set_status(f'Procesadas: {len(self.rows)} / {int(self.progress["maximum"])} · Restante aprox. {remaining/60:.1f} min');
                    if len(self.rows)%10==0:self.persist()
                else:
                    self.busy=False; self.persist()
                    if kind=='fatal':self.set_status('Error de inicio'); messagebox.showerror(self.tr('Error'),v)
                    else:self.set_status(f'{"Detenido" if self.stop.is_set() else "Terminado"}: {len(self.rows)} grupos, {sum(r["state"]=="Animales" for r in self.rows)} con animales, {sum(r["state"]=="Error" for r in self.rows)} errores')
        except queue.Empty:pass
        self.root.after(100,self.poll)
    def insert(self,i,r):
        if self.filter_key() in ('Todas',r['state']):self.tree.insert('', 'end',iid=str(i),text=r['path'].name,tags=(r['state'],),values=(self.tr(r['state']),'' if r['score'] is None else f'{r["score"]:.2f}'))
    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for i,r in enumerate(self.rows):self.insert(i,r)
    def preview(self,event=None):
        sel=self.tree.selection()
        if not sel:return
        r=self.rows[int(sel[0])];
        if self.last_preview!=sel[0]:self.zoom=1.; self.last_preview=sel[0]
        self.detail.set(str(r['path'])+'\n'+r['error'])
        try:
            with Image.open(r['path']) as src:im=ImageOps.exif_transpose(src).convert('RGB')
            draw=ImageDraw.Draw(im)
            for x1,y1,x2,y2,c in r.get('boxes',[]):
                if c>=.10:draw.rectangle((x1,y1,x2,y2),outline='#a5d76e',width=max(2,im.width//400))
            if self.zoom>1:
                w,h=im.size; dx=w/self.zoom/2; dy=h/self.zoom/2; im=im.crop((int(w/2-dx),int(h/2-dy),int(w/2+dx),int(h/2+dy)))
            im.thumbnail((max(200,self.right.winfo_width()-20),max(150,self.right.winfo_height()-170))); self.photo=ImageTk.PhotoImage(im); self.pic.configure(image=self.photo,text='')
        except Exception:self.pic.configure(image='',text=self.tr('Vista previa no disponible'))
        self.gallery(sel[0])
    def gallery(self,iid):
        for w in self.thumbs.winfo_children():w.destroy()
        self.thumb_refs=[]; ids=list(self.tree.get_children()); pos=ids.index(iid)
        for key in ids[max(0,pos-3):pos+4]:
            r=self.rows[int(key)]
            try:
                with Image.open(r['path']) as src: im=ImageOps.exif_transpose(src).convert('RGB'); im.thumbnail((78,52))
                photo=ImageTk.PhotoImage(im); self.thumb_refs.append(photo); ttk.Button(self.thumbs,image=photo,command=lambda k=key:self.select(k)).pack(side='left',padx=1)
            except Exception:pass
    def select(self,iid):
        if iid and self.tree.exists(iid):
            self.tree.selection_set(iid); self.tree.focus(iid); self.tree.see(iid); self.preview()
        else:
            self.pic.configure(image='',text=self.tr('Sin fotografías en esta vista')); self.detail.set('')
    def move(self,delta):
        ids=list(self.tree.get_children()); sel=self.tree.selection()
        if ids:self.select(ids[max(0,min(len(ids)-1,ids.index(sel[0])+delta if sel else 0))])
        return 'break'
    def mark(self,state):
        sel=self.tree.selection()
        if not sel:return
        ids=list(self.tree.get_children()); pos=max(ids.index(i) for i in sel)
        self.history.append([(int(i),self.rows[int(i)]['state'],self.rows[int(i)].get('manual',False)) for i in sel])
        for i in sel:
            r=self.rows[int(i)]; r['state']=state; r['manual']=True
            if self.filter_key() in ('Todas',state):self.tree.item(i,tags=(state,),values=(self.tr(state),'' if r['score'] is None else f'{r["score"]:.2f}'))
            else:self.tree.delete(i)
        remaining=list(self.tree.get_children())
        if self.auto.get():
            nxt=next((i for i in ids[pos+1:] if i in remaining),None)
            self.select(nxt or (remaining[min(pos,len(remaining)-1)] if remaining else None))
        elif not self.tree.selection():self.select(remaining[min(pos,len(remaining)-1)] if remaining else None)
        self.persist()
    def undo(self):
        if not self.history:return
        changes=self.history.pop()
        for i,state,manual in changes:self.rows[i]['state']=state; self.rows[i]['manual']=manual
        self.refresh(); self.select(str(changes[0][0])); self.persist()
    def save(self):
        if self.busy or not self.rows:return
        d=filedialog.askdirectory()
        if not d:return
        dest=Path(d).resolve()
        if dest==self.source.resolve() or self.source.resolve() in dest.parents:messagebox.showerror(self.tr('Destino'),self.tr('Elige una carpeta fuera del origen'));return
        try:
            out=Path(tempfile.mkdtemp(prefix='Wildlife_',dir=dest)); count=0
            with (out/'resultados.csv').open('w',encoding='utf-8-sig',newline='') as f:
                writer=csv.writer(f,delimiter=';'); writer.writerow(['archivo','estado','puntuación','error'])
                for r in self.rows:
                    writer.writerow([r['path'],r['state'],r['score'],r['error']])
                    if r['state']=='Animales':
                        for p in r['files']:
                            target=out/'Animales'/p.relative_to(self.source); target.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(p,target); count+=1
            messagebox.showinfo(self.tr('Exportación'),self.dynamic(f'{count} archivos copiados en ')+str(out))
        except Exception as e:messagebox.showerror(self.tr('Exportación incompleta'),str(e))
def apply_windows_icon(root):
    import sys
    if sys.platform != 'win32':
        return
    import ctypes as c
    from ctypes import wintypes as w
    u=c.WinDLL('user32', use_last_error=True)
    u.GetAncestor.argtypes=[w.HWND,w.UINT]; u.GetAncestor.restype=w.HWND
    u.LoadImageW.argtypes=[w.HINSTANCE,w.LPCWSTR,w.UINT,c.c_int,c.c_int,w.UINT]; u.LoadImageW.restype=w.HANDLE
    u.SendMessageW.argtypes=[w.HWND,w.UINT,w.WPARAM,w.LPARAM]; u.SendMessageW.restype=c.c_ssize_t
    root.update_idletasks()
    child=root.winfo_id(); hwnd=u.GetAncestor(child,2) or child
    path=str(Path(__file__).resolve().with_name('wildsift_v032.ico'))
    handles=[]
    for kind,size in ((0,16),(1,32),(2,16)):
        h=u.LoadImageW(None,path,1,size,size,0x10)
        if not h: raise c.WinError(c.get_last_error())
        handles.append(h)
        for target in {child,hwnd}: u.SendMessageW(target,0x80,kind,h)
    root._native_icon_handles=handles

if __name__=='__main__':
    if __import__('sys').platform=='win32':
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('Muzi.WildSift.Field')
    root=tk.Tk(); App(root)
    root.update_idletasks()
    try:
        apply_windows_icon(root)
    except Exception as e:
        messagebox.showwarning("Icono",str(e))
    root.mainloop()
