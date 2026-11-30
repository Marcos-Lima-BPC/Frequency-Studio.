"""Frequency Studio: deterministic scene generation and FFmpeg rendering."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import math, os, random, shutil, subprocess, tempfile, threading
from PIL import Image, ImageDraw, ImageFilter, ImageOps

RESOLUTIONS = {'720p': (1280,720), '1080p': (1920,1080), '4K': (3840,2160)}
AMBIENTS = {'Chuva (sintética)': 'rain', 'Ruído marrom': 'brown', 'Ruído rosa': 'pink', 'Oceano (sintético)': 'ocean', 'Nenhum': 'none'}
SCENES = ['Noite estrelada', 'Nebulosa violeta', 'Tela preta']
@dataclass(frozen=True)
class Config:
    frequency: float = 528
    minutes: float = 180
    ambient: str = 'rain'
    binaural: float = 4
    resolution: str = '1080p'
    tone_volume: int = 22
    ambient_volume: int = 55
    scene: str = 'Noite estrelada'
    image_path: str = ''
    fps: int = 2
    def validate(self):
        if not (20 <= self.frequency <= 2000): raise ValueError('Frequência: 20 a 2000 Hz.')
        if not (0.1 <= self.minutes <= 720): raise ValueError('Duração: 0,1 a 720 minutos.')
        if not (0 <= self.binaural <= 40 and self.frequency-self.binaural/2 >= 20): raise ValueError('Batida: 0 a 40 Hz; o tom esquerdo deve ser ≥ 20 Hz.')
        if self.resolution not in RESOLUTIONS or self.ambient not in AMBIENTS.values() or self.scene not in SCENES: raise ValueError('Configuração desconhecida.')
        if not (0 <= self.tone_volume <= 100 and 0 <= self.ambient_volume <= 100): raise ValueError('Volume: 0 a 100%.')
        if self.fps not in (1,2,24,30): raise ValueError('FPS inválido.')
        if self.image_path and not Path(self.image_path).is_file(): raise ValueError('Imagem não encontrada.')
    @property
    def seconds(self): return round(self.minutes*60, 3)

def ffmpeg_path():
    local = Path(__file__).resolve().parent / 'ffmpeg.exe'
    if local.is_file(): return str(local)
    found = shutil.which('ffmpeg')
    if found: return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError) as e:
        raise RuntimeError('FFmpeg não encontrado. Execute INSTALAR_E_ABRIR.bat novamente.') from e

def scene_image(config: Config, size=None):
    w,h = size or RESOLUTIONS[config.resolution]
    if config.image_path:
        with Image.open(config.image_path) as img:
            return ImageOps.fit(ImageOps.exif_transpose(img).convert('RGB'), (w,h), method=Image.Resampling.LANCZOS)
    if config.scene == 'Tela preta': return Image.new('RGB',(w,h))
    # Low-resolution procedural gradient, then high-resolution stars and silhouettes.
    purple = config.scene == 'Nebulosa violeta'
    gw,gh=320,180
    grad=Image.new('RGB',(gw,gh)); pix=grad.load()
    for y in range(gh):
        for x in range(gw):
            u=x/gw; v=y/gh
            glow=math.exp(-((u-.56)**2/.055+(v-.53)**2/.085))
            if purple:
                r=5+28*glow+8*v; g=5+12*glow; b=19+43*glow+5*v
            else:
                r=3+8*glow; g=8+24*glow+8*v; b=20+42*glow+12*v
            pix[x,y]=(int(r),int(g),int(b))
    img=grad.resize((w,h),Image.Resampling.BICUBIC)
    rng=random.Random(528); d=ImageDraw.Draw(img)
    for _ in range(440):
        x=rng.random()*w; y=rng.random()*h*(.88 if purple else .67)
        b=rng.randint(60,190); r=max(.55,w/1920*rng.choice([.5,.7,1,1.4]))
        d.ellipse((x-r,y-r,x+r,y+r),fill=(b,b,min(255,b+25)))
    if not purple:
        # Moon with soft halo and mountain ridges.
        moonx,moony,rad=int(w*.73),int(h*.23),int(h*.053)
        halo=Image.new('RGBA',(w,h)); hd=ImageDraw.Draw(halo)
        hd.ellipse((moonx-rad*2,moony-rad*2,moonx+rad*2,moony+rad*2),fill=(128,174,224,65))
        halo=halo.filter(ImageFilter.GaussianBlur(max(1,rad*.55)))
        img=Image.alpha_composite(img.convert('RGBA'),halo).convert('RGB'); d=ImageDraw.Draw(img)
        d.ellipse((moonx-rad,moony-rad,moonx+rad,moony+rad),fill=(210,224,237))
        for i,(base,col) in enumerate([(0.72,(13,27,42)),(.79,(8,19,31)),(.87,(4,12,22))]):
            points=[(0,h)]
            for k in range(22):
                x=k*w/21; y=h*(base-.10*rng.random()-.045*math.sin(k*1.4+i))
                points.append((int(x),int(y)))
            points += [(w,h)]; d.polygon(points,fill=col)
    return img

def audio_filter(c: Config, seconds: float):
    # Center frequency is the arithmetic mean of the two channel frequencies.
    l=c.frequency-c.binaural/2; r=c.frequency+c.binaural/2
    amp=.24*c.tone_volume/100; a=.42*c.ambient_volume/100
    chain=[f'aevalsrc={amp:.8f}*sin(2*PI*{l:.8f}*t)|{amp:.8f}*sin(2*PI*{r:.8f}*t):s=48000:c=stereo[tone]']
    if c.ambient == 'rain':
        # Independent stereo noise beds; high and low bands give a soft rainfall texture.
        chain += [f'anoisesrc=color=pink:amplitude={a:.8f}:r=48000:seed=7101,highpass=f=160,lowpass=f=5800[rl]',
                  f'anoisesrc=color=pink:amplitude={a:.8f}:r=48000:seed=7102,highpass=f=160,lowpass=f=5800[rr]',
                  '[rl][rr]amerge=inputs=2[amb]']
    elif c.ambient in ('brown','pink','ocean'):
        color='brown' if c.ambient in ('brown','ocean') else 'pink'
        for side,seed in [('l',7103),('r',7104)]:
            filt=',lowpass=f=900,tremolo=f=0.12:d=0.65' if c.ambient=='ocean' else ',highpass=f=20'
            chain.append(f'anoisesrc=color={color}:amplitude={a:.8f}:r=48000:seed={seed}{filt}[a{side}]')
        chain.append('[al][ar]amerge=inputs=2[amb]')
    fade=min(5,seconds/4); end=max(0,seconds-fade)
    if c.ambient=='none': mix='[tone]'
    else:
        chain.append('[tone][amb]amix=inputs=2:normalize=0[mix]'); mix='[mix]'
    chain.append(f'{mix}afade=t=in:st=0:d={fade:.3f},afade=t=out:st={end:.3f}:d={fade:.3f}[audio]')
    return ';'.join(chain)

def command(c:Config, image:Path, output:Path, seconds:float):
    return [ffmpeg_path(),'-hide_banner','-nostdin','-y','-loglevel','warning','-progress','pipe:1','-nostats',
            '-loop','1','-framerate',str(c.fps),'-i',str(image),'-filter_complex',audio_filter(c,seconds),
            '-map','0:v:0','-map','[audio]','-t',str(seconds),'-c:v','libx264','-preset','veryfast','-tune','stillimage',
            '-crf','22','-pix_fmt','yuv420p','-threads','4','-c:a','aac','-b:a','192k','-ar','48000','-ac','2',
            '-movflags','+faststart','-metadata','title=Frequency Studio','-metadata',f'comment=Original synthesized audio; center {c.frequency} Hz; binaural difference {c.binaural} Hz',str(output)]

class Cancelled(Exception): pass

def render(c:Config, output:Path, progress=lambda p:None, cancel=None, seconds=None):
    c.validate(); output=Path(output).resolve(); output.parent.mkdir(parents=True,exist_ok=True)
    seconds=c.seconds if seconds is None else float(seconds)
    if not (0 < seconds <= c.seconds): raise ValueError('Duração de teste inválida.')
    cancel=cancel or threading.Event()
    if cancel.is_set(): raise Cancelled()
    with tempfile.TemporaryDirectory(prefix='.frequency-',dir=output.parent) as folder:
        folder=Path(folder); image=folder/'scene.png'; tmp=folder/'render.mp4'; log=folder/'ffmpeg.log'
        scene_image(c).save(image)
        if cancel.is_set(): raise Cancelled()
        flags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0
        with open(log,'w+b') as err:
            p=subprocess.Popen(command(c,image,tmp,seconds),stdout=subprocess.PIPE,stderr=err,text=True,bufsize=1,creationflags=flags)
            def watch():
                while p.poll() is None:
                    if cancel.wait(.15):
                        if p.poll() is None:
                            try: p.terminate()
                            except OSError: pass
                            try: p.wait(timeout=4)
                            except subprocess.TimeoutExpired: p.kill()
                        return
            monitor=threading.Thread(target=watch,daemon=True); monitor.start()
            try:
                for line in p.stdout:
                    if line.startswith('out_time_us='):
                        try: progress(min(.995,max(0,int(line.split('=',1)[1])/1e6/seconds)))
                        except ValueError: pass
                code=p.wait(); monitor.join(timeout=.3)
            finally:
                if p.poll() is None: p.kill(); p.wait()
                if p.stdout: p.stdout.close()
            if cancel.is_set(): raise Cancelled()
            if code or not tmp.is_file() or not tmp.stat().st_size:
                err.seek(0); raise RuntimeError('FFmpeg falhou:\n'+err.read().decode('utf-8','replace')[-4000:])
        os.replace(tmp,output); progress(1.0)
    return output
