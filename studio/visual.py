"""Composição em camadas e thumbnails independentes."""
from io import BytesIO
from pathlib import Path
import json
import math
import random
import sys

import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

from .media import ffmpeg, probe
from .project import Visual

RESOURCES = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[1])) / 'resources'
BRANDING = json.loads((RESOURCES / 'branding.json').read_text(encoding='utf-8'))


def palette(project):
    tones = [t for t in project.active_tracks() if t.source in
             ('binaural', 'monaural', 'sine', 'harmonics', 'triangle', 'square', 'saw')]
    frequency = str(round(sum(tones[0].carriers())/2 if tones and tones[0].source == 'binaural'
                          else tones[0].frequency)) if tones else '528'
    return project.branding.get(frequency, BRANDING.get(frequency, BRANDING['528']))


def procedural(layer, size, colors):
    w, h = size
    rng = random.Random(layer.seed)
    kind = layer.kind
    rgb = np.asarray([ImageColor.getrgb(c) for c in (layer.colors or colors)], dtype=float)
    x, y = np.meshgrid(np.linspace(0, 1, 320), np.linspace(0, 1, 180))
    glow = np.exp(-((x-.65)**2/.09+(y-.4)**2/.14))
    ambient = rgb[0] + (rgb[1]-rgb[0]) * (glow*.72)[..., None]
    ambient += (rgb[2]-rgb[1]) * (glow**4*.52)[..., None]
    if kind == 'forest':
        gold = np.exp(-((x-.662)**2/.009+(y-.38)**2/.06))
        ambient += gold[..., None] * (85, 63, 21)
    base = Image.fromarray(np.uint8(np.clip(ambient, 0, 255))).resize(size, Image.Resampling.BICUBIC)
    if kind == 'black':
        return Image.new('RGBA', size, (0, 0, 0, 255))
    if kind in ('particles', 'fog', 'rays', 'geometry', 'mandala', 'reflection'):
        base = Image.new('RGBA', size)
    else:
        base = base.convert('RGBA')
    draw = ImageDraw.Draw(base)
    accent = tuple(map(int, rgb[2]))
    if kind in ('stars', 'nebula', 'particles'):
        for _ in range(230):
            a, b = rng.random()*w, rng.random()*h
            r = max(.5, rng.random()*h*.002)
            draw.ellipse((a-r,b-r,a+r,b+r), fill=(*accent, rng.randint(70, 205)))
    elif kind == 'forest':
        for j in range(4):
            baseline = .67+j*.105
            color = tuple(int(v*(.78-j*.16)) for v in rgb[0])
            for i in range(30-j*4):
                a = (i+rng.random())*w/(29-j*4)
                b = (baseline+rng.random()*.09)*h
                length = (.08+j*.06+rng.random()*.16)*h
                for row in range(5):
                    top = b-length+row*length*.135
                    radius = length*(.09+row*.019)
                    draw.polygon([(a,top),(a-radius,top+length*.34),
                                  (a+radius,top+length*.34)], fill=color)
                draw.rectangle((a-length*.012,b-length*.39,a+length*.012,h), fill=color)
            draw.rectangle((0, min(h,(baseline+.06)*h), w, h), fill=color)
    elif kind == 'fog':
        for _ in range(16):
            a, b = rng.random()*w, (.42+rng.random()*.6)*h
            draw.ellipse((a-w*.22,b-h*.05,a+w*.22,b+h*.05), fill=(*accent, 50))
        base = base.filter(ImageFilter.GaussianBlur(max(2, h*.05)))
    elif kind == 'rays':
        for i in range(7):
            a = (i*.15-.13)*w
            draw.polygon([(w*.65,-h*.12),(a,h),(a+w*.065,h)], fill=(*accent, 45))
        base = base.filter(ImageFilter.GaussianBlur(max(1,h*.014)))
    elif kind in ('geometry', 'mandala'):
        for i in range(1, 10):
            points = [(w/2+math.cos(k*math.tau/12+i*.1)*i*h*.042,
                       h/2+math.sin(k*math.tau/12+i*.1)*i*h*.042) for k in range(13)]
            draw.line(points, fill=(*accent, 130), width=max(1,h//450))
            if kind == 'mandala':
                for a,b in points[:-1]:
                    r = h*.029
                    draw.ellipse((a-r,b-r,a+r,b+r), outline=(*accent,150), width=max(1,h//400))
    elif kind == 'reflection':
        for i in range(22):
            a,b = rng.random()*w, (.6+rng.random()*.4)*h
            draw.line((a-w*.06,b,a+w*.06,b), fill=(*accent,70), width=max(1,h//250))
        base = base.filter(ImageFilter.GaussianBlur(max(1,h*.003)))
    return base


def layer_image(layer, size, colors, time=0, cancel=None):
    w, h = size
    if layer.kind == 'video':
        info = probe(layer.path, cancel)
        duration = float(info['format'].get('duration', 0))
        t = time % duration if duration else 0
        output, _ = ffmpeg('-v', 'error', '-ss', t, '-i', layer.path, '-frames:v', 1,
                           '-vf', f'scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}',
                           '-threads', 1, '-c:v', 'png', '-f', 'image2pipe', 'pipe:1', cancel=cancel)
        with Image.open(BytesIO(output)) as image:
            image = image.convert('RGBA')
    elif layer.kind == 'image':
        with Image.open(layer.path) as source:
            image = ImageOps.fit(ImageOps.exif_transpose(source).convert('RGBA'), size,
                                 method=Image.Resampling.LANCZOS)
    else:
        image = procedural(layer, size, colors)
    alpha = image.getchannel('A')
    image = ImageEnhance.Brightness(image.convert('RGB')).enhance(layer.brightness)
    image = ImageEnhance.Contrast(image).enhance(layer.contrast)
    if layer.vignette:
        x, y = np.meshgrid(np.linspace(-1, 1, w), np.linspace(-1, 1, h))
        image = Image.fromarray(np.uint8(np.asarray(image)*(1-layer.vignette*np.minimum(1,(x*x+y*y)/2))[..., None]))
    image.putalpha(alpha.point(lambda v: round(v*layer.opacity)))
    return image


def preview(project, size, time=0, cancel=None):
    base = Image.new('RGBA', size, 'black')
    w, h = size
    for layer in project.visuals:
        image = layer_image(layer, size, palette(project)[1:], time, cancel)
        zoom = 1 + layer.zoom*(.5-.5*math.cos(math.tau*time/80))
        cw, ch = w/zoom, h/zoom
        x, y = (w-cw)*(1+layer.x)/2, (h-ch)*(1+layer.y)/2
        base.alpha_composite(image.resize(size, Image.Resampling.BICUBIC, box=(x,y,x+cw,y+ch)))
    return base.convert('RGB')


def thumbnail(project, size, settings, cancel=None):
    from dataclasses import replace
    w, h = size
    background = settings.get('image')
    photo = replace(project, visuals=[Visual('image', background, zoom=0)]) if background else project
    image = preview(photo, size, cancel=cancel).convert('RGBA')
    gradient = Image.new('RGBA', (1, h))
    gradient.putdata([(0, 0, 0, round(218*(i/h)**1.9)) for i in range(h)])
    image.alpha_composite(gradient.resize(size))
    draw = ImageDraw.Draw(image)
    font_path = settings.get('font')
    x, y = round(settings.get('x', .075)*w), round(settings.get('y', .59)*h)
    frequency = settings.get('frequency', '528 Hz')
    title = settings.get('text', project.name)
    for value, scale, color in ((frequency,.135,palette(project)[-1]),(title,.052,'white')):
        font_size = max(10, int(h*scale))
        font = ImageFont.truetype(font_path, font_size) if font_path else ImageFont.load_default(size=font_size)
        while font_size > 10 and draw.textlength(value, font=font) > w-x-w*.03:
            font_size -= max(1, h//180)
            font = ImageFont.truetype(font_path, font_size) if font_path else ImageFont.load_default(size=font_size)
        shadow = max(2, h//230)
        draw.text((x+shadow,y+shadow), value, fill='#05070a', font=font, stroke_width=shadow)
        draw.text((x,y), value, fill=color, font=font, stroke_width=max(1,h//600), stroke_fill='#131b2b')
        y += font_size + h//45
    if settings.get('logo'):
        with Image.open(settings['logo']) as input_image:
            logo = input_image.convert('RGBA')
        logo.thumbnail((w//8,h//8))
        image.alpha_composite(logo, (w-logo.width-w//24,h//24))
    return image.convert('RGB')
