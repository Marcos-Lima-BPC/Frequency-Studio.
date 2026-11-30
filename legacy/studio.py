"""Windows-friendly desktop interface for Frequency Studio."""
from pathlib import Path
import os, sys, queue, threading, time, subprocess, tkinter as tk
from tkinter import ttk, filedialog, messagebox
from PIL import ImageTk
from engine import Config, RESOLUTIONS, AMBIENTS, SCENES, render, scene_image, Cancelled

BG='#10151f'; PANEL='#1a2230'; TEXT='#e9eef7'; MUTED='#9aa9be'; ACCENT='#8b9bff'
class Studio(tk.Tk):
    def __init__(self):
        super().__init__(); self.title('Frequency Studio  •  1.0'); self.geometry(f'970x{min(800, max(680, self.winfo_screenheight()-85))}'); self.minsize(890,680); self.configure(bg=BG)
        self.events=queue.Queue(); self.cancel_event=None; self.running=False; self.started=0; self.last_output=None; self.preview_job=None
        self.v={k:tk.StringVar(value=v) for k,v in {'frequency':'528','minutes':'180','ambient':'Chuva (sintética)','binaural':'4','resolution':'1080p','scene':SCENES[0],'fps':'2','image':'','output':str(Path.home()/'Videos'/'Frequency_528Hz_3h.mp4')}.items()}
        self.tone=tk.IntVar(value=22); self.ambient_volume=tk.IntVar(value=55); self.progress=tk.DoubleVar(value=0)
        self.status=tk.StringVar(value='Pronto para exportar.'); self.info=tk.StringVar(); self.tones=tk.StringVar(); self.style_ui(); self.build()
        for key in ['frequency','minutes','binaural','fps','resolution','ambient','scene','image']:
            self.v[key].trace_add('write',self.refresh)
        self.refresh(); self.after(100,self.poll); self.protocol('WM_DELETE_WINDOW',self.close)
    def style_ui(self):
        s=ttk.Style(self); s.theme_use('clam'); s.configure('.',font=('Segoe UI',10),background=PANEL,foreground=TEXT,fieldbackground='#263346',bordercolor='#354157',lightcolor='#354157',darkcolor='#354157',arrowcolor=TEXT)
        s.configure('TFrame',background=PANEL); s.configure('TLabel',background=PANEL,foreground=TEXT); s.configure('Muted.TLabel',foreground=MUTED)
        s.configure('TEntry',padding=6,insertcolor=TEXT); s.configure('TCombobox',padding=5); s.map('TCombobox',fieldbackground=[('readonly','#263346')],foreground=[('readonly',TEXT)],selectbackground=[('readonly','#263346')],selectforeground=[('readonly',TEXT)])
        s.configure('TButton',padding=(10,7),background='#2b384d',foreground=TEXT); s.map('TButton',background=[('active','#384966'),('disabled','#222a37')],foreground=[('disabled','#778297')]); s.configure('Accent.TButton',background=ACCENT,foreground='#111527',font=('Segoe UI',10,'bold')); s.map('Accent.TButton',background=[('active','#a5b1ff'),('disabled','#384466')]); s.configure('Horizontal.TProgressbar',background=ACCENT,troughcolor='#263346',bordercolor=PANEL,lightcolor=ACCENT,darkcolor=ACCENT)
    def build(self):
        header=tk.Frame(self,bg=BG); header.pack(fill='x',padx=24,pady=(12,9)); tk.Label(header,text='FREQUENCY STUDIO',font=('Segoe UI',22,'bold'),bg=BG,fg=TEXT).pack(anchor='w'); tk.Label(header,text='SÍNTESE SONORA  /  VÍDEOS AMBIENTES',font=('Segoe UI',10),bg=BG,fg=ACCENT).pack(anchor='w')
        main=tk.Frame(self,bg=BG); main.pack(fill='both',expand=True,padx=24); main.columnconfigure(0,weight=1,uniform='a'); main.columnconfigure(1,weight=1,uniform='a'); main.rowconfigure(0,weight=1)
        left=ttk.Frame(main,padding=16); left.grid(row=0,column=0,sticky='nsew',padx=(0,7)); right=ttk.Frame(main,padding=16); right.grid(row=0,column=1,sticky='nsew',padx=(7,0)); left.columnconfigure((0,1),weight=1); right.columnconfigure(0,weight=1)
        ttk.Label(left,text='01   CONFIGURAÇÃO SONORA',font=('Segoe UI',11,'bold')).grid(row=0,column=0,columnspan=2,sticky='w',pady=(0,12))
        self.field(left,'Frequência central (Hz)','frequency',1,0,['174','285','396','417','432','528','639','741','852','963'],False)
        self.field(left,'Duração (minutos)','minutes',1,1,['1','15','30','60','120','180','480','600'],False)
        self.field(left,'Batida binaural (Hz)','binaural',3,0,['0','2','4','6','8','10','12','20','30'],False)
        self.field(left,'Ambiente','ambient',3,1,list(AMBIENTS),True)
        ttk.Label(left,textvariable=self.tones,style='Muted.TLabel').grid(row=5,column=0,columnspan=2,sticky='w',pady=(4,13))
        for row,name,var in [(6,'Volume dos tons',self.tone),(8,'Volume do ambiente',self.ambient_volume)]:
            bar=ttk.Frame(left); bar.grid(row=row,column=0,columnspan=2,sticky='ew'); ttk.Label(bar,text=name).pack(side='left'); val=ttk.Label(bar,text=f'{var.get()}%'); val.pack(side='right'); var.trace_add('write',lambda *_,v=var,l=val:l.configure(text=f'{v.get()}%'))
            tk.Scale(left,from_=0,to=100,orient='horizontal',variable=var,showvalue=False,highlightthickness=0,bd=0,bg=PANEL,fg=TEXT,troughcolor='#34435b',activebackground=ACCENT,sliderrelief='flat').grid(row=row+1,column=0,columnspan=2,sticky='ew',pady=(0,9))
        ttk.Label(left,text='Predefinições',style='Muted.TLabel').grid(row=10,column=0,columnspan=2,sticky='w',pady=(4,6))
        for col,(label,values) in enumerate([('Sono',(528,4,'Chuva (sintética)',480)),('Foco',(432,10,'Ruído marrom',120)),('Meditação',(528,6,'Ruído rosa',60))]):
            if col==0: presets=ttk.Frame(left); presets.grid(row=11,column=0,columnspan=2,sticky='ew'); presets.columnconfigure((0,1,2),weight=1)
            ttk.Button(presets,text=label,command=lambda val=values:self.preset(val)).grid(row=0,column=col,sticky='ew',padx=2)
        ttk.Label(left,text='Use volume confortável. Os sons não são tratamentos médicos.',wraplength=365,style='Muted.TLabel').grid(row=12,column=0,columnspan=2,sticky='w',pady=(13,0))
        ttk.Label(right,text='02   CENÁRIO E VÍDEO',font=('Segoe UI',11,'bold')).grid(row=0,column=0,sticky='w',pady=(0,10))
        self.preview=tk.Label(right,bg='#060a12',fg=MUTED,text='Prévia',width=1,height=1); self.preview.grid(row=1,column=0,sticky='ew',pady=(0,5))
        options=ttk.Frame(right); options.grid(row=2,column=0,sticky='ew'); options.columnconfigure((0,1),weight=1)
        self.field(options,'Resolução','resolution',0,0,list(RESOLUTIONS),True); self.field(options,'Quadros por segundo','fps',0,1,['1','2','24','30'],True)
        ttk.Label(right,text='Cenário').grid(row=3,column=0,sticky='w',pady=(4,3)); ttk.Combobox(right,textvariable=self.v['scene'],values=SCENES,state='readonly').grid(row=4,column=0,sticky='ew')
        row=ttk.Frame(right); row.grid(row=5,column=0,sticky='ew',pady=(4,3)); ttk.Button(row,text='Importar imagem',command=self.pick_image).pack(side='left'); ttk.Button(row,text='Limpar',command=lambda:self.v['image'].set('')).pack(side='left',padx=6); self.image_label=ttk.Label(right,text='Cenário interno',style='Muted.TLabel',wraplength=370); self.image_label.grid(row=6,column=0,sticky='w'); ttk.Label(right,textvariable=self.info,style='Muted.TLabel',wraplength=370).grid(row=7,column=0,sticky='w',pady=(3,0))
        footer=ttk.Frame(self,padding=(16,10)); footer.pack(before=main,side='bottom',fill='x',padx=24,pady=(9,10)); footer.columnconfigure(0,weight=1)
        ttk.Label(footer,text='03   ARQUIVO DE SAÍDA',font=('Segoe UI',10,'bold')).grid(row=0,column=0,sticky='w'); ttk.Entry(footer,textvariable=self.v['output']).grid(row=1,column=0,sticky='ew',pady=(5,7)); ttk.Button(footer,text='Escolher...',command=self.pick_output).grid(row=1,column=1,sticky='ew',padx=(8,0))
        buttons=ttk.Frame(footer); buttons.grid(row=2,column=0,columnspan=2,sticky='ew'); self.export=ttk.Button(buttons,text='Exportar MP4',style='Accent.TButton',command=self.start); self.export.pack(side='left'); self.sample=ttk.Button(buttons,text='Teste de 20 s',command=lambda:self.start(True)); self.sample.pack(side='left',padx=7); self.stop=ttk.Button(buttons,text='Cancelar',command=self.cancel,state='disabled'); self.stop.pack(side='left'); self.open_btn=ttk.Button(buttons,text='Abrir pasta',command=self.open_folder,state='disabled'); self.open_btn.pack(side='right'); ttk.Progressbar(footer,variable=self.progress,maximum=100).grid(row=3,column=0,columnspan=2,sticky='ew',pady=(10,4)); ttk.Label(footer,textvariable=self.status,style='Muted.TLabel',wraplength=800).grid(row=4,column=0,columnspan=2,sticky='w')
    def field(self,parent,label,key,row,col,values,readonly):
        ttk.Label(parent,text=label).grid(row=row,column=col,sticky='w',padx=(0,6),pady=(0,4)); ttk.Combobox(parent,textvariable=self.v[key],values=values,state='readonly' if readonly else 'normal',width=15).grid(row=row+1,column=col,sticky='ew',padx=(0,6),pady=(0,9))
    def config_data(self):
        f=lambda k:float(self.v[k].get().replace(',','.'))
        c=Config(f('frequency'),f('minutes'),AMBIENTS[self.v['ambient'].get()],f('binaural'),self.v['resolution'].get(),self.tone.get(),self.ambient_volume.get(),self.v['scene'].get(),self.v['image'].get(),int(self.v['fps'].get())); c.validate(); return c
    def refresh(self,*_):
        try:
            f=float(self.v['frequency'].get().replace(',','.')); b=float(self.v['binaural'].get().replace(',','.')); self.tones.set(f'Canal E: {f-b/2:g} Hz  •  Canal D: {f+b/2:g} Hz')
            minutes=float(self.v['minutes'].get().replace(',','.')); self.info.set(f'{minutes/60:g} h  •  H.264 + AAC estéreo 48 kHz\nCenário estático; 1–2 FPS reduz o tempo de renderização.')
        except (ValueError,KeyError): self.tones.set('Informe valores numéricos válidos.')
        self.image_label.configure(text=Path(self.v['image'].get()).name or 'Cenário interno')
        if self.preview_job: self.after_cancel(self.preview_job)
        self.preview_job=self.after(180,self.update_preview)
    def update_preview(self):
        self.preview_job=None
        try:
            c=Config(scene=self.v['scene'].get(),image_path=self.v['image'].get()); img=scene_image(c,(320,180)); self.photo=ImageTk.PhotoImage(img); self.preview.configure(image=self.photo,width=320,height=180,text='')
        except Exception as e: self.preview.configure(image='',text=f'Imagem inválida: {e}',width=40,height=8)
    def preset(self,val):
        for key,v in zip(('frequency','binaural','ambient','minutes'),val): self.v[key].set(str(v))
    def pick_image(self):
        file=filedialog.askopenfilename(filetypes=[('Imagens','*.png *.jpg *.jpeg *.webp *.bmp'),('Todos','*.*')]);
        if file: self.v['image'].set(file)
    def pick_output(self):
        f=filedialog.asksaveasfilename(defaultextension='.mp4',filetypes=[('Vídeo MP4','*.mp4')],initialfile=Path(self.v['output'].get()).name)
        if f: self.v['output'].set(f)
    def start(self,sample=False):
        if self.running:return
        try:
            c=self.config_data(); raw=self.v['output'].get().strip();
            if not raw: raise ValueError('Escolha um arquivo de saída.')
            p=Path(raw).expanduser().with_suffix('.mp4'); p=p.with_name(p.stem+'_teste'+p.suffix) if sample else p
            if p.exists() and not messagebox.askyesno('Substituir?',f'Substituir {p.name}?'):return
            if c.image_path and p.resolve()==Path(c.image_path).resolve(): raise ValueError('Escolha outro arquivo de saída.')
        except Exception as e: messagebox.showerror('Configuração inválida',str(e)); return
        self.running=True; self.cancel_event=threading.Event(); self.started=time.monotonic(); self.progress.set(0); self.status.set('Preparando cenário e áudio...'); self.export.configure(state='disabled'); self.sample.configure(state='disabled'); self.stop.configure(state='normal'); self.cancel_requested=False
        def work():
            try: self.events.put(('done',render(c,p,lambda x:self.events.put(('progress',x)),self.cancel_event,min(20,c.seconds) if sample else None)))
            except Cancelled: self.events.put(('cancel',None))
            except Exception as e: self.events.put(('error',str(e)))
        threading.Thread(target=work,daemon=True).start()
    def cancel(self):
        if self.running: self.cancel_requested=True; self.cancel_event.set(); self.stop.configure(state='disabled'); self.status.set('Cancelando...')
    def poll(self):
        try:
            while True:
                kind,val=self.events.get_nowait()
                if kind=='progress':
                    self.progress.set(val*100)
                    if not self.cancel_requested: self.status.set(f'Renderizando... {val*100:.1f}%  |  {int(time.monotonic()-self.started)} s decorridos')
                else:
                    self.running=False; self.export.configure(state='normal'); self.sample.configure(state='normal'); self.stop.configure(state='disabled')
                    if kind=='done': self.last_output=val; self.open_btn.configure(state='normal'); self.status.set(f'Concluído: {val.name}  •  {val.stat().st_size/1024**2:.1f} MB'); messagebox.showinfo('Exportação concluída',str(val))
                    elif kind=='cancel': self.progress.set(0); self.status.set('Exportação cancelada. Arquivo anterior preservado.')
                    else: self.progress.set(0); self.status.set('Falha na exportação.'); messagebox.showerror('Erro',val)
        except queue.Empty: pass
        self.after(100,self.poll)
    def open_folder(self):
        if self.last_output:
            if os.name=='nt': os.startfile(str(self.last_output.parent))
            else: subprocess.Popen(['xdg-open',str(self.last_output.parent)])
    def close(self):
        if self.running: messagebox.showinfo('Renderização em andamento','Cancele a exportação antes de fechar.'); return
        self.destroy()

if __name__=='__main__': Studio().mainloop()
