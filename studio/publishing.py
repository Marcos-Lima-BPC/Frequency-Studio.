"""Metadados editoriais, créditos e pacote de publicação."""
from pathlib import Path
import os
import shutil
import tempfile

from .audio import raw_input
from .media import Cancelled, ffmpeg
from .project import write_json
from .visual import palette, thumbnail


def describe(project, english=False):
    details, terms = [], []
    for track in project.active_tracks():
        if track.source == 'binaural':
            l, r = track.carriers()
            details.append(f'{l:g} / {r:g} Hz · {abs(r-l):g} Hz ' + ('binaural difference' if english else 'de diferença binaural'))
            terms.append(f'{(l+r)/2:g} Hz binaural')
        elif track.source in ('sine', 'monaural', 'isochronic', 'triangle', 'square', 'saw', 'drone', 'pad', 'harmonics'):
            details.append(f'{track.name} · {track.frequency:g} Hz')
            terms.append(f'{track.frequency:g} Hz')
        else:
            details.append(track.name + (' · synthesized' if english else ' · sintetizado') if track.source != 'file' else track.name)
    return details, list(dict.fromkeys(terms))


def seo(project, english=False):
    details, terms = describe(project, english)
    categories = dict(zip(('Sono', 'Relaxamento', 'Estudo', 'Concentração', 'Meditação', 'Contemplação'),
                          ('Sleep', 'Relaxation', 'Study', 'Focus', 'Meditation', 'Contemplation')))
    category = categories[project.category] if english else project.category
    credits = '\n'.join(asset.get('attribution') or ' · '.join(str(asset.get(key, '')) for key in
                         ('name', 'author', 'license', 'url')).strip(' ·') for asset in project.assets)
    heading = 'Audio layers' if english else 'Camadas de áudio'
    comment = ('Which layer stood out to you?' if english else 'Qual camada você percebeu primeiro?')
    description = (f'{category} · {project.seconds/60:g} min\n\n{heading}\n' +
                   ('\n'.join(details) or ('Silence' if english else 'Silêncio')) +
                   (f'\n\n{"Credits" if english else "Créditos"}\n{credits}' if credits else ''))
    slug = {'Sono':'Sono','Relaxamento':'Relaxamento','Estudo':'Estudo','Concentração':'Concentracao',
            'Meditação':'Meditacao','Contemplação':'Contemplacao'}.get(category, category)
    return {'title': (' · '.join([category,*terms]) if terms else project.name)[:100],
            'description': description, 'hashtags': f'#{slug} #AmbientAudio',
            'keywords': ', '.join([category, *terms]), 'tags': ', '.join([category, 'ambient audio', *terms]),
            'playlist': category, 'pinned_comment': comment, 'credits': credits}


def prompts(project, style, environment, lighting, composition, perspective, symbols, resolution):
    concept, *colors = palette(project)
    _, terms = describe(project)
    tone = ', '.join(terms)
    translated = {
        'Montanhas e cavernas': 'Mountains and caves', 'Floresta úmida': 'Humid forest',
        'Horizonte e fogo suave': 'Horizon and soft firelight', 'Aurora': 'Aurora',
        'Floresta esmeralda e luz dourada': 'Emerald forest and golden light',
        'Pôr do sol': 'Sunset', 'Água cristalina': 'Crystal-clear water',
        'Céu profundo': 'Deep sky', 'Cosmos e luz branca-dourada': 'Cosmos and white-gold light',
    }
    scene = environment or concept
    english_scene = environment or translated.get(concept, concept)
    category = dict(zip(('Sono','Relaxamento','Estudo','Concentração','Meditação','Contemplação'),
                        ('sleep','relaxation','study','focus','meditation','contemplation')))[project.category]
    return {
        'pt': (f'{scene}. Contexto editorial de {project.category.lower()} {tone}. Estilo {style}. '
               f'Paleta {", ".join(colors)}. Luz {lighting}. Composição {composition}. '
               f'Perspectiva {perspective}. Elementos {symbols}. Resolução {resolution}. '
               'Negativo: texto, logotipos, flashes, ruído de compressão.'),
        'en': (f'{english_scene}. Editorial imagery for {category}, {tone}. Art style: {style}. Palette: {", ".join(colors)}. '
               f'Lighting: {lighting}. Composition: {composition}. Perspective: {perspective}. '
               f'Symbols: {symbols}. Resolution: {resolution}. Negative: text, logos, flashing light, compression artifacts.')
    }


def publish_file(source, destination, cancel):
    destination = Path(destination)
    with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as file:
        staged = Path(file.name)
        try:
            with Path(source).open('rb') as reader:
                while block := reader.read(1024*1024):
                    if cancel.is_set():
                        raise Cancelled()
                    file.write(block)
            file.flush()
            os.fsync(file.fileno())
            file.close()
            if cancel.is_set():
                raise Cancelled()
            if os.name == 'nt':
                staged.rename(destination)
            else:
                os.link(staged, destination)  # Atomic no-clobber on the same volume.
        finally:
            file.close()
            staged.unlink(missing_ok=True)


def deliver(project, output, options, video, audio, quality, cancel, log):
    if not options.get('package'):
        publish_file(video, output, cancel)
        return
    with tempfile.TemporaryDirectory(dir=output.parent, prefix='.publicacao-') as stage:
        folder = Path(stage)/'package'
        folder.mkdir()
        if options.get('video', True):
            publish_file(video, folder/'video.mp4', cancel)
        if options.get('thumbnail', True):
            settings = options.get('thumbnail_settings', {})
            thumbnail(project, (1280,720), settings, cancel).save(folder/'thumbnail.png')
        if options.get('wav'):
            # RF64 keeps long 24-bit exports readable past the RIFF 4 GiB limit.
            ffmpeg('-v', 'error', *raw_input([audio], project.rate), '-af',
                   f'volume={quality["applied_gain_db"]}dB', '-c:a', 'pcm_s24le', '-rf64', 'auto',
                   folder/'audio.wav', cancel=cancel, log=log)
        if options.get('metadata', True):
            data = seo(project, options.get('english', False))
            data.update(project.metadata.get('reviewed', {}).get('en' if options.get('english') else 'pt', {}))
            for key, value in data.items():
                (folder/f'{key}.txt').write_text(value+'\n', encoding='utf-8')
        for filename, data in (('project.json', project.data()), ('licenses.json', project.assets),
                               ('quality_report.json', quality)):
            write_json(folder/filename, data)
        if cancel.is_set():
            raise Cancelled()
        # Reserve the destination without ever replacing an existing directory.
        output.mkdir()
        try:
            for file in folder.iterdir():
                file.replace(output/file.name)
        except BaseException:
            shutil.rmtree(output)
            raise


def portable_project(project, output, cancel):
    from .library import sha256
    output = Path(output).absolute()
    with tempfile.TemporaryDirectory(dir=output.parent, prefix='.projeto-') as temporary:
        root = Path(temporary)/'project'
        resources = root/'assets'
        resources.mkdir(parents=True)
        copied = {}

        def copy(path):
            if not path:
                return ''
            source = Path(path).resolve()
            if source not in copied:
                name = sha256(source)[:16]+'-'+source.name
                destination = resources/name
                if not destination.exists():
                    publish_file(source, destination, cancel)
                copied[source] = 'assets/'+name
            return copied[source]

        for layer in [*project.tracks, *project.visuals]:
            layer.path = copy(layer.path)
        for resource in project.assets:
            if resource.get('path'):
                resource['path'] = copy(resource['path'])
        for preset in project.presets.values():
            if preset.get('track', {}).get('path'):
                preset['track']['path'] = copy(preset['track']['path'])
        settings = project.metadata.get('thumbnail', {})
        for key in ('image','font','logo'):
            if settings.get(key):
                settings[key] = copy(settings[key])
        write_json(root/'project.json', project.data())
        if cancel.is_set():
            raise Cancelled()
        output.mkdir()
        try:
            for file in root.iterdir():
                file.replace(output/file.name)
        except BaseException:
            shutil.rmtree(output)
            raise
    return output/'project.json'


def import_branding(project, manifest, database, cancel):
    import json
    from PIL import ImageColor
    from .library import asset
    from .project import Track, Visual
    data = json.loads(manifest.read_text(encoding='utf-8-sig'))
    palettes = data.get('palettes', data if all(str(k).isdigit() for k in data) else {})
    for palette_key, colors in palettes.items():
        if not palette_key.isdigit() or not isinstance(colors, list) or len(colors) != 4:
            raise ValueError('Identidade inválida: cada frequência exige conceito e três cores.')
        for color in colors[1:]:
            ImageColor.getrgb(color)
    project.branding.update(palettes)
    for item in data.get('assets', []):
        if cancel.is_set():
            raise Cancelled()
        source = manifest.parent/item['path']
        record = asset(source,{key:value for key,value in item.items() if key != 'path'})
        database.register(record)
        project.assets = [a for a in project.assets if a.get('path') != record['path']]
        project.assets.append(record)
    for item in data.get('visuals', []):
        layer = Visual(**item)
        if layer.path:
            layer.path = str((manifest.parent/layer.path).resolve())
        project.visuals.append(layer)
    for name, preset in data.get('presets', {}).items():
        if 'track' in preset:
            if preset['track'].get('path'):
                preset['track']['path'] = str((manifest.parent/preset['track']['path']).resolve())
            Track(**preset['track']).validate(project.rate)
        project.presets[name] = preset
    settings = project.metadata.setdefault('thumbnail', {})
    settings.update(data.get('thumbnail', {}))
    for key in ('image','font','logo'):
        if settings.get(key):
            settings[key] = str((manifest.parent/settings[key]).resolve())
    project.validate()
    return project
