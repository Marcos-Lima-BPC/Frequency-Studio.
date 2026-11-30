import os
from threading import Event

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from studio.ui import Studio, STYLE


def test_desktop_modules_and_worker_preview(tmp_path):
    app = QApplication.instance() or QApplication([])
    app.setStyleSheet(STYLE)
    window = Studio(tmp_path)
    errors = []
    window.error = errors.append
    window.show()
    loop = QEventLoop()
    timed_out = Event()

    def preview():
        task = window.task
        if task:
            task.signals.finished.connect(loop.quit)
        else:
            loop.quit()

    def abort():
        timed_out.set()
        loop.quit()

    timer = QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(abort)
    timer.start(8000)
    QTimer.singleShot(0, preview)
    loop.exec()
    timer.stop()
    assert not timed_out.is_set()
    assert not errors
    assert window.stack.count() == 11
    assert not window.hero.pixmap().isNull()
    assert window.close()
