from dataclasses import asdict
from pathlib import Path
from threading import Event
import json

import pytest
from PIL import Image

from studio.library import Database, asset
from studio.project import Project, Track, Visual, load, save
from studio.publishing import portable_project, seo
from legacy.engine import Config


def test_legacy_and_project_roundtrip(tmp_path):
    config = Config(scene='Nebulosa violeta',ambient='ocean',binaural=7.83)
    old = tmp_path/'Legado.json'
    old.write_text(json.dumps(asdict(config)),encoding='utf-8')
    p = load(old)
    assert p.tracks[0].carriers() == pytest.approx((524.085,531.915))
    assert p.tracks[1].source == 'ocean'
    assert p.visuals[0].kind == 'nebula'
    path = tmp_path/'São Paulo - 2.0.json'
    save(p,path)
    assert load(path).data() == p.data()


def test_licenses_and_portable_references(tmp_path):
    image = tmp_path/'Floresta úmida.png'
    Image.new('RGB',(16,16),'blue').save(image)
    record = asset(image,{'license':'CC0','commercial':True})
    db = Database(tmp_path/'studio.sqlite')
    db.register(record)
    assert db.assets() == [record]
    p = Project(visuals=[Visual('image', str(image))],assets=[record],
                metadata={'thumbnail':{'image':str(image)}})
    exported = portable_project(p,tmp_path/'Exportação portátil',Event())
    image.unlink()
    reloaded = load(exported)
    reloaded.validate()
    assert Path(reloaded.visuals[0].path).is_file()
    assert reloaded.visuals[0].path == reloaded.metadata['thumbnail']['image']
    assert reloaded.assets[0]['sha256'] == record['sha256']


def test_job_recovery_and_unique_active_destination(tmp_path):
    import sqlite3
    db = Database(tmp_path/'state.sqlite')
    target = tmp_path/'video.mp4'
    job = db.enqueue(Project(),target,{})
    with pytest.raises(sqlite3.IntegrityError):
        db.enqueue(Project(),target,{})
    assert db.claim()['id'] == job
    reopened = Database(db.path)
    reopened.recover()
    assert reopened.jobs()[0]['status'] == 'Interrompido'
    reopened.retry(job)
    assert reopened.claim()['id'] == job


def test_seo_reflects_actual_layers():
    p = Project(tracks=[Track('Faixa em solo', 'binaural', frequency=528, solo=True),
                        Track('Tom em segundo plano', frequency=963),
                        Track('Silenciado', frequency=111, mute=True)])
    for language in (False, True):
        data = seo(p, language)
        assert '526 / 530 Hz' in data['description']
        assert '963' not in str(data) and '111' not in str(data)
