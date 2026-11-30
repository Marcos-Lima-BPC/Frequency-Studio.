from dataclasses import replace
from pathlib import Path
from threading import Event
import hashlib

import pytest
from PIL import Image

from studio.media import Cancelled, ffmpeg, probe
from studio.project import Project, Track, Visual
from studio.render import export_audio, render


def small(**kwargs):
    return replace(Project(), width=320, height=180, seconds=2.5, fps=2, segment=1,
                   visuals=[Visual('forest',zoom=.035),Visual('fog',opacity=.45)], **kwargs)


def test_render_package_windows_style_path(tmp_path):
    path = tmp_path/'Produção com espaços e acentuação'
    project = small(encoder='cpu')
    report = render(project,path,tmp_path/'cache',options={'package':True,'wav':True})
    assert report['validated_seconds'] == 2.5
    assert report['aac_true_peak_dbtp'] <= -1
    assert {'video.mp4','audio.wav','thumbnail.png','quality_report.json','title.txt','description.txt',
            'hashtags.txt','tags.txt','licenses.json','project.json'} <= {p.name for p in path.iterdir()}
    wav = probe(path/'audio.wav')['streams'][0]
    assert wav['codec_name'] == 'pcm_s24le'
    assert wav['sample_rate'] == '48000'
    with Image.open(path/'thumbnail.png') as thumbnail:
        assert thumbnail.size == (1280,720)
    with pytest.raises(FileExistsError):
        render(project,path,tmp_path/'other')


def test_cancel_and_resume_video_segment(tmp_path):
    cache, output = tmp_path/'checkpoint', tmp_path/'recover.mp4'
    project = small(encoder='cpu')
    cancel = Event()
    def stop(progress, stage):
        if progress > .55 and (cache/'video-00000.mp4').is_file():
            cancel.set()
    with pytest.raises(Cancelled):
        render(project,output,cache,cancel=cancel,report=stop)
    assert not output.exists()
    segment = cache/'video-00000.mp4'
    previous = (segment.stat().st_mtime_ns, hashlib.sha256(segment.read_bytes()).hexdigest())
    render(project,output,cache)
    assert previous == (segment.stat().st_mtime_ns, hashlib.sha256(segment.read_bytes()).hexdigest())
    video = probe(output)['streams'][0]
    assert int(video['nb_frames']) == 5


def test_encoder_fallback(tmp_path,monkeypatch):
    import importlib
    module = importlib.import_module('studio.render')
    original = module.encoder_args
    monkeypatch.setattr(module,'encoder_available',lambda _:True)
    monkeypatch.setattr(module,'encoder_args',lambda name, project: original(name,project)
                        if name == 'libx264' else ['-c:v','encoder_inexistente'])
    result = render(small(encoder='nvenc'),tmp_path/'fallback.mp4',tmp_path/'cache')
    assert result['encoder'] == 'libx264'
    assert 'Fallback' in (tmp_path/'cache'/'render.log').read_text(encoding='utf-8')


@pytest.mark.parametrize('extension,codec',[('.wav','pcm_s24le'),('.flac','flac'),('.m4a','aac')])
def test_audio_exports(tmp_path,extension,codec):
    project = replace(Project(),seconds=.5,tracks=[Track(fade_in=0,fade_out=0)])
    path = tmp_path/('Prévia de áudio'+extension)
    export_audio(project,path,tmp_path/'audio',Event())
    stream = probe(path)['streams'][0]
    assert stream['codec_name'] == codec
    assert abs(float(stream['duration'])-.5) < .05


def test_video_source_and_multiple_layers(tmp_path):
    source = tmp_path/'Vídeo de fundo.mp4'
    ffmpeg('-v','error','-f','lavfi','-i','testsrc2=s=160x90:r=12','-t',.8,
           '-c:v','libx264',source)
    project = small(encoder='cpu')
    project.visuals = [Visual('video',str(source),zoom=0,vignette=.2),
                       Visual('particles',opacity=.5,zoom=.03)]
    output = tmp_path/'camadas.mp4'
    render(project,output,tmp_path/'cache')
    assert probe(output)['streams'][0]['nb_frames'] == '5'
