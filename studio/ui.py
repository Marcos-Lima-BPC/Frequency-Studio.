"""Interface PySide6 em português e tarefas em segundo plano."""
from dataclasses import asdict, replace
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from uuid import uuid4
import json
import sys
import wave

import numpy as np
from scipy import signal
from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Qt, QUrl, Signal, Slot, QCoreApplication, QLockFile
from PySide6.QtGui import QColor, QDesktopServices, QImage, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtCore import QPointF
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
    QFileDialog, QFormLayout, QFrame, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
    QListWidget, QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton,
    QScrollArea, QSlider, QSpinBox, QStackedWidget,
    QVBoxLayout, QWidget,
)
from platformdirs import user_data_path

from .audio import spectrum, stream
from .library import Database, asset
from .media import Cancelled
from .project import (CATEGORIES, RATES, RESOLUTIONS, SOURCES, VISUALS, Project, Track,
                      Visual, frequency_presets, load, now, save, write_json)
from .publishing import describe, prompts, seo
from .render import encoder_available, estimate, export_audio, profiles, render
from .visual import RESOURCES, preview, thumbnail

STYLE = """
QWidget { color:#F1F5F9; font-size:14px; }
QMainWindow, QDialog, QWidget#page { background:#0B0F19; }
QFrame#sidebar, QFrame#card { background:#131B2B; border-radius:12px; }
QLabel#brand { font-size:18px; font-weight:700; }
QLabel#title { font-size:28px; font-weight:700; }
QLabel#muted { color:#94A3B8; }
QPushButton { background:#1E293B; border:1px solid #34425B; border-radius:7px; padding:7px 13px; }
QPushButton:hover { border-color:#22D3EE; }
QPushButton:disabled { color:#64748B; }
QPushButton#primary { background:#4F46E5; border-color:#6366F1; font-weight:600; }
QListWidget, QTableWidget, QPlainTextEdit, QLineEdit, QComboBox, QAbstractSpinBox {
    background:#131B2B; border:1px solid #34425B; border-radius:6px; padding:5px;
}
QLineEdit:focus, QPlainTextEdit:focus { border-color:#22D3EE; }
QListWidget::item { padding:8px; border-radius:6px; }
QListWidget::item:selected { background:#273459; color:#A5F3FC; }
QHeaderView::section { background:#1E293B; color:#CBD5E1; padding:6px; border:0; }
QProgressBar { background:#1E293B; border-radius:6px; text-align:center; }
QProgressBar::chunk { background:#4F46E5; border-radius:6px; }
QScrollArea { border:0; }
QToolTip { color:#F1F5F9; background:#131B2B; border:1px solid #34425B; }
"""

LABELS = {
    'name':'Nome', 'source':'Fonte', 'frequency':'Frequência (Hz)', 'difference':'Diferença (Hz)',
    'binaural_mode':'Modo binaural', 'left':'Portadora esquerda (Hz)', 'right':'Portadora direita (Hz)',
    'gain':'Ganho (dB)', 'pan':'Pan (−1 a 1)', 'mute':'Silenciar', 'solo':'Solo',
    'fade_in':'Fade-in (s)', 'fade_out':'Fade-out (s)', 'start':'Início (s)', 'duration':'Duração (0 = até o fim)',
    'loop':'Repetir', 'crossfade':'Crossfade (s)', 'highpass':'Passa-altas (Hz, 0 = desligado)',
    'lowpass':'Passa-baixas (Hz, 0 = desligado)', 'eq_frequency':'Centro do EQ (Hz)', 'eq_gain':'Ganho do EQ (dB)',
    'modulation':'Modulação', 'mod_rate':'Taxa da modulação (Hz)', 'mod_depth':'Profundidade (0 a 1)',
    'harmonics':'Coeficientes harmônicos (JSON)', 'path':'Arquivo', 'seed':'Semente', 'kind':'Tipo de camada',
    'opacity':'Opacidade (0 a 1)', 'zoom':'Intensidade do zoom (0 a 1)', 'x':'Posição X', 'y':'Posição Y',
    'brightness':'Brilho', 'contrast':'Contraste', 'vignette':'Vinheta', 'colors':'Paleta (JSON)',
    'seconds':'Duração (s)', 'width':'Largura', 'height':'Altura', 'fps':'Quadros por segundo',
    'rate':'Taxa de amostragem (Hz)', 'codec':'Codec de vídeo', 'encoder':'Encoder', 'crf':'CRF',
    'bitrate':'AAC (kb/s)', 'segment':'Segmentos (s)', 'headroom':'Headroom (dB)', 'true_peak':'Teto (dBTP)',
    'normalize_lufs':'Normalização opcional (LUFS)', 'master_eq_frequency':'EQ master (Hz)',
    'master_eq_gain':'EQ master (dB)', 'tuning':'Referência musical A4 (Hz)', 'category':'Categoria editorial',
    'author':'Autor', 'origin':'Origem', 'url':'URL', 'license':'Licença', 'obtained':'Data de obtenção',
    'commercial':'Uso comercial', 'modification':'Permite modificação', 'attribution':'Atribuição obrigatória',
    'ai':'Gerado por IA', 'notes':'Observações', 'sha256':'SHA-256',
    'image':'Imagem independente', 'font':'Fonte tipográfica', 'logo':'Logomarca', 'text':'Texto',
    'video':'Incluir MP4', 'thumbnail':'Incluir thumbnail', 'wav':'Incluir WAV 24 bits',
    'metadata':'Incluir metadados', 'english':'Metadados em inglês',
    'style':'Estilo', 'environment':'Ambiente (idealmente bilíngue)', 'lighting':'Iluminação',
    'composition':'Composição', 'perspective':'Perspectiva', 'symbols':'Elementos simbólicos',
    'resolution':'Resolução',
}
SOURCE_NAMES = dict(zip(SOURCES, (
    'Senoidal / tom puro','Triangular','Quadrada','Dente de serra','Harmônicos','Drone','Pad',
    'Ruído branco','Ruído rosa','Ruído marrom','Binaural','Monaural','Isocrônico','Gravação importada',
    'Chuva suave','Chuva intensa','Chuva na janela','Oceano','Ondas','Floresta','Vento','Cachoeira','Rio',
    'Fogueira','Ambiente noturno','Atmosfera','Espaço',
)))
VISUAL_NAMES = dict(zip(VISUALS, ('Floresta','Estrelas','Nebulosa','Preto','Gradiente','Partículas','Névoa',
                                'Raios','Geometria','Mandala','Reflexos','Imagem','Vídeo')))
DECIMALS = {
    'frequency', 'difference', 'left', 'right', 'gain', 'pan', 'fade_in', 'fade_out',
    'start', 'duration', 'crossfade', 'highpass', 'lowpass', 'eq_frequency', 'eq_gain',
    'mod_rate', 'mod_depth', 'opacity', 'zoom', 'x', 'y', 'brightness', 'contrast',
    'vignette', 'seconds', 'segment', 'headroom', 'true_peak', 'master_eq_frequency',
    'master_eq_gain', 'tuning',
}
CHOICES = {
    'source': SOURCE_NAMES, 'kind': VISUAL_NAMES, 'binaural_mode': {'symmetric':'Simétrico', 'asymmetric':'Assimétrico'},
    'modulation': {'none':'Desligada', 'am':'Amplitude (AM)', 'fm':'Frequência (FM)'},
    'category': {x:x for x in CATEGORIES}, 'rate': {x:str(x) for x in RATES},
    'fps': {x:str(x) for x in (1, 2, 24, 30, 60)},
    'codec': {'h264':'H.264', 'h265':'H.265'},
    'encoder': {'auto':'Automático','cpu':'CPU','nvenc':'NVIDIA NVENC','amf':'AMD AMF','qsv':'Intel Quick Sync'},
    'commercial': {None:'Desconhecido', True:'Sim', False:'Não'},
    'modification': {None:'Desconhecido', True:'Sim', False:'Não'},
}


def tr(text):
    return QCoreApplication.translate('FrequencyStudio', text)


class Form(QDialog):
    def __init__(self, parent, title, values):
        super().__init__(parent)
        self.setWindowTitle(tr(title))
        self.resize(590, min(690, 100+len(values)*38))
        layout = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        form = QFormLayout(container)
        scroll.setWidget(container)
        layout.addWidget(scroll)
        self.inputs = {}
        for key, value in values.items():
            label = tr(LABELS.get(key, key))
            if key in CHOICES:
                widget = QComboBox()
                for option, text in CHOICES[key].items():
                    widget.addItem(tr(text), option)
                widget.setCurrentIndex(list(CHOICES[key]).index(value))
                getter = widget.currentData
            elif isinstance(value, bool):
                widget = QCheckBox()
                widget.setChecked(value)
                getter = widget.isChecked
            elif isinstance(value, (int, float)):
                widget = QDoubleSpinBox() if key in DECIMALS or type(value) is float else QSpinBox()
                if isinstance(widget, QDoubleSpinBox):
                    widget.setDecimals(4)
                widget.setRange(-2147483647, 2147483647)
                widget.setValue(value)
                getter = widget.value
            else:
                edit = QLineEdit(json.dumps(value, ensure_ascii=False) if isinstance(value, (dict,list)) else str(value or ''))
                widget = edit
                if isinstance(value, (dict,list)):
                    getter = lambda e=edit: json.loads(e.text())
                elif key == 'normalize_lufs':
                    getter = lambda e=edit: float(e.text().replace(',', '.')) if e.text().strip() else None
                else:
                    getter = edit.text
                if key in ('path','image','font','logo'):
                    widget = QWidget()
                    row = QHBoxLayout(widget)
                    row.setContentsMargins(0,0,0,0)
                    row.addWidget(edit)
                    choose = QPushButton(tr('Escolher'))
                    choose.clicked.connect(lambda checked=False, e=edit: self.file(e))
                    row.addWidget(choose)
            self.inputs[key] = getter
            form.addRow(label, widget)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(tr('Cancelar'))
        buttons.accepted.connect(self.collect)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def file(self, entry):
        path, _ = QFileDialog.getOpenFileName(self, tr('Escolher recurso'), entry.text())
        if path:
            entry.setText(path)

    def collect(self):
        try:
            self.values = {key:getter() for key, getter in self.inputs.items()}
        except (ValueError, TypeError) as error:
            QMessageBox.warning(self, tr('Campo inválido'), str(error))
            return
        self.accept()


class Signals(QObject):
    result = Signal(object)
    error = Signal(str)
    progress = Signal(float, str)
    finished = Signal()


class Task(QRunnable):
    def __init__(self, function):
        super().__init__()
        self.function = function
        self.signals = Signals()
        self.cancel = Event()

    def run(self):
        try:
            result = self.function(self.cancel, self.signals.progress.emit)
            self.signals.result.emit(result)
        except Cancelled:
            self.signals.error.emit(tr('Operação cancelada.'))
        except Exception as error:
            self.signals.error.emit(str(error) or type(error).__name__)
        finally:
            self.signals.finished.emit()


class Plots(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(240)
        self.samples = None
        self.rate = 48000
        self.mode = 'wave'
        self.heat = None

    def set_audio(self, samples, rate):
        self.samples, self.rate = samples, rate
        if len(samples) >= 512:
            images = []
            for channel in samples.T:
                _, _, s = signal.stft(channel, rate, nperseg=512, noverlap=384)
                values = np.clip((20*np.log10(np.maximum(abs(s[:170]),1e-6))+85)/85, 0, 1)[::-1]
                images.append(np.uint8(np.stack([values**2*100, values*225, values*255], axis=-1)))
            rgb = np.ascontiguousarray(np.concatenate(images, axis=0))
            self.heat = QImage(rgb.data, rgb.shape[1], rgb.shape[0], rgb.strides[0], QImage.Format.Format_RGB888).copy()
        else:
            self.heat = None
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor('#131B2B'))
        if self.samples is None:
            painter.setPen(QColor('#94A3B8'))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, tr('Gere uma prévia para analisar o sinal'))
            return
        if self.mode == 'heat' and self.heat:
            painter.drawImage(self.rect().adjusted(10, 10, -10, -10), self.heat)
            return
        w, h = self.width(), self.height()
        samples = self.samples
        if self.mode == 'fft':
            hz, power = spectrum(samples, self.rate)
            samples = np.clip((20*np.log10(np.maximum(power[hz <= 4000],1e-7))+90)/90,0,1)
        for index, color in enumerate(('#22D3EE','#818CF8')):
            plot = samples[:,index]
            take = np.linspace(0,len(plot)-1,min(w*2,len(plot))).astype(int)
            y = ((index+.5)*h/2-plot[take]*h*.22 if self.mode == 'wave'
                 else (index+1)*h/2-plot[take]*h*.46)
            points = [QPointF(x, float(v)) for x,v in zip(np.linspace(8,w-8,len(y)),y)]
            painter.setPen(QPen(QColor(color),1.25))
            painter.drawPolyline(QPolygonF(points))


class Studio(QMainWindow):
    def __init__(self, root):
        super().__init__()
        self.root = root
        self.db = Database(root/'studio.sqlite')
        self.db.recover()
        self.project = Project()
        self.path = None
        self.dirty = False
        self.task = None
        self.job_id = None
        self.temporary = TemporaryDirectory(prefix='frequency-preview-')
        self.thumbnail_settings = {}
        self.setWindowTitle('Frequency Studio 2.0')
        self.resize(1200, 800)
        self.setMinimumSize(760, 560)
        self.player = QMediaPlayer(self)
        self.audio_output = QAudioOutput(self)
        self.audio_output.setVolume(.18)
        self.player.setAudioOutput(self.audio_output)
        container = QWidget()
        self.setCentralWidget(container)
        column = QVBoxLayout(container)
        row = QHBoxLayout()
        column.addLayout(row, 1)
        sidebar = QFrame(objectName='sidebar')
        sidebar.setFixedWidth(218)
        menu = QVBoxLayout(sidebar)
        menu.setContentsMargins(10,16,10,10)
        menu.addWidget(QLabel('Frequency Studio', objectName='brand'))
        self.nav = QListWidget()
        menu.addWidget(self.nav)
        row.addWidget(sidebar)
        self.stack = QStackedWidget()
        row.addWidget(self.stack,1)
        self.status = QLabel(tr('Pronto'), objectName='muted')
        self.progress = QProgressBar()
        self.progress.setRange(0,1000)
        self.progress.setMaximumWidth(220)
        bottom = QHBoxLayout()
        bottom.addWidget(self.status, 1)
        bottom.addWidget(self.progress)
        self.cancel_button = self.button(bottom, 'Cancelar tarefa', self.cancel_current)
        self.cancel_button.setEnabled(False)
        column.addLayout(bottom)
        self.build_dashboard(self.page('Painel inicial'))
        self.build_projects(self.page('Projetos'))
        self.build_audio(self.page('Estúdio de áudio'))
        self.build_frequency(self.page('Biblioteca de frequências'))
        self.build_visual(self.page('Estúdio visual'))
        self.build_thumbnail(self.page('Estúdio de miniaturas'))
        self.build_assets(self.page('Biblioteca de recursos'))
        self.build_seo(self.page('Estúdio de SEO'))
        self.build_queue(self.page('Fila de renderização'))
        self.build_quality(self.page('Controle de qualidade'))
        self.build_settings(self.page('Configurações'))
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.nav.setCurrentRow(0)
        self.timer = QTimer(self, interval=450)
        self.timer.timeout.connect(self.poll_queue)
        self.timer.start()
        self.refresh()
        QTimer.singleShot(0, self.visual_preview)

    def page(self, name):
        self.nav.addItem(tr(name))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget(objectName='page')
        scroll.setWidget(body)
        self.stack.addWidget(scroll)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(24,18,24,24)
        layout.setSpacing(12)
        layout.addWidget(QLabel(tr(name), objectName='title'))
        return layout

    def button(self, layout, label, action, primary=False):
        button = QPushButton(tr(label))
        if primary:
            button.setObjectName('primary')
        button.clicked.connect(lambda: self.guard(action))
        layout.addWidget(button)
        return button

    def buttons(self, layout, *buttons):
        row = QHBoxLayout()
        for label, action in buttons:
            self.button(row, label, action)
        row.addStretch()
        layout.addLayout(row)

    def guard(self, action):
        try:
            action()
        except Exception as error:
            self.error(str(error) or type(error).__name__)

    def error(self, error):
        self.status.setText(error)
        QMessageBox.warning(self, tr('Frequency Studio'), error)

    def run(self, function, success, failure=None):
        if self.task is not None:
            self.status.setText(tr('Aguarde a tarefa atual ou cancele para continuar.'))
            return False
        task = Task(function)
        self.task = task
        self.success_handler = success
        self.failure_handler = failure or self.error
        task.signals.result.connect(self.deliver_result)
        task.signals.error.connect(self.deliver_error)
        task.signals.progress.connect(self.show_progress)
        task.signals.finished.connect(self.task_finished)
        self.progress.setValue(0)
        self.status.setText(tr('Processando…'))
        self.cancel_button.setEnabled(True)
        QThreadPool.globalInstance().start(task)
        return True

    @Slot(object)
    def deliver_result(self, result):
        self.guard(lambda: self.success_handler(result))

    @Slot(str)
    def deliver_error(self, error):
        self.failure_handler(error)

    @Slot(float, str)
    def show_progress(self, value, status):
        self.progress.setValue(round(value*1000))
        self.status.setText(status)

    @Slot()
    def task_finished(self):
        self.task = None
        self.job_id = None
        self.cancel_button.setEnabled(False)

    def cancel_current(self):
        if self.task:
            self.task.cancel.set()
            self.status.setText(tr('Cancelando…'))

    def form(self, title, values):
        dialog = Form(self, title, values)
        return dialog.values if dialog.exec() else None

    def snapshot(self):
        self.project.validate()
        return Project.from_data(self.project.data())

    def changed(self):
        self.project.modified = now()
        self.dirty = True
        self.refresh()

    def confirm_discard(self):
        return not self.dirty or QMessageBox.question(self, tr('Projeto modificado'),
                   tr('Descartar as alterações sem salvar?')) == QMessageBox.StandardButton.Yes

    def set_project(self, project, path=None):
        self.project, self.path, self.dirty = project, path, False
        self.thumbnail_settings = dict(project.metadata.get('thumbnail', {}))
        self.meta.clear()
        self.refresh()

    def build_dashboard(self, layout):
        self.summary = QLabel(objectName='muted')
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        self.hero = self.image_box(layout, 260)
        self.buttons(layout, ('Prévia visual', self.visual_preview), ('Renderização rápida · 30 s', lambda: self.enqueue(quick=True)),
                     ('Abrir fila', lambda: self.nav.setCurrentRow(8)))
        layout.addStretch()

    def build_projects(self, layout):
        self.project_info = QLabel(objectName='muted')
        layout.addWidget(self.project_info)
        self.buttons(layout, ('Novo projeto', self.new_project), ('Abrir / importar JSON', self.open_project),
                     ('Salvar', self.save_project), ('Salvar como', lambda: self.save_project(True)))
        self.buttons(layout, ('Duplicar', self.duplicate), ('Renomear', self.rename), ('Excluir arquivo', self.delete_project),
                     ('Exportar com recursos', self.portable))
        self.buttons(layout, ('Demonstração · 3 h', lambda: self.demo(False)), ('Preset · 30 s', lambda: self.demo(True)),
                     ('Editar projeto', self.edit_project), ('Duração predefinida', self.duration_preset))
        layout.addStretch()

    def new_project(self):
        if self.confirm_discard():
            self.set_project(Project(name=tr('Novo projeto'), seconds=30, tracks=[Track()]))

    def demo(self, quick):
        if self.confirm_discard():
            project = Project()
            if quick:
                project.seconds, project.width, project.height, project.fps = 30, 1280, 720, 2
                project.visuals[0].zoom = 0
            self.set_project(project)

    def open_project(self):
        if not self.confirm_discard():
            return
        path,_ = QFileDialog.getOpenFileName(self,tr('Abrir projeto'),str(self.root),'JSON (*.json)')
        if path:
            self.set_project(load(path), Path(path))

    def save_project(self, new=False):
        path = self.path
        if path is None or new:
            path,_ = QFileDialog.getSaveFileName(self,tr('Salvar projeto'),str(self.root/'projeto.json'),'JSON (*.json)')
        if path:
            path = Path(path).with_suffix('.json')
            save(self.project, path)
            self.path, self.dirty = path, False
            self.refresh()
            self.status.setText(str(path))

    def duplicate(self):
        p = self.snapshot()
        p.id, p.created, p.history = str(uuid4()), now(), []
        p.name += tr(' · cópia')
        self.set_project(p)
        self.changed()

    def rename(self):
        name, ok = QInputDialog.getText(self,tr('Renomear projeto'),tr('Nome'),text=self.project.name)
        if ok and name.strip():
            self.project.name = name.strip()
            self.changed()

    def delete_project(self):
        if self.path and QMessageBox.question(self,tr('Excluir projeto'),str(self.path)) == QMessageBox.StandardButton.Yes:
            self.path.unlink()
            self.set_project(Project())

    def portable(self):
        target,_ = QFileDialog.getSaveFileName(self,tr('Pasta nova para projeto portátil'),str(self.root/'projeto-portatil'))
        if not target:
            return
        from .publishing import portable_project
        snapshot = self.snapshot()
        self.run(lambda cancel, report: portable_project(snapshot, Path(target), cancel),
                 lambda path: self.status.setText(str(path)))

    def duration_preset(self):
        choices = {'30 min':30, '1 h':60, '2 h':120, '3 h':180, '4 h':240, '6 h':360,
                   '8 h':480, '10 h':600, '12 h':720}
        value, ok = QInputDialog.getItem(self,tr('Duração'),tr('Escolha um preset'),list(choices),editable=False)
        if ok:
            self.project.seconds = choices[value]*60
            self.changed()

    def edit_project(self):
        keys = ('name','category','seconds','width','height','fps','rate','codec','encoder','crf','bitrate','segment',
                'headroom','true_peak','normalize_lufs','master_eq_frequency','master_eq_gain','tuning')
        values = {key:getattr(self.project,key) for key in keys}
        if values['normalize_lufs'] is not None:
            values['normalize_lufs'] = str(values['normalize_lufs'])
        changes = self.form('Editar projeto', values)
        if changes:
            candidate = replace(self.project, **changes)
            candidate.validate()
            self.project = candidate
            self.changed()

    def build_audio(self, layout):
        self.tracks = QListWidget()
        self.tracks.itemDoubleClicked.connect(lambda: self.track_action('edit'))
        layout.addWidget(self.tracks)
        self.buttons(layout, ('Adicionar pista', lambda: self.track_action('add')),
                     ('Editar', lambda: self.track_action('edit')), ('Duplicar', lambda: self.track_action('duplicate')),
                     ('Remover', lambda: self.track_action('remove')), ('Master e formato', self.edit_project))
        self.buttons(layout, ('Gerar e ouvir prévia', self.audio_preview), ('Reproduzir', self.player.play),
                     ('Pausar', self.player.pause), ('Parar', self.player.stop), ('Exportar áudio', self.audio_export))
        volume = QSlider(Qt.Orientation.Horizontal)
        volume.setRange(0,100)
        volume.setValue(18)
        volume.valueChanged.connect(lambda value: self.audio_output.setVolume(value/100))
        layout.addWidget(QLabel(tr('Volume da prévia')))
        layout.addWidget(volume)
        self.meter = QLabel('E —    D —', objectName='muted')
        layout.addWidget(self.meter)
        self.plots = Plots()
        layout.addWidget(self.plots)
        self.buttons(layout, ('Forma de onda',lambda:self.plot('wave')), ('FFT (0–4 kHz)',lambda:self.plot('fft')),
                     ('Espectrograma E / D',lambda:self.plot('heat')))

    def plot(self, mode):
        self.plots.mode = mode
        self.plots.update()

    def track_action(self, action):
        i = self.tracks.currentRow()
        if action != 'add' and i < 0:
            return
        if action == 'remove':
            self.project.tracks.pop(i)
        elif action == 'duplicate':
            self.project.tracks.insert(i+1, Track(**asdict(self.project.tracks[i])))
        else:
            track = Track() if action == 'add' else self.project.tracks[i]
            values = self.form('Pista de áudio', asdict(track))
            if values is None:
                return
            track = Track(**values)
            track.validate(self.project.rate)
            if action == 'add':
                self.project.tracks.append(track)
            else:
                self.project.tracks[i] = track
            self.record_used(track.path, 'Áudio importado')
        self.changed()

    def audio_preview(self):
        snapshot = self.snapshot()
        self.player.stop()
        folder = Path(self.temporary.name)/str(uuid4())
        folder.mkdir()
        def work(cancel, report):
            samples = np.concatenate(list(stream(snapshot, folder, cancel, frames=round(5*snapshot.rate))))
            edge = min(len(samples)//2, round(snapshot.rate*.05))
            if edge:
                samples[:edge] *= np.linspace(0,1,edge)[:,None]
                samples[-edge:] *= np.linspace(1,0,edge)[:,None]
            path = folder/'preview.wav'
            normalized = samples * min(1., .5/max(1e-8, float(np.max(np.abs(samples)))))
            with wave.open(str(path),'wb') as audio:
                audio.setparams((2,2,snapshot.rate,0,'NONE','not compressed'))
                audio.writeframes(np.round(normalized*32767).astype('<i2').tobytes())
            for temp in folder.glob('input-*.f32'):
                temp.unlink()
            return samples, path
        self.run(work, lambda result: self.play_preview(result,snapshot.rate))

    def play_preview(self, result, rate):
        samples,path = result
        self.plots.set_audio(samples,rate)
        peak = np.max(np.abs(samples),axis=0)
        self.meter.setText('   '.join(f'{ch}  {20*np.log10(max(x,1e-9)):.1f} dBFS' for ch,x in zip('ED',peak)))
        self.player.setVideoOutput(None)
        self.player.setSource(QUrl.fromLocalFile(str(path)))
        self.player.play()
        self.status.setText(tr('Prévia de áudio'))

    def audio_export(self):
        snapshot = self.snapshot()
        path,selected = QFileDialog.getSaveFileName(self,tr('Exportar áudio'),str(self.root/'audio.wav'),
                                                     'WAV (*.wav);;FLAC (*.flac);;AAC (*.m4a *.aac)')
        if path:
            extension = '.flac' if selected.startswith('FLAC') else '.m4a' if selected.startswith('AAC') else '.wav'
            target = Path(path)
            if not target.suffix:
                target = target.with_suffix(extension)
            def work(cancel, report):
                with TemporaryDirectory(dir=self.root) as folder:
                    return export_audio(snapshot, target, Path(folder), cancel)
            self.run(work, lambda data: self.show_quality(data))

    def build_frequency(self, layout):
        self.presets = QListWidget()
        layout.addWidget(self.presets)
        layout.addWidget(QLabel(tr('Tom audível, diferença binaural e afinação A4 são parâmetros distintos.'), objectName='muted'))
        self.buttons(layout, ('Aplicar preset', self.apply_preset), ('Salvar pista como preset', self.save_preset),
                     ('Importar presets', self.import_presets), ('Exportar presets', self.export_presets))

    def apply_preset(self):
        item = self.presets.currentItem()
        if item:
            data = self.all_presets()[item.text()]
            if 'tuning' in data:
                self.project.tuning = data['tuning']
            else:
                track = Track(**data['track'])
                track.validate(self.project.rate)
                self.project.tracks.append(track)
            self.changed()

    def all_presets(self):
        return {**frequency_presets(), **self.project.presets}

    def save_preset(self):
        i = self.tracks.currentRow()
        if i >= 0:
            key, ok = QInputDialog.getText(self,tr('Salvar preset'),tr('Nome'))
            if ok and key.strip():
                self.project.presets[key.strip()] = {'track':asdict(self.project.tracks[i])}
                self.changed()

    def import_presets(self):
        path,_ = QFileDialog.getOpenFileName(self,tr('Importar presets'),'','JSON (*.json)')
        if path:
            data = json.loads(Path(path).read_text(encoding='utf-8-sig'))
            for value in data.values():
                if 'track' in value:
                    Track(**value['track']).validate(self.project.rate)
                elif not 400 <= value.get('tuning', 0) <= 480:
                    raise ValueError(tr('Preset inválido.'))
            self.project.presets.update(data)
            self.changed()

    def export_presets(self):
        path,_ = QFileDialog.getSaveFileName(self,tr('Exportar presets'),'presets.json','JSON (*.json)')
        if path:
            write_json(path,self.project.presets)

    def image_box(self, layout, height):
        image = QLabel(tr('Prévia'), alignment=Qt.AlignmentFlag.AlignCenter)
        image.setMinimumHeight(height)
        image.setStyleSheet('background:#131B2B;border-radius:10px;')
        layout.addWidget(image)
        return image

    def build_visual(self, layout):
        self.layers = QListWidget()
        self.layers.setMaximumHeight(160)
        self.layers.itemDoubleClicked.connect(lambda: self.layer_action('edit'))
        layout.addWidget(self.layers)
        self.buttons(layout, ('Adicionar',lambda:self.layer_action('add')), ('Editar',lambda:self.layer_action('edit')),
                     ('Remover',lambda:self.layer_action('remove')), ('Subir',lambda:self.layer_action('up')),
                     ('Descer',lambda:self.layer_action('down')), ('Atualizar prévia',self.visual_preview))
        self.visual_image = self.image_box(layout,270)
        self.buttons(layout, ('Biblioteca de fundos', self.backgrounds), ('Identidade JSON',self.import_brand),
                     ('Gerar prompts PT / EN',self.make_prompts), ('Prévia em movimento',self.motion_preview))
        self.prompt_output = QPlainTextEdit(readOnly=True)
        layout.addWidget(self.prompt_output)
        self.buttons(layout, ('Gerar imagem via API configurada', self.generate_external))

    def generate_external(self):
        import os
        from .image_service import generate
        from .publishing import publish_file
        prompt = self.prompt_output.toPlainText().strip()
        if not prompt:
            raise ValueError(tr('Gere o prompt antes de chamar o serviço.'))
        options = self.form('Serviço externo de imagens', {'URL HTTPS':os.environ.get('FREQUENCY_STUDIO_IMAGE_API_URL',''),
                            'Modelo':os.environ.get('FREQUENCY_STUDIO_IMAGE_MODEL','')})
        if not options:
            return
        endpoint, model = options['URL HTTPS'].strip(), options['Modelo'].strip()
        if not endpoint or not model:
            raise ValueError(tr('Informe a URL completa e o modelo.'))
        if QMessageBox.question(self, tr('Enviar prompt'), tr(
                'Enviar o texto exibido ao serviço informado? A conta do serviço pode ter cobrança.')) != QMessageBox.StandardButton.Yes:
            return
        path, _ = QFileDialog.getSaveFileName(self,tr('Salvar imagem gerada'),'imagem-gerada.png','PNG (*.png)')
        if not path:
            return
        destination = Path(path).with_suffix('.png')
        if destination.exists():
            raise FileExistsError(destination)
        def work(cancel, report):
            image = generate(prompt,endpoint,model,cancel)
            with TemporaryDirectory() as folder:
                file = Path(folder)/'generated.png'
                image.save(file)
                publish_file(file,destination,cancel)
            record = asset(destination,{'origin':'Serviço externo de IA', 'url':endpoint, 'ai':True,
                                        'notes':f'Modelo: {model}. Revise os termos de uso do provedor.'})
            self.db.register(record)
            return record
        def finish(record):
            self.project.visuals.append(Visual('image',record['path']))
            self.add_record(record)
        self.run(work,finish)

    def layer_action(self, action):
        i = self.layers.currentRow()
        if action != 'add' and i < 0:
            return
        layers = self.project.visuals
        if action == 'remove':
            layers.pop(i)
        elif action in ('up','down'):
            j = i + (-1 if action == 'up' else 1)
            if 0 <= j < len(layers):
                layers[i], layers[j] = layers[j], layers[i]
                i = j
        else:
            values = self.form('Camada visual',asdict(Visual() if action == 'add' else layers[i]))
            if values is None:
                return
            layer = Visual(**values)
            new = [*layers,layer] if action == 'add' else [*layers[:i],layer,*layers[i+1:]]
            replace(self.project, visuals=new).validate()
            self.project.visuals = new
            self.record_used(layer.path, 'Recurso visual')
        self.changed()
        self.layers.setCurrentRow(i)

    def visual_preview(self):
        project = self.snapshot()
        width = 620
        height = max(80,min(500,round(width*project.height/project.width)))
        self.run(lambda cancel, report: preview(project,(width,height),time=12,cancel=cancel), self.display_visual)

    def motion_preview(self):
        p = self.snapshot()
        ratio = p.height/p.width
        p.width, p.height = 640, max(16,round(640*ratio/2)*2)
        p.height = min(p.height, 1024)
        p.seconds, p.fps, p.encoder = min(p.seconds, 5), 24, 'cpu'
        folder = Path(self.temporary.name)/str(uuid4())
        destination = folder/'preview.mp4'
        def work(cancel, report):
            render(p,destination,folder/'cache',cancel=cancel,report=report)
            return destination
        def play(path):
            self.nav.setCurrentRow(8)
            self.player.setVideoOutput(self.video)
            self.player.setSource(QUrl.fromLocalFile(str(path)))
            self.player.play()
        self.run(work, play)

    def display_visual(self, image):
        pixmap = self.pixmap(image)
        self.hero.setPixmap(pixmap)
        self.visual_image.setPixmap(pixmap)
        self.status.setText(tr('Prévia visual atualizada'))

    def pixmap(self, image):
        rgb = image.convert('RGB')
        return QPixmap.fromImage(QImage(rgb.tobytes(),rgb.width,rgb.height,rgb.width*3,QImage.Format.Format_RGB888).copy())

    def backgrounds(self):
        path,_ = QFileDialog.getOpenFileName(self,tr('Importar um fundo da biblioteca'),
                                             str(RESOURCES/'backgrounds'), 'Imagens (*.png *.jpg *.webp *.jpeg)')
        if path:
            self.project.visuals.append(Visual('image', path))
            self.record_used(path, 'Biblioteca de fundos')
            self.changed()

    def import_brand(self):
        path,_ = QFileDialog.getOpenFileName(self,tr('Abrir identidade visual'),'','JSON (*.json)')
        if path:
            from .publishing import import_branding
            project = self.snapshot()
            self.run(lambda cancel, report: import_branding(project, Path(path), self.db, cancel),
                     lambda result: self.apply_brand(result))

    def apply_brand(self, project):
        previous_path = self.path
        self.set_project(project, previous_path)
        self.changed()

    def make_prompts(self):
        values = self.form('Prompts para imagens', {'style':'cinematic / cinematográfico','environment':'',
                           'lighting':'soft gold / dourada suave','composition':'wide landscape / paisagem ampla',
                           'perspective':'eye-level / altura dos olhos','symbols':'mist / névoa',
                           'resolution':f'{self.project.width} × {self.project.height}'})
        if values:
            output = prompts(self.project, **values)
            self.prompt_output.setPlainText(output['pt']+'\n\n'+output['en'])

    def build_thumbnail(self, layout):
        self.thumb = self.image_box(layout,290)
        self.buttons(layout, ('Editar composição', self.edit_thumbnail), ('Atualizar prévia',self.thumb_preview),
                     ('Template editorial', self.thumb_template), ('Exportar PNG / JPG',self.thumb_export))
        layout.addStretch()

    def thumb_template(self):
        category, ok = QInputDialog.getItem(self,tr('Template de thumbnail'),tr('Categoria'),list(CATEGORIES),editable=False)
        if ok:
            anchors = ((.08,.61),(.08,.53),(.09,.58),(.52,.53),(.08,.58),(.1,.15))
            x,y = anchors[CATEGORIES.index(category)]
            self.thumbnail_settings = {**self.thumb_settings(),'text':category,'x':x,'y':y}
            self.project.metadata['thumbnail'] = self.thumbnail_settings
            self.changed()
            self.thumb_preview()

    def thumb_settings(self):
        _, terms = describe(self.project)
        tone = terms[0].replace(' binaural','') if terms else ''
        return {'frequency':tone,'text':self.project.name,'image':'','font':'','logo':'',
                'x':.075,'y':.59, **self.thumbnail_settings}

    def edit_thumbnail(self):
        values = self.form('Thumbnail', self.thumb_settings())
        if values:
            if not 0 <= values['x'] <= .95 or not 0 <= values['y'] <= .9:
                raise ValueError(tr('Posição fora do quadro.'))
            for key in ('image','font','logo'):
                self.record_used(values[key], 'Thumbnail')
            self.thumbnail_settings = values
            self.project.metadata['thumbnail'] = values
            self.changed()
            self.thumb_preview()

    def thumb_preview(self):
        project, values = self.snapshot(), self.thumb_settings()
        self.run(lambda cancel, report: thumbnail(project,(480,270),values,cancel),
                 lambda image: (self.thumb.setPixmap(self.pixmap(image)), self.status.setText(tr('Thumbnail atualizada'))))

    def thumb_export(self):
        size,ok = QInputDialog.getItem(self,tr('Resolução da thumbnail'),tr('Escolha uma resolução'),
                                      ['1280 × 720','1920 × 1080','3840 × 2160'],editable=False)
        if not ok:
            return
        path,selected = QFileDialog.getSaveFileName(self,tr('Exportar thumbnail'),'thumbnail.png','PNG (*.png);;JPEG (*.jpg)')
        if path:
            project, values = self.snapshot(), self.thumb_settings()
            target = Path(path)
            if not target.suffix:
                target = target.with_suffix('.jpg' if selected.startswith('JPEG') else '.png')
            def work(cancel, report):
                from .publishing import publish_file
                with TemporaryDirectory() as folder:
                    source = Path(folder)/target.name
                    thumbnail(project,tuple(map(int,size.split(' × '))),values,cancel).save(source,quality=94)
                    publish_file(source,target,cancel)
                return target
            self.run(work,lambda target:self.status.setText(str(target)))

    def build_assets(self, layout):
        self.assets = QListWidget()
        layout.addWidget(self.assets)
        self.buttons(layout, ('Registrar arquivo', self.register_asset), ('Editar licença',lambda:self.register_asset(True)),
                     ('Vincular ao projeto', self.link_asset))

    def record_used(self, path, origin):
        if not path:
            return
        source = str(Path(path).resolve())
        if any(item.get('path') == source for item in self.project.assets):
            return
        # Hashing long assets is deferred to the worker when registering licenses.
        self.project.assets.append({'name':Path(source).name,'origin':origin,'path':source})
        self.refresh()

    def register_asset(self, edit=False):
        i = self.assets.currentRow()
        records = self.db.assets()
        current = records[i] if edit and 0 <= i < len(records) else None
        if edit and current is None:
            return
        path = current['path'] if current else QFileDialog.getOpenFileName(self,tr('Registrar recurso'))[0]
        if path:
            detail = {key:(current or {}).get(key, default) for key,default in {
                'name':Path(path).name,'author':'','origin':'','url':'','license':'','obtained':now(),
                'commercial':None,'modification':None,'attribution':'','ai':False,'notes':''}.items()}
            values = self.form('Licença do recurso', detail)
            if values:
                def register(cancel, report):
                    record = asset(path, values)
                    self.db.register(record)
                    return record
                self.run(register,self.add_record)

    def add_record(self, record):
        self.project.assets = [r for r in self.project.assets if r.get('path') != record['path']] + [record]
        self.changed()
        self.status.setText(tr('Recurso registrado')+' · '+record['sha256'][:12])

    def link_asset(self):
        records = self.db.assets()
        i = self.assets.currentRow()
        if 0 <= i < len(records):
            self.add_record(records[i])

    def build_seo(self, layout):
        self.language = QComboBox()
        self.language.addItems(['Português brasileiro','English'])
        layout.addWidget(self.language)
        self.meta = QPlainTextEdit()
        layout.addWidget(self.meta)
        self.buttons(layout, ('Gerar metadados', self.generate_seo), ('Salvar revisão humana',self.review_seo))

    def generate_seo(self):
        english = self.language.currentIndex() == 1
        data = self.project.metadata.get('reviewed', {}).get('en' if english else 'pt') or seo(self.project,english)
        self.meta.setPlainText(json.dumps(data,ensure_ascii=False,indent=2))

    def review_seo(self):
        generated = seo(self.project,self.language.currentIndex()==1)
        value = json.loads(self.meta.toPlainText())
        if set(value) != set(generated) or any(not isinstance(v,str) for v in value.values()):
            raise ValueError(tr('Mantenha os campos JSON e edite apenas seus valores de texto.'))
        language = 'en' if self.language.currentIndex() else 'pt'
        self.project.metadata.setdefault('reviewed',{})[language] = value
        self.changed()
        self.status.setText(tr('Revisão salva no projeto'))

    def build_queue(self, layout):
        self.jobs = QListWidget()
        layout.addWidget(self.jobs)
        self.jobs.itemDoubleClicked.connect(lambda: self.job_details())
        self.buttons(layout, ('Adicionar MP4',self.enqueue), ('Pacote de publicação',lambda:self.enqueue(package=True)),
                     ('Lote de projetos',self.enqueue_batch), ('Retomar',self.retry_job), ('Cancelar selecionado',self.cancel_job))
        self.buttons(layout, ('Detalhes',self.job_details), ('Abrir saída',self.open_job), ('Reproduzir vídeo',self.play_job))
        self.video = QVideoWidget()
        self.video.setMinimumHeight(170)
        layout.addWidget(self.video)

    def enqueue(self, quick=False, package=False):
        p = self.snapshot()
        options = {}
        if quick:
            p.seconds = min(30,p.seconds)
            p.width,p.height,p.fps = 1280,720,2
        if package:
            options = self.form('Conteúdo do pacote',{'video':True,'thumbnail':True,'wav':False,
                                                       'metadata':True,'english':False})
            if options is None:
                return
            options.update(package=True,thumbnail_settings=self.thumb_settings())
        path,_ = QFileDialog.getSaveFileName(self,tr('Destino da renderização'),str(self.root/
                        ('publicacao' if package else 'teste-30s.mp4' if quick else 'video.mp4')),
                        '' if package else 'MP4 (*.mp4)')
        if path:
            target = Path(path) if package else Path(path).with_suffix('.mp4')
            if target.exists():
                raise FileExistsError(tr('Escolha um destino que ainda não existe.'))
            self.db.enqueue(p,target,options)
            self.nav.setCurrentRow(8)
            self.refresh_jobs()

    def enqueue_batch(self):
        paths,_ = QFileDialog.getOpenFileNames(self,tr('Projetos para renderizar'),'','JSON (*.json)')
        if not paths:
            return
        folder = QFileDialog.getExistingDirectory(self,tr('Pasta de saída'))
        if folder:
            pending = [(load(path),Path(folder)/(Path(path).stem+'.mp4')) for path in paths]
            for project, target in pending:
                project.validate()
                if target.exists():
                    raise FileExistsError(target)
            for project, target in pending:
                self.db.enqueue(project,target,{})
            self.refresh_jobs()

    def selected_job(self):
        item = self.jobs.currentItem()
        if item:
            return next((job for job in self.db.jobs() if job['id']==item.data(Qt.ItemDataRole.UserRole)),None)
        return None

    def refresh_jobs(self):
        i = self.jobs.currentRow()
        self.jobs.clear()
        for job in self.db.jobs():
            self.jobs.addItem(f'{job["status"]}   ·   {job["name"]}   ·   {Path(job["output"]).name}')
            self.jobs.item(self.jobs.count()-1).setData(Qt.ItemDataRole.UserRole,job['id'])
        self.jobs.setCurrentRow(i)

    def poll_queue(self):
        if self.task is not None:
            return
        job = self.db.claim()
        if not job:
            return
        self.job_id = job['id']
        self.refresh_jobs()
        self.run(lambda cancel, report: render(Project.from_data(json.loads(job['project'])),job['output'],
                    self.root/'cache'/job['id'],options=json.loads(job['options']),cancel=cancel,report=report),
                 lambda quality: self.complete_job(job,quality),lambda error:self.fail_job(job,error))

    def complete_job(self, job, quality):
        self.db.finish(job['id'],'Concluído',json.dumps(quality))
        self.refresh_jobs()
        self.show_quality(quality)
        if json.loads(job['project'])['id'] == self.project.id:
            self.project.history.append({'output':job['output'],'created':now(),'encoder':quality['encoder']})
            self.changed()

    def fail_job(self, job, error):
        self.db.finish(job['id'],'Cancelado' if self.task and self.task.cancel.is_set() else 'Falhou',error)
        self.refresh_jobs()
        self.status.setText(error)

    def retry_job(self):
        job = self.selected_job()
        if job:
            self.db.retry(job['id'])
            self.refresh_jobs()

    def cancel_job(self):
        job = self.selected_job()
        if job and job['id'] == self.job_id:
            self.cancel_current()
        elif job and job['status'] == 'Na fila':
            self.db.finish(job['id'],'Cancelado')
            self.refresh_jobs()

    def job_details(self):
        job = self.selected_job()
        if job:
            QMessageBox.information(self,tr('Trabalho de renderização'),
                f'{job["status"]}\n{job["output"]}\n\n{job["message"]}\n\n{self.root/"cache"/job["id"]/"render.log"}')

    def open_job(self):
        job = self.selected_job()
        if job:
            path = Path(job['output'])
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path if path.is_dir() else path.parent)))

    def play_job(self):
        job = self.selected_job()
        if job and job['status'] == 'Concluído':
            path = Path(job['output'])
            if path.is_dir():
                path /= 'video.mp4'
            if not path.is_file():
                raise FileNotFoundError(path)
            self.player.setVideoOutput(self.video)
            self.player.setSource(QUrl.fromLocalFile(str(path)))
            self.player.play()

    def build_quality(self, layout):
        self.quality = QPlainTextEdit(readOnly=True)
        layout.addWidget(self.quality)
        self.buttons(layout, ('Carregar relatório JSON',self.load_quality), ('Analisar mídia',self.analyze_file))

    def show_quality(self, data):
        self.quality.setPlainText(json.dumps(data,ensure_ascii=False,indent=2))
        self.status.setText(tr('Relatório disponível em Controle de qualidade'))

    def load_quality(self):
        path,_ = QFileDialog.getOpenFileName(self,tr('Carregar relatório'),'','JSON (*.json)')
        if path:
            self.show_quality(json.loads(Path(path).read_text(encoding='utf-8-sig')))

    def analyze_file(self):
        path,_ = QFileDialog.getOpenFileName(self,tr('Selecionar áudio ou vídeo'))
        if path:
            from .audio import analyze
            from .media import ffmpeg
            def work(cancel, report):
                with TemporaryDirectory(dir=self.root) as folder:
                    raw = Path(folder)/'audio.f32le'
                    ffmpeg('-v','error','-i',path,'-map','0:a:0','-ar',48000,'-ac',2,'-f','f32le',raw,cancel=cancel)
                    return analyze([raw],48000,cancel)
            self.run(work,self.show_quality)

    def build_settings(self, layout):
        self.settings_text = QLabel(str(self.root),objectName='muted',wordWrap=True)
        layout.addWidget(self.settings_text)
        self.buttons(layout, ('Formato e master',self.edit_project), ('Perfil de saída',self.set_profile),
                     ('Testar encoders',self.test_encoders), ('Abrir diretório de dados',lambda:QDesktopServices.openUrl(
                         QUrl.fromLocalFile(str(self.root)))))
        layout.addStretch()

    def set_profile(self):
        labels = ['720p · Econômico','1080p · Padrão','1440p · Alta qualidade','4K · Alta qualidade']
        value,ok = QInputDialog.getItem(self,tr('Perfil de saída'),tr('Perfil'),labels,editable=False)
        if ok:
            p = self.project
            p.width,p.height = RESOLUTIONS[value.split()[0]]
            p.crf = [26,22,20,19][labels.index(value)]
            p.fps = 2 if value == labels[0] else 30
            self.changed()

    def test_encoders(self):
        names = profiles(self.project.codec)
        self.run(lambda cancel, report: {name:encoder_available(name) for name in names if not cancel.is_set()},
                 lambda data:self.settings_text.setText('\n'.join(f'{k} · {tr("Disponível") if v else tr("Indisponível")}'
                                                               for k,v in data.items())))

    def refresh(self):
        p = self.project
        budget = estimate(p)
        self.summary.setText(f'{p.name}\n{p.seconds/60:g} min   ·   {p.width} × {p.height}   ·   {p.fps} FPS   ·   {p.rate/1000:g} kHz\n'
                             f'{len(p.active_tracks())} pistas audíveis   ·   cache estimado {budget["workspace_estimate"]/1024**3:.2f} GiB')
        self.project_info.setText(f'{p.name}{" *" if self.dirty else ""}\n{self.path or tr("Projeto em memória")}\n{p.modified}')
        for widget, values in ((self.tracks,[self.track_label(t) for t in p.tracks]),
                                (self.layers,[f'{tr(VISUAL_NAMES[l.kind])}   ·   {l.opacity:.0%}   {Path(l.path).name}' for l in p.visuals]),
                                (self.presets,list(self.all_presets())),
                                (self.assets,[f'{r["name"]}   ·   {r.get("license") or tr("Licença pendente")}'
                                              for r in self.db.assets()])):
            current = widget.currentRow()
            widget.clear()
            widget.addItems(values)
            widget.setCurrentRow(current)
        self.refresh_jobs()

    def track_label(self, t):
        settings = f'{t.frequency:g} Hz'
        if t.source == 'binaural':
            l,r = t.carriers()
            settings = f'E {l:g} / D {r:g} Hz   ·   centro {(l+r)/2:g} Hz   ·   Δ {abs(r-l):g} Hz'
        elif t.source in ('file','rain','pink','brown','white'):
            settings = Path(t.path).name
        state = tr('Mudo') if t.mute else 'Solo' if t.solo else ''
        return f'{t.name}   ·   {tr(SOURCE_NAMES[t.source])}   {settings}   ·   {t.gain:g} dB   {state}'

    def closeEvent(self, event):
        if self.task:
            self.status.setText(tr('Cancele a tarefa e aguarde antes de fechar.'))
            event.ignore()
        elif self.confirm_discard():
            self.player.stop()
            self.player.setSource(QUrl())
            self.temporary.cleanup()
            event.accept()
        else:
            event.ignore()


def main():
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    app.setStyleSheet(STYLE)
    root = user_data_path('FrequencyStudio', appauthor=False)
    root.mkdir(parents=True,exist_ok=True)
    lock = QLockFile(str(root/'studio.lock'))
    if not lock.tryLock(0):
        QMessageBox.warning(None,'Frequency Studio',tr('Já existe uma instância em execução.'))
        return
    window = Studio(root)
    window.show()
    sys.exit(app.exec())
