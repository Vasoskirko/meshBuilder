"""Non-blocking confirmation before replacing or closing unsaved user work."""
import hashlib,json
from PySide6.QtCore import QObject,QTimer,Qt
from PySide6.QtWidgets import QMessageBox
from meshbuilder.bundle.bundle_project import capture_project


class ProjectGuard(QObject):
    def __init__(self,owner):
        super().__init__(owner);self.owner=owner;self.dialog=None;self._bypass=False
        self._continuation=None;self._timer=QTimer(self);self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._resume)
        self.mark_clean()

    def signature(self):
        data=capture_project(self.owner).data
        # Tab, inspection target and drawing detail are navigation, not edits.
        view=data.pop('view');data['pending_geometry']=view['geometry_inputs']
        return hashlib.sha256(json.dumps(data,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()).hexdigest()

    def mark_clean(self):self._clean=self.signature()

    def has_changes(self):
        try:return self.signature()!=self._clean
        except ValueError:return True  # Invalid drafts must remain available to fix.

    def defer(self,operation,continuation):
        if self._bypass or not self.owner.isVisible():return False
        if self.dialog is not None:
            self.dialog.raise_();self.dialog.activateWindow();return True
        if not self.has_changes():return False
        box=QMessageBox(self.owner);box.setWindowTitle('Несохранённые изменения')
        box.setText(f'Сохранить изменения проекта перед {operation}?')
        box.setStandardButtons(QMessageBox.Save|QMessageBox.Discard|QMessageBox.Cancel)
        box.setDefaultButton(QMessageBox.Cancel);box.setEscapeButton(QMessageBox.Cancel)
        box.setWindowModality(Qt.WindowModal);self.dialog=box
        def finished(_):
            answer=box.standardButton(box.clickedButton())
            self.dialog=None;box.deleteLater()
            if answer==QMessageBox.Save and not self.owner.on_save_json():return
            if answer not in (QMessageBox.Save,QMessageBox.Discard):return
            self._continuation=continuation;self._timer.start(0)
        box.finished.connect(finished)
        box.open();return True

    def _resume(self):
        action=self._continuation;self._continuation=None
        self._bypass=True
        try:action()
        finally:self._bypass=False
