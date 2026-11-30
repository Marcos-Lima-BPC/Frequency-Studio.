"""Síntese estéreo em blocos, estados contínuos e análise de qualidade."""
from contextlib import ExitStack
from pathlib import Path
import json
import math
import re

import numpy as np
from scipy import signal

from .media import ffmpeg, Cancelled
from .project import AMBIENTS

BLOCK = 16384
TAU = 2 * np.pi


def db(value):
    return 20 * math.log10(value) if value > 0 else None


def amplitude(value):
    return 10 ** (value / 20)


def equalizer(rate, frequency, gain):
    a = 10 ** (gain / 40)
    w = TAU * frequency / rate
    alpha = np.sin(w) / 2
    b = [1 + alpha*a, -2*np.cos(w), 1 - alpha*a]
    return signal.tf2sos(b, [1 + alpha/a, -2*np.cos(w), 1 - alpha/a])


class Filter:
    def __init__(self, sos):
        self.sos = np.asarray(sos)
        self.state = np.zeros((len(sos), 2, 2))

    def apply(self, data):
        data, self.state = signal.sosfilt(self.sos, data, axis=0, zi=self.state)
        return data


def oscillator(track, t, rate):
    kind = track.source
    f = track.frequency
    mod = np.sin(TAU * track.mod_rate * t)
    shift = track.mod_depth * mod if track.modulation == 'fm' else 0
    phase = TAU * f * t + shift
    limit = rate / 2 - (track.mod_rate * (1 + track.mod_depth) if track.modulation != 'none' else 0)
    if kind == 'binaural':
        left, right = track.carriers()
        result = np.column_stack((np.sin(TAU*left*t + shift), np.sin(TAU*right*t + shift)))
    elif kind == 'monaural':
        result = np.sin(phase) * np.cos(np.pi * track.difference * t)
    elif kind in ('triangle', 'square', 'saw', 'harmonics'):
        coeffs = track.harmonics if kind == 'harmonics' else [
            ((-1)**((n-1)//2) / n**2 if kind == 'triangle' else 1/n) if n % 2 else 0
            for n in range(1, 129)] if kind != 'saw' else [(-1)**(n+1)/n for n in range(1, 129)]
        result = np.zeros(len(t))
        scale = 0
        for n, gain in enumerate(coeffs, 1):
            if n * f >= limit:
                break
            if gain:
                result += gain * np.sin(TAU*n*f*t + shift)
                scale += abs(gain)
        result /= max(1, scale)
    elif kind in ('pad', 'drone'):
        ratios = (1, 1.003, 1.498, 2.002) if kind == 'pad' else (.5, 1, 1.501, 2)
        parts = [(np.sin(TAU*f*r*t+shift) * (.73+.27*np.sin(TAU*(.047+i*.019)*t)))
                 for i, r in enumerate(ratios) if f*r+.15 < limit]
        result = np.column_stack((sum(parts[::2], np.zeros(len(t)))/2,
                                  sum(parts[1::2], np.zeros(len(t)))/2))
    elif kind == 'isochronic':
        pulse = np.zeros(len(t))
        pulse_rate = track.mod_rate or 4
        for n in (1, 3, 5):
            if f+n*pulse_rate < limit:
                pulse += np.sin(TAU*n*pulse_rate*t) / n
        result = np.sin(phase) * (.5 + .32*pulse)
    else:
        result = np.sin(phase)
    if result.ndim == 1:
        result = np.column_stack((result, result))
    if track.modulation == 'am':
        result *= (1-track.mod_depth/2+track.mod_depth/2*mod)[:, None]
    return result


class MixerTrack:
    def __init__(self, track, rate, duration, folder, cancel, index, resources, decode_seconds):
        self.track = track
        self.rate = rate
        self.start = round(track.start * rate)
        self.length = max(0, min(round(duration * rate) - self.start,
                                 round(track.duration * rate) if track.duration else round(duration * rate)))
        self.rng = np.random.default_rng(track.seed)
        self.filters = []
        self.color = None
        self.samples = None
        source = track.source
        if source == 'file':
            limit = min(self.length / rate, decode_seconds)
            path = folder / f'input-{index}-{round(limit*rate)}.f32'
            temp = path.with_suffix('.partial')
            if limit and not path.exists():
                ffmpeg('-v', 'error', '-i', track.path, '-map', '0:a:0', '-vn', '-ac', 2, '-ar', rate,
                       '-t', limit, '-c:a', 'pcm_f32le', '-f', 'f32le', temp, cancel=cancel)
                temp.replace(path)
            if path.exists() and path.stat().st_size >= 8:
                file = resources.enter_context(path.open('rb'))
                import mmap
                mapping = resources.enter_context(mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ))
                self.samples = np.ndarray((len(mapping)//8, 2), dtype='<f4', buffer=mapping)
        if source in ('pink', 'brown') or source in AMBIENTS:
            if source == 'brown':
                sos = signal.butter(1, 45, fs=rate, output='sos')
            else:
                # Approximate a -3 dB/octave slope using cascaded shelves.
                zeros = -TAU * np.array([94, 560, 3340, 17500])
                poles = -TAU * np.array([39, 230, 1370, 8100])
                z, p, k = signal.bilinear_zpk(zeros, poles, 1, fs=rate)
                sos = signal.zpk2sos(z, p, k)
            self.color = Filter(sos)
        if source in AMBIENTS:
            low, high, _ = AMBIENTS[source]
            self.filters.append(Filter(signal.butter(2, (low, high), 'bandpass', fs=rate, output='sos')))
        for key in ('highpass', 'lowpass'):
            value = getattr(track, key)
            if value:
                self.filters.append(Filter(signal.butter(2, value, key, fs=rate, output='sos')))
        if track.eq_gain:
            self.filters.append(Filter(equalizer(rate, track.eq_frequency, track.eq_gain)))
        self.gains = amplitude(track.gain)*np.array([1-max(0, track.pan), 1+min(0, track.pan)])

    def imported(self, indices):
        track, samples = self.track, self.samples
        if samples is None:
            return np.zeros((len(indices), 2))
        size = len(samples)
        if not track.loop:
            data = np.zeros((len(indices), 2))
            valid = indices < size
            data[valid] = samples[indices[valid]]
            # Declick the natural end of a short recording.
            data[valid] *= np.clip((size-1-indices[valid])/max(1, min(size//2, self.rate*.01)), 0, 1)[:, None]
            return data
        overlap = min(size//2, round(max(.005, track.crossfade)*self.rate))
        period = size-overlap
        position = np.where(indices < size, indices, (indices-size) % period+overlap)
        data = samples[position].astype(float)
        mask = position >= period
        if overlap:
            offset = position[mask]-period
            blend = (.5-.5*np.cos(np.pi*(offset+1)/overlap))[:, None]
            data[mask] = data[mask]*(1-blend) + samples[offset]*blend
        return data

    def add(self, mixed, offset):
        begin = max(0, self.start-offset)
        end = min(len(mixed), self.start+self.length-offset)
        if end <= begin:
            return
        track = self.track
        indices = np.arange(offset+begin-self.start, offset+end-self.start)
        time = indices/self.rate
        if track.source == 'file':
            data = self.imported(indices)
        elif track.source in ('white', 'pink', 'brown') or track.source in AMBIENTS:
            data = self.rng.uniform(-1, 1, (len(indices), 2))
            if self.color:
                data = self.color.apply(data) * (5 if track.source == 'brown' else 1)
            if track.source in AMBIENTS:
                _, _, pulse = AMBIENTS[track.source]
                if pulse:
                    shape = np.sin(TAU*pulse*time + .4*np.sin(TAU*.03*time))
                    data *= (.63+.37*shape)[:, None]
        else:
            data = oscillator(track, time, self.rate)
        if (track.source == 'file' or track.source in ('white', 'pink', 'brown', *AMBIENTS)) and track.modulation == 'am':
            data *= (1-track.mod_depth/2+track.mod_depth/2*np.sin(TAU*track.mod_rate*time))[:, None]
        for audio_filter in self.filters:
            data = audio_filter.apply(data)
        attack = min(round(track.fade_in*self.rate), self.length//2)
        release = min(round(track.fade_out*self.rate), self.length//2)
        envelope = np.ones(len(time))
        if attack:
            envelope *= np.sin(np.pi/2*np.minimum(indices/attack, 1))**2
        if release:
            envelope *= np.sin(np.pi/2*np.minimum((self.length-1-indices)/release, 1))**2
        mixed[begin:end] += data * envelope[:, None] * self.gains


def stream(project, folder, cancel, *, frames=None, offset=0, state=None, checkpoint=None):
    rate = project.rate
    full = round(project.seconds*rate)
    frames = full if frames is None else min(full, frames)
    with ExitStack() as resources:
        decode_seconds = project.seconds if frames == full else frames/rate
        tracks = [MixerTrack(t, rate, project.seconds, folder, cancel, i, resources, decode_seconds)
                  for i, t in enumerate(project.active_tracks())]
        master = Filter(equalizer(rate, project.master_eq_frequency, project.master_eq_gain))
        gain = amplitude(project.headroom)
        filters = [master, *(f for track in tracks for f in ([track.color] if track.color else []) + track.filters)]
        if state is not None:
            for track, rng_state in zip(tracks, state['rng'], strict=True):
                track.rng.bit_generator.state = rng_state
            for audio_filter, filter_state in zip(filters, state['filters'], strict=True):
                audio_filter.state = np.asarray(filter_state)
        try:
            for offset in range(offset, frames, BLOCK):
                if cancel.is_set():
                    raise Cancelled()
                mixed = np.zeros((min(BLOCK, frames-offset), 2))
                for track in tracks:
                    track.add(mixed, offset)
                if project.master_eq_gain:
                    mixed = master.apply(mixed)
                if checkpoint is not None:
                    checkpoint(offset+len(mixed), tracks, filters)
                yield (mixed*gain).astype('<f4')
        finally:
            for track in tracks:
                track.samples = None


def analyze(parts, rate, cancel=None, log=None):
    if not parts:
        raise ValueError('Nenhum áudio para analisar.')
    # FFmpeg implements the BS.1770 K-weighting, gating and oversampled true peak.
    inputs = raw_input(parts, rate)
    _, err = ffmpeg('-nostats', *inputs, '-af', 'loudnorm=print_format=json',
                    '-f', 'null', '-', cancel=cancel, log=log)
    loudness = json.loads(re.findall(r'\{\s*"input_i".*?\}', err, re.S)[-1])
    squares = np.zeros(2)
    total = np.zeros(2)
    cross = 0.
    peak = np.zeros(2)
    clips = count = 0
    for path in parts:
        with path.open('rb') as file:
            while True:
                data = np.fromfile(file, dtype='<f4', count=2*BLOCK)
                if not data.size:
                    break
                if cancel and cancel.is_set():
                    raise Cancelled()
                array = data.reshape(-1, 2).astype(float)
                count += len(array)
                total += array.sum(axis=0)
                squares += np.square(array).sum(axis=0)
                peak = np.maximum(peak, np.abs(array).max(axis=0))
                clips += np.count_nonzero(np.abs(array) >= 1)
                cross += np.dot(array[:, 0], array[:, 1])
    def value(key):
        number = float(loudness[key])
        return number if math.isfinite(number) else None
    if not count:
        raise ValueError("O arquivo não contém amostras de áudio.")
    energy = np.maximum(squares-total**2/count, 0)
    denom = np.sqrt(energy.prod())
    return {'seconds': count/rate, 'rate': rate, 'lufs': value('input_i'),
            'true_peak_dbtp': value('input_tp'), 'sample_peak_dbfs': [db(p) for p in peak],
            'rms_dbfs': [db(v) for v in np.sqrt(squares/count)], 'dc_offset': (total/count).tolist(),
            'correlation': float(np.clip((cross-total.prod()/count)/denom, -1, 1)) if denom else None,
            'clipped_samples': int(clips)}


def raw_input(parts, rate):
    if len(parts) != 1:
        raise ValueError('Forneça um fluxo de PCM contínuo.')
    return ['-f', 'f32le', '-ar', rate, '-ac', 2, '-i', str(parts[0])]


def spectrum(samples, rate):
    window = signal.windows.hann(len(samples), sym=False)
    fft = np.abs(np.fft.rfft(samples*window[:, None], axis=0))*2/window.sum()
    return np.fft.rfftfreq(len(samples), 1/rate), fft
