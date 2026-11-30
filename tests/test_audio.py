from dataclasses import replace
from threading import Event

import numpy as np
import pytest

from studio.audio import BLOCK, analyze, oscillator, spectrum, stream
from studio.media import ffmpeg
from studio.project import Project, Track
from studio.render import audio_checkpoint


def tone(**fields):
    return Track(fade_in=0, fade_out=0, gain=0, **fields)


def test_binaural_separation_and_pure_tone(tmp_path):
    rate = 48000
    t = np.arange(rate*2)/rate
    binaural = oscillator(tone(source='binaural'), t, rate)
    hz, fft = spectrum(binaural, rate)
    assert list(hz[np.argmax(fft, axis=0)]) == [526, 530]
    assert fft[np.argmin(abs(hz-526)),1] < 1e-5
    track = tone(source='binaural',binaural_mode='asymmetric',left=402,right=417)
    hz, fft = spectrum(oscillator(track,t,rate),rate)
    assert list(hz[np.argmax(fft,axis=0)]) == [402,417]
    hz, fft = spectrum(oscillator(tone(frequency=528),t,rate),rate)
    assert list(hz[np.argmax(fft,axis=0)]) == [528,528]


@pytest.mark.parametrize('mode', ['am','fm','monaural','isochronic'])
def test_modulations(mode):
    rate = 48000
    t = np.arange(rate*2)/rate
    source = mode if mode in ('monaural','isochronic') else 'sine'
    track = tone(source=source,modulation=mode if mode in ('am','fm') else 'none',mod_depth=.7)
    hz, fft = spectrum(oscillator(track,t,rate),rate)
    delta = 2 if mode == 'monaural' else 4
    for frequency in (528-delta,528+delta):
        assert fft[np.argmin(abs(hz-frequency)),0] > .09


@pytest.mark.parametrize('source', ['square','saw','triangle'])
def test_bandlimited_waveforms(source):
    rate = 48000
    time = np.arange(rate)/rate
    hz, power = spectrum(oscillator(tone(source=source,frequency=11000),time,rate),rate)
    valid = np.isin(hz,[10999,11000,11001,21999,22000,22001])
    assert np.max(power[~valid]) < 1e-6


def test_clipping_metrics(tmp_path):
    rate = 48000
    samples = oscillator(tone(frequency=500),np.arange(rate)/rate,rate)*1.4
    path = tmp_path/'mix.f32le'
    samples.astype('<f4').tofile(path)
    report = analyze([path],rate)
    assert report['seconds'] == 1
    assert report['clipped_samples'] > 0
    assert report['true_peak_dbtp'] > 2
    assert report['correlation'] == pytest.approx(1)
    assert report['dc_offset'] == pytest.approx([0,0],abs=1e-7)


def test_checkpoint_resumes_bit_exact(tmp_path):
    project = replace(Project(),seconds=3,segment=1,master_eq_gain=-4)
    direct = b''.join(block.tobytes() for block in stream(project,tmp_path,Event()))
    manifest = {}
    closed = Event()
    from studio.media import Cancelled
    def interrupt(progress, stage):
        if manifest.get('audio_frames', 0) and progress > .08:
            closed.set()
    with pytest.raises(Cancelled):
        audio_checkpoint(project,tmp_path,manifest,closed,interrupt)
    assert manifest['audio_frames'] % BLOCK == 0
    recovered = audio_checkpoint(project,tmp_path,manifest,Event(),lambda *_:None)
    assert recovered.read_bytes() == direct


def test_imported_loop_and_stereo(tmp_path):
    filename = tmp_path/'Gravação São Paulo.flac'
    ffmpeg('-v','error','-f','lavfi','-i','aevalsrc=0.4*sin(2*PI*600*t)|0.2*sin(2*PI*900*t):s=48000',
           '-t',.113,filename)
    p = replace(Project(),seconds=.75,tracks=[tone(source='file',path=str(filename),crossfade=.02)],headroom=0)
    samples = np.concatenate(list(stream(p,tmp_path,Event())))
    assert len(samples) == 36000
    assert np.max(np.abs(np.diff(samples,axis=0))) < .065
    hz,power = spectrum(samples,p.rate)
    assert hz[np.argmax(power[:,0])] == pytest.approx(600,abs=12)
    assert hz[np.argmax(power[:,1])] == pytest.approx(900,abs=12)
