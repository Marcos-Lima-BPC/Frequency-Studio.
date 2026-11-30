"""Renderização segmentada com publicação atômica e AAC contínuo."""
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from threading import Event
import hashlib
import json
import math
import os
import shutil


from PIL import Image

from .audio import BLOCK, analyze, raw_input, stream
from .library import sha256
from .media import Cancelled, ffmpeg, probe
from .project import now, write_json
from .visual import layer_image, palette

HARDWARE = {'nvenc': 'nvenc', 'amf': 'amf', 'qsv': 'qsv'}


def profiles(codec):
    return ['libx265' if codec == 'h265' else 'libx264',
            *(f'{"hevc" if codec == "h265" else "h264"}_{key}' for key in HARDWARE)]


@lru_cache(maxsize=16)
def encoder_available(name):
    try:
        ffmpeg('-v', 'error', '-f', 'lavfi', '-i', 'color=s=128x128:r=24',
               '-frames:v', 2, '-pix_fmt', 'yuv420p', '-c:v', name, '-threads', 2, '-f', 'null', '-')
    except RuntimeError:
        return False
    return True


def encoder_args(name, project):
    options = ['-c:v', name, '-threads', 4]
    if name.startswith('libx'):
        options += ['-preset', 'veryfast', '-crf', project.crf]
        if name == 'libx264' and project.fps <= 2:
            options += ['-tune', 'stillimage']
        if name == 'libx265':
            options += ['-x265-params', 'pools=2:frame-threads=2']
    elif name.endswith('nvenc'):
        options += ['-rc', 'vbr', '-cq', project.crf, '-b:v', 0]
    elif name.endswith('amf'):
        options += ['-rc', 'cqp', '-qp_i', project.crf, '-qp_p', project.crf]
    else:
        options += ['-global_quality', project.crf]
    return options


def video_inputs(project, folder, start_frame, frames, cancel):
    w, h, fps = project.width, project.height, project.fps
    colors = palette(project)[1:]
    base = folder / 'canvas.png'
    if not base.exists():
        Image.new('RGB', (w, h)).save(base)
    args = ['-loop', 1, '-framerate', fps, '-i', base]
    filters = ['[0:v]format=rgba[canvas0]']
    for i, layer in enumerate(project.visuals, 1):
        if layer.kind == 'video':
            data = probe(layer.path, cancel)
            duration = float(data['format'].get('duration', 0))
            start = start_frame/fps
            args += ['-stream_loop', -1, '-ss', start % duration if duration > 0 else start, '-i', layer.path]
            chain = (f'fps={fps},scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},'
                     f'eq=brightness={.25*(layer.brightness-1)}:contrast={layer.contrast}')
            if layer.vignette:
                chain += f':saturation=1,vignette=angle={layer.vignette*math.pi/3}'
            chain += f',format=rgba,colorchannelmixer=aa={layer.opacity}'
        else:
            still = folder / f'layer-{i}.png'
            if not still.exists():
                layer_image(layer, (w, h), colors).save(still)
            args += ['-loop', 1, '-framerate', fps, '-i', still]
            chain = 'format=rgba'
        if layer.zoom:
            absolute = f'(on+{start_frame})/{fps}'
            zoom = f'1+{layer.zoom}*(0.5-0.5*cos(2*PI*({absolute})/80))'
            chain += (f",scale={w*2}:{h*2},zoompan=z='{zoom}':"
                      f"x='(iw-iw/zoom)*{(1+layer.x)/2}':y='(ih-ih/zoom)*{(1+layer.y)/2}':"
                      f'd=1:s={w}x{h}:fps={fps},format=rgba')
        filters.append(f'[{i}:v]{chain}[layer{i}]')
        filters.append(f'[canvas{i-1}][layer{i}]overlay=format=rgb:shortest=1[canvas{i}]')
    filters.append(f'[canvas{len(project.visuals)}]scale=out_color_matrix=bt709,format=yuv420p[video]')
    return [*args, '-filter_complex', ';'.join(filters), '-map', '[video]', '-frames:v', frames,
            '-pix_fmt', 'yuv420p', '-colorspace', 'bt709', '-color_trc', 'bt709', '-color_primaries', 'bt709']


def estimate(project, *, wav=False):
    # Conservative planning target. CRF output size depends on scene complexity.
    compressed = int(project.seconds * (project.bitrate*125 + project.width*project.height*project.fps*.018))
    return {'video_estimate': compressed,
            'workspace_estimate': compressed*3 + int(project.seconds*project.rate*(8+6*wav))}


def fingerprint(project, options):
    sources = {Path(item.path) for item in [*project.active_tracks(), *project.visuals] if item.path}
    settings = options.get('thumbnail_settings', {})
    sources.update(Path(settings[key]) for key in ('image', 'font', 'logo') if settings.get(key))
    data = [project.data(), options, [(str(path), sha256(path)) for path in sorted(sources)]]
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def audio_checkpoint(project, folder, manifest, cancel, report):
    path = folder / 'mix.f32le'
    total = round(project.seconds*project.rate)
    committed = manifest.get('audio_frames', 0)
    state = manifest.get('audio_state')
    if not path.exists() or path.stat().st_size < committed*8 or state is None:
        committed, state = 0, None
    if committed == total:
        return path
    interval = max(BLOCK, round(project.segment*project.rate/BLOCK)*BLOCK)
    offset = committed
    checkpoint_state = None

    def checkpoint(end, tracks, filters):
        nonlocal checkpoint_state
        if end % interval == 0 or end == total:
            checkpoint_state = {'rng': [t.rng.bit_generator.state for t in tracks],
                                'filters': [f.state.tolist() for f in filters]}

    with path.open('r+b' if path.exists() else 'w+b') as file:
        file.truncate(committed*8)
        file.seek(committed*8)
        for block in stream(project, folder, cancel, offset=committed, state=state, checkpoint=checkpoint):
            offset += len(block)
            file.write(block.tobytes())
            if checkpoint_state is not None:
                file.flush()
                os.fsync(file.fileno())
                manifest['audio_frames'] = offset
                manifest['audio_state'] = checkpoint_state
                write_json(folder/'manifest.json', manifest)
                checkpoint_state = None
            report(.20 * offset/total, 'Síntese e mixagem')
    return path


def video_segment_valid(path, frames, project, cancel):
    if not path.is_file():
        return False
    try:
        info = probe(path, cancel)['streams']
        video = info[0]
        return (len(info) == 1 and video['codec_name'] == ('hevc' if project.codec == 'h265' else 'h264')
                and video['width'] == project.width and video['height'] == project.height
                and int(video.get('nb_frames', 0)) == frames and video.get('pix_fmt') == 'yuv420p')
    except (RuntimeError, KeyError, IndexError, ValueError):
        return False


def encode_segments(project, folder, manifest, cancel, report, log):
    total = math.ceil(project.seconds*project.fps-1e-9)
    stride = max(1, round(project.segment*project.fps))
    cpu, *hardware = profiles(project.codec)
    requested = hardware if project.encoder == 'auto' else (
        [hardware[list(HARDWARE).index(project.encoder)]] if project.encoder != 'cpu' else [])
    name = manifest.get('encoder')
    if name is None:
        name = next((encoder for encoder in requested if encoder_available(encoder)), cpu)
    try:
        return encode_with(project, folder, manifest, total, stride, name, cancel, report, log)
    except RuntimeError as error:
        if name == cpu:
            raise
        with log.open('a', encoding='utf-8') as file:
            file.write(f'\nFallback {name} → {cpu}: {error}\n')
        return encode_with(project, folder, manifest, total, stride, cpu, cancel, report, log)


def encode_with(project, folder, manifest, total, stride, name, cancel, report, log):
    if manifest.get('encoder') != name:
        manifest['encoder'] = name
        manifest['video'] = {}
        write_json(folder/'manifest.json', manifest)
    records = manifest.setdefault('video', {})
    segments = []
    for i, start in enumerate(range(0, total, stride)):
        if cancel.is_set():
            raise Cancelled()
        frames = min(stride, total-start)
        path = folder / f'video-{i:05d}.mp4'
        temporary = folder / 'video.partial.mp4'
        fraction = lambda t: .35+.58*min(1, (start+t*project.fps)/total)
        if (not path.is_file() or records.get(path.name) != sha256(path)
                or not video_segment_valid(path, frames, project, cancel)):
            args = video_inputs(project, folder, start, frames, cancel)
            ffmpeg('-v', 'warning', '-progress', 'pipe:1', *args, *encoder_args(name, project),
                   '-an', '-video_track_timescale', 120000, temporary, cancel=cancel, log=log,
                   progress=lambda t: report(fraction(t), f'Vídeo · {name}'))
            if not video_segment_valid(temporary, frames, project, cancel):
                raise RuntimeError('Segmento de vídeo inválido.')
            temporary.replace(path)
            records[path.name] = sha256(path)
            write_json(folder/'manifest.json', manifest)
        segments.append(path)
        report(fraction(frames/project.fps), f'Vídeo · {name}')
    return segments


def validate_video(path, project, cancel):
    data = probe(path, cancel)
    video = next((s for s in data.get('streams', []) if s['codec_type'] == 'video'), {})
    audio = next((s for s in data.get('streams', []) if s['codec_type'] == 'audio'), {})
    duration = float(data['format']['duration'])
    if (video.get('width') != project.width or video.get('height') != project.height
            or video.get('codec_name') != ('hevc' if project.codec == 'h265' else 'h264')
            or video.get('pix_fmt') != 'yuv420p' or video.get('color_space') != 'bt709'
            or audio.get('channels') != 2 or audio.get('sample_rate') != '48000'
            or audio.get('codec_name') != 'aac' or abs(duration-project.seconds) > 1/project.fps+.06):
        raise RuntimeError('FFprobe rejeitou o vídeo final.')
    return data


def render(project, output, cache, *, options=None, cancel=None, report=lambda p, s: None):
    from .publishing import deliver
    options = options or {}
    cancel = cancel or Event()
    if cancel.is_set():
        raise Cancelled()
    project.validate()
    output = Path(output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise FileExistsError('Já existe uma saída neste caminho.')
    folder = Path(cache).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    log = folder/'render.log'
    identity = fingerprint(project, options)
    manifest_path = folder/'manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8')) if manifest_path.exists() else {}
    if manifest and manifest.get('fingerprint') != identity:
        raise RuntimeError('Configuração ou recursos mudaram desde o checkpoint. Crie um novo trabalho.')
    manifest.setdefault('fingerprint', identity)
    manifest.setdefault('created', now())
    write_json(manifest_path, manifest)
    space = estimate(project, wav=options.get('wav', False))
    already = sum(p.stat().st_size for p in folder.iterdir() if p.is_file())
    inputs = 0
    for track in project.active_tracks():
        if track.source != 'file':
            continue
        data = probe(track.path, cancel)
        length = float(data['format'].get('duration') or project.seconds)
        length = min(length, track.duration or project.seconds, project.seconds-track.start)
        inputs += math.ceil(length*project.rate)*8
    if shutil.disk_usage(folder).free + already < space['workspace_estimate']+inputs:
        raise OSError('Espaço insuficiente para renderizar no cache.')
    destination_size = space['video_estimate']
    if options.get('package') and options.get('wav'):
        destination_size += math.ceil(project.seconds*project.rate)*6
    if shutil.disk_usage(output.parent).free < destination_size:
        raise OSError('Espaço insuficiente no destino.')
    audio = audio_checkpoint(project, folder, manifest, cancel, report)
    report(.22, 'Analisando loudness e true peak')
    quality = analyze([audio], project.rate, cancel, log)
    gain, peak = 0., quality['true_peak_dbtp']
    if project.normalize_lufs is not None and quality['lufs'] is not None:
        gain = project.normalize_lufs-quality['lufs']
    if peak is not None:
        gain = min(gain, project.true_peak-peak-.10)
    quality['applied_gain_db'] = gain
    quality['ceiling_dbtp'] = project.true_peak
    quality['estimated_pcm_true_peak_dbtp'] = peak+gain if peak is not None else None
    segments = encode_segments(project, folder, manifest, cancel, report, log)
    concatenation = folder/'video.ffconcat'
    frame_count = math.ceil(project.seconds*project.fps-1e-9)
    stride = max(1, round(project.segment*project.fps))
    lines = ['ffconcat version 1.0']
    for index, part in enumerate(segments):
        frames = min(stride, frame_count - index*stride)
        lines.extend((f"file '{part.name}'", f'duration {frames/project.fps:.9f}'))
    concatenation.write_text('\n'.join(lines)+'\n', encoding='ascii')
    final = folder/'final.mp4'
    report(.94, 'Codificando AAC e validando')
    # Lossy AAC can overshoot the PCM ceiling. Check the decoded signal and lower
    # the gain before retrying the mux if necessary.
    video_probe = None
    for _ in range(3):
        ffmpeg('-v', 'warning', '-f', 'concat', '-safe', 1, '-i', concatenation,
               *raw_input([audio], project.rate), '-map', '0:v:0', '-map', '1:a:0',
               '-c:v', 'copy', '-af', f'volume={gain}dB', '-c:a', 'aac', '-b:a', f'{project.bitrate}k',
               '-ar', 48000, '-ac', 2, '-movflags', '+faststart', final, cancel=cancel, log=log)
        video_probe = validate_video(final, project, cancel)
        _, stats = ffmpeg('-i', final, '-map', '0:a:0', '-af', 'loudnorm=print_format=json',
                          '-f', 'null', '-', cancel=cancel, log=log)
        start, end = stats.rfind('{'), stats.rfind('}')
        measured = json.loads(stats[start:end+1])
        final_peak = float(measured['input_tp'])
        if final_peak <= project.true_peak:
            break
        gain -= final_peak-project.true_peak+.25
    else:
        raise RuntimeError('O AAC excedeu o teto de true peak após três tentativas.')
    quality['applied_gain_db'] = gain
    quality['estimated_pcm_true_peak_dbtp'] = peak+gain if peak is not None else None
    quality['aac_true_peak_dbtp'] = final_peak if math.isfinite(final_peak) else None
    loudness = float(measured['input_i'])
    quality['aac_lufs'] = loudness if math.isfinite(loudness) else None
    quality['encoder'] = manifest['encoder']
    quality['validated_seconds'] = float(video_probe['format']['duration'])
    from .library import asset
    if options.get('package'):
        records = {item.get('path'): item for item in project.assets}
        paths = {item.path for item in [*project.tracks,*project.visuals] if item.path}
        settings = options.get('thumbnail_settings', {})
        paths.update(settings[key] for key in ('image','font','logo') if settings.get(key))
        for item in sorted(paths):
            if item not in records or not records[item].get('sha256'):
                records[item] = asset(item, records.get(item, {}))
        project = replace(project, assets=list(records.values()))
    project = replace(project, history=[*project.history, {'output': str(output), 'created': now(),
                                                           'encoder': manifest['encoder']}])
    deliver(project, output, options, final, audio, quality, cancel, log)
    manifest['completed'] = now()
    write_json(manifest_path, manifest)
    report(1, 'Concluído')
    return quality


def export_audio(project, destination, folder, cancel):
    destination = Path(destination)
    if destination.exists():
        raise FileExistsError(destination)
    codecs = {'.wav': 'pcm_s24le', '.flac': 'flac', '.m4a': 'aac', '.aac': 'aac'}
    codec = codecs[destination.suffix.lower()]
    folder.mkdir(parents=True, exist_ok=True)
    raw = folder/'standalone.f32le'
    with raw.open('wb') as file:
        for block in stream(project, folder, cancel):
            file.write(block.tobytes())
    report = analyze([raw], project.rate, cancel)
    gain = (project.normalize_lufs-report['lufs'] if project.normalize_lufs is not None
            and report['lufs'] is not None else 0)
    if report['true_peak_dbtp'] is not None:
        gain = min(gain, project.true_peak-report['true_peak_dbtp']-.1)
    temp = folder / ('standalone'+destination.suffix)
    args = ['-b:a', f'{project.bitrate}k', '-ar', 48000] if codec == 'aac' else (
        ['-sample_fmt', 's32', '-bits_per_raw_sample', 24] if codec == 'flac' else (['-rf64', 'auto'] if codec == 'pcm_s24le' else []))
    ffmpeg('-v', 'error', *raw_input([raw], project.rate), '-af', f'volume={gain}dB',
           '-c:a', codec, *args, temp, cancel=cancel)
    from .publishing import publish_file
    publish_file(temp, destination, cancel)
    return report
