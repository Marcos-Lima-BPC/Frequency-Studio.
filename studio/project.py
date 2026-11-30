"""Projetos portáveis, validação e migração da configuração 1.0."""
from dataclasses import dataclass, field, asdict, fields
from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4
import json
import math
import os
import tempfile

RESOLUTIONS = {'720p': (1280, 720), '1080p': (1920, 1080), '1440p': (2560, 1440), '4K': (3840, 2160)}
SOLFEGGIO = (174, 285, 396, 417, 528, 639, 741, 852, 963)
AMBIENTS = {
    'rain': (160, 5800, 0.0), 'heavy_rain': (110, 8500, .08),
    'window_rain': (250, 3400, .07), 'ocean': (25, 900, .12),
    'waves': (32, 1250, .21), 'forest': (620, 7100, .08),
    'wind': (38, 380, .13), 'waterfall': (100, 8500, .025),
    'river': (220, 4200, .32), 'fire': (42, 2400, 1.7),
    'night': (500, 3800, .72), 'atmosphere': (35, 750, .055),
    'space': (22, 1100, .031),
}
SOURCES = ('sine', 'triangle', 'square', 'saw', 'harmonics', 'drone', 'pad',
           'white', 'pink', 'brown', 'binaural', 'monaural', 'isochronic', 'file', *AMBIENTS)
CATEGORIES = ('Sono', 'Relaxamento', 'Estudo', 'Concentração', 'Meditação', 'Contemplação')
RATES = (44100, 48000, 96000)


def now():
    return datetime.now(timezone.utc).isoformat()


@dataclass
class Track:
    name: str = 'Tom puro'
    source: str = 'sine'
    frequency: float = 528
    difference: float = 4
    binaural_mode: str = 'symmetric'
    left: float = 526
    right: float = 530
    gain: float = -25
    pan: float = 0
    mute: bool = False
    solo: bool = False
    fade_in: float = 2
    fade_out: float = 3
    start: float = 0
    duration: float = 0
    loop: bool = True
    crossfade: float = .25
    highpass: float = 0
    lowpass: float = 0
    eq_frequency: float = 1000
    eq_gain: float = 0
    modulation: str = 'none'
    mod_rate: float = 4
    mod_depth: float = .35
    harmonics: list = field(default_factory=lambda: [1, .3, .15])
    path: str = ''
    seed: int = 528

    def carriers(self):
        if self.binaural_mode == 'asymmetric':
            return self.left, self.right
        return self.frequency - self.difference / 2, self.frequency + self.difference / 2

    def validate(self, rate):
        if self.source not in SOURCES or self.modulation not in ('none', 'am', 'fm'):
            raise ValueError(f'Fonte ou modulação inválida em {self.name}.')
        if self.binaural_mode not in ('symmetric', 'asymmetric'):
            raise ValueError('Modo binaural inválido.')
        nyquist = rate / 2
        frequencies = [self.frequency]
        if self.source == 'binaural':
            frequencies.extend(self.carriers())
        elif self.source == 'monaural':
            frequencies.extend((self.frequency - self.difference / 2, self.frequency + self.difference / 2))
        deviation = (self.mod_depth + 1) * self.mod_rate if self.modulation == 'fm' else (
            self.mod_rate if self.modulation == 'am' else 0)
        if any(not 0 < value < nyquist - deviation for value in frequencies):
            raise ValueError(f'Frequência fora da faixa em {self.name}.')
        if not all(math.isfinite(v) and v >= 0 for v in
                   (self.start, self.duration, self.fade_in, self.fade_out, self.crossfade,
                    self.difference, self.mod_rate)):
            raise ValueError(f'Tempo ou frequência inválida em {self.name}.')
        if not (0 <= self.mod_depth <= 1 and self.mod_rate < nyquist and -1 <= self.pan <= 1
                and -120 <= self.gain <= 24 and 0 <= self.seed < 2**32):
            raise ValueError(f'Ganho, pan, modulação ou semente inválida em {self.name}.')
        if not (0 <= self.highpass < nyquist and 0 <= self.lowpass < nyquist
                and (not self.lowpass or self.highpass < self.lowpass)
                and 0 < self.eq_frequency < nyquist and -24 <= self.eq_gain <= 24):
            raise ValueError(f'Filtros inválidos em {self.name}.')
        if not 1 <= len(self.harmonics) <= 64 or any(not -1 <= x <= 1 for x in self.harmonics):
            raise ValueError('Informe entre 1 e 64 coeficientes harmônicos de -1 a 1.')
        if self.source == 'file' and (not self.path or not Path(self.path).is_file()):
            raise ValueError(f'Áudio ausente em {self.name}.')


@dataclass
class Visual:
    kind: str = 'forest'
    path: str = ''
    opacity: float = 1
    zoom: float = .03
    x: float = 0
    y: float = 0
    brightness: float = 1
    contrast: float = 1
    vignette: float = 0
    seed: int = 528
    colors: list = field(default_factory=list)


VISUALS = ('forest', 'stars', 'nebula', 'black', 'gradient', 'particles', 'fog', 'rays',
           'geometry', 'mandala', 'reflection', 'image', 'video')


@dataclass
class Project:
    name: str = 'Floresta esmeralda · 528 Hz'
    id: str = field(default_factory=lambda: str(uuid4()))
    created: str = field(default_factory=now)
    modified: str = field(default_factory=now)
    schema: int = 2
    seconds: float = 10800
    width: int = 1920
    height: int = 1080
    fps: int = 30
    rate: int = 48000
    codec: str = 'h264'
    encoder: str = 'auto'
    crf: int = 22
    bitrate: int = 256
    segment: float = 300
    headroom: float = -3
    true_peak: float = -1
    normalize_lufs: float | None = None
    master_eq_frequency: float = 1000
    master_eq_gain: float = 0
    tuning: float = 440
    category: str = 'Meditação'
    tracks: list[Track] = field(default_factory=lambda: [
        Track('Binaural · 526 / 530 Hz', 'binaural'), Track('Chuva suave (sintética)', 'rain', gain=-20),
        Track('Drone atmosférico (opcional)', 'drone', gain=-34, mute=True)])
    visuals: list[Visual] = field(default_factory=lambda: [Visual()])
    assets: list = field(default_factory=list)
    metadata: dict = field(default_factory=dict)
    branding: dict = field(default_factory=dict)
    presets: dict = field(default_factory=dict)
    history: list = field(default_factory=list)

    def data(self):
        return asdict(self)

    def active_tracks(self):
        audible = [track for track in self.tracks if not track.mute and track.start < self.seconds]
        return [track for track in audible if track.solo] if any(t.solo for t in audible) else audible

    def validate(self):
        if not self.name.strip() or not 0 < self.seconds <= 43200 or round(self.seconds * self.rate) < 1:
            raise ValueError('Informe nome e duração de até 12 horas.')
        if self.category not in CATEGORIES or self.rate not in RATES or self.fps not in (1, 2, 24, 30, 60):
            raise ValueError('Categoria, FPS ou taxa de amostragem inválidos.')
        if any(type(n) is not int or n % 2 or not 16 <= n <= 4096 for n in (self.width, self.height)):
            raise ValueError('Use dimensões pares de 16 a 4096 pixels.')
        if not (1 <= self.segment <= 3600 and -30 <= self.headroom <= 0 and -20 <= self.true_peak <= 0
                and 0 <= self.crf <= 51 and 64 <= self.bitrate <= 384 and 400 <= self.tuning <= 480
                and (self.normalize_lufs is None or -36 <= self.normalize_lufs <= -8)
                and 0 < self.master_eq_frequency < self.rate/2 and -24 <= self.master_eq_gain <= 24):
            raise ValueError('Parâmetros de masterização ou codificação inválidos.')
        if self.codec not in ('h264', 'h265') or self.encoder not in ('auto', 'cpu', 'nvenc', 'amf', 'qsv'):
            raise ValueError('Encoder inválido.')
        for track in self.tracks:
            track.validate(self.rate)
        for layer in self.visuals:
            if layer.kind not in VISUALS or not (0 <= layer.opacity <= 1 and 0 <= layer.zoom <= 1
                    and -1 <= layer.x <= 1 and -1 <= layer.y <= 1 and 0 <= layer.vignette <= 1
                    and .1 <= layer.brightness <= 3 and .1 <= layer.contrast <= 3):
                raise ValueError('Parâmetros inválidos na composição visual.')
            if layer.kind in ('image', 'video') and (not layer.path or not Path(layer.path).is_file()):
                raise ValueError('Recurso visual ausente.')

    @classmethod
    def from_data(cls, data):
        if 'schema' not in data or data['schema'] == 1:
            return migrate(data)
        if data['schema'] != 2:
            raise ValueError('Versão de projeto incompatível.')
        values = {f.name: data[f.name] for f in fields(cls) if f.name in data}
        if 'tracks' in values:
            values['tracks'] = [Track(**t) for t in values['tracks']]
        if 'visuals' in values:
            values['visuals'] = [Visual(**v) for v in values['visuals']]
        return cls(**values)


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        try:
            json.dump(data, file, ensure_ascii=False, indent=2, allow_nan=False)
            file.flush()
            os.fsync(file.fileno())
        except BaseException:
            file.close()
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def save(project, path):
    project.validate()
    project.modified = now()
    write_json(path, project.data())


def load(path):
    path = Path(path).resolve()
    project = Project.from_data(json.loads(path.read_text(encoding='utf-8-sig')))
    for item in [*project.tracks, *project.visuals]:
        if item.path:
            item.path = str((path.parent / item.path).resolve())
    for asset in project.assets:
        if asset.get('path'):
            asset['path'] = str((path.parent / asset['path']).resolve())
    for preset in project.presets.values():
        track = preset.get('track', {})
        if track.get('path'):
            track['path'] = str((path.parent / track['path']).resolve())
    for key, value in project.metadata.get('thumbnail', {}).items():
        if key in ('image', 'font', 'logo') and value:
            project.metadata['thumbnail'][key] = str((path.parent / value).resolve())
    return project


def migrate(data):
    frequency, difference = float(data.get('frequency', 528)), float(data.get('binaural', 4))
    width, height = RESOLUTIONS[data.get('resolution', '1080p')]
    ambient = data.get('ambient', 'rain')
    image = data.get('image_path', data.get('image', ''))
    scenes = {'Noite estrelada': 'stars', 'Nebulosa violeta': 'nebula', 'Tela preta': 'black'}
    tone = float(data.get('tone_volume', 22))
    volume = float(data.get('ambient_volume', 55))
    tracks = [Track('Tom legado', 'binaural', frequency, difference,
                    gain=20 * math.log10(max(1e-6, .24 * tone / 100)), mute=tone == 0)]
    if ambient != 'none':
        tracks.append(Track('Ambiente legado', ambient if ambient in SOURCES else 'rain',
                            gain=20 * math.log10(max(1e-6, .42 * volume / 100)), mute=volume == 0))
    return Project(name=data.get('name', 'Projeto migrado'), width=width, height=height,
                   seconds=float(data.get('minutes', 180)) * 60, fps=int(data.get('fps', 2)),
                   tracks=tracks, visuals=[Visual('image' if image else scenes.get(data.get('scene'), 'stars'),
                                                  path=image, zoom=0)], bitrate=192)


def frequency_presets():
    presets = {f'Solfeggio · {hz} Hz': {'track': Track(f'{hz} Hz', frequency=hz).__dict__}
               for hz in SOLFEGGIO}
    for hz in (111, 432):
        presets[f'Tom puro · {hz} Hz'] = {'track': Track(f'{hz} Hz', frequency=hz).__dict__}
    for hz in (432, 440):
        presets[f'Afinação musical · A4 = {hz} Hz'] = {'tuning': hz}
    bands = {'Delta': 2, 'Theta': 6, 'Alpha': 10, 'Beta': 20, 'Gamma': 40, 'Diferença de 7,83 Hz': 7.83}
    for name, hz in bands.items():
        presets[f'Binaural · {name}'] = {'track': Track(name, 'binaural', difference=hz).__dict__}
    presets['Customizado'] = {'track': Track().__dict__}
    return presets
