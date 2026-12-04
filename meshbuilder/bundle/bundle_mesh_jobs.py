"""Run interactive mesh work off the GUI thread with cooperative stage cancellation."""
import threading
import time
from PySide6.QtCore import QObject,QThread,Signal,Slot,Qt,QTimer
from PySide6.QtWidgets import QProgressDialog,QMessageBox

class MeshTaskCancelled(Exception):pass

class MeshWorker(QObject):
    progress=Signal(int,str)
    finished=Signal(object)
    def __init__(self,compute):
        super().__init__();self.compute=compute;self.cancelled=threading.Event()
        self._home_thread=QThread.currentThread()
    def report(self,value,text):
        if self.cancelled.is_set():raise MeshTaskCancelled()
        self.progress.emit(value,text)
    @Slot()
    def run(self):
        try:
            result=self.compute(self.report)
            self.report(98,'Подготовка отображения')
            outcome=(result,None)
        except Exception as exc:outcome=(None,exc)
        # Delete Python-backed QObjects on their creator (GUI) thread. Deleting
        # here can invert Qt's destruction lock against the Python GIL while
        # the GUI processes deferred widget deletion.
        self.moveToThread(self._home_thread)
        self.finished.emit(outcome)

class MeshJobController(QObject):
    """Real QObject receiver: mixin slots alone do not guarantee Qt affinity."""
    def __init__(self,owner):
        super().__init__(owner);self.owner=owner
        self.join_timer=QTimer(self);self.join_timer.setSingleShot(True);self.join_timer.setInterval(10)
        self.join_timer.timeout.connect(self.complete)
    @Slot(int,str)
    def progress(self,value,text):self.owner._mesh_job_progress(value,text)
    @Slot(object)
    def receive(self,outcome):self.owner._mesh_job_received(outcome)
    @Slot()
    def complete(self):
        owner=self.owner
        thread=owner._mesh_thread
        # finished can precede TLS cleanup. Never block the GUI while another
        # thread may still need Python/Qt cleanup; retain QThread until joined.
        if not thread.wait(0):
            self.join_timer.start();return
        owner._mesh_job_finished()
        thread.deleteLater()
        owner._mesh_controller=None
        self.owner=None
        self.deleteLater()

class BundleMeshJobsMixin:
    def _run_mesh_task(self,title,compute,completed,error_title):
        if getattr(self,'_mesh_thread',None) is not None:return
        # Hidden/programmatic windows retain their synchronous calling contract.
        # Interactive windows always use the worker; no QWidget is touched there.
        if not self.isVisible():
            result=compute(lambda value,text:None);completed(result);return
        self.append_mesh_message(title+": запуск")
        captured=self.mesh_inputs()
        thread=QThread(self);worker=MeshWorker(compute);worker.moveToThread(thread)
        dialog=QProgressDialog(title,'Отменить',0,100,self)
        # Non-modal avoids QProgressDialog.setValue() re-entering Qt's event
        # loop while queued worker signals are being delivered.
        dialog.setWindowModality(Qt.NonModal);dialog.setMinimumDuration(0)
        self._mesh_controls_enabled=self.centralWidget().isEnabled()
        self.centralWidget().setEnabled(False)
        dialog.setAutoClose(False);dialog.setAutoReset(False)
        dialog.setValue(0)
        self._mesh_thread=thread;self._mesh_worker=worker;self._mesh_cancel=worker.cancelled;self._mesh_progress=dialog
        self._mesh_job_result=None;self._mesh_completion=completed
        self._mesh_job_inputs=captured;self._mesh_error_title=error_title
        controller=MeshJobController(self)
        self._mesh_controller=controller
        thread.started.connect(worker.run)
        worker.progress.connect(controller.progress,Qt.QueuedConnection)
        worker.finished.connect(controller.receive,Qt.QueuedConnection)
        worker.finished.connect(thread.quit)
        thread.finished.connect(controller.complete,Qt.QueuedConnection)
        dialog.canceled.connect(self._cancel_mesh_job)
        self._mesh_stage=title;self._mesh_started=time.monotonic()
        self._mesh_timer=QTimer(self);self._mesh_timer.setInterval(250)
        self._mesh_timer.timeout.connect(self._mesh_job_elapsed);self._mesh_timer.start()
        thread.start()

    @Slot(int,str)
    def _mesh_job_progress(self,value,text):
        if self._mesh_thread is None:return
        self._mesh_stage=text
        self._mesh_job_elapsed();self._mesh_progress.setValue(value)

    @Slot(object)
    def _mesh_job_received(self,outcome):self._mesh_job_result=outcome

    def _mesh_job_elapsed(self):
        if self._mesh_thread is None:return
        self._mesh_progress.setLabelText(f'{self._mesh_stage}\nПрошло {time.monotonic()-self._mesh_started:.0f} с. Отмена выполняется между блоками/этапами.')

    def _cancel_mesh_job(self):
        if self._mesh_thread is None:return
        self._mesh_cancel.set()
        self.mesh_subpanel.lbl_status.setText('Отмена запрошена; ожидание завершения текущего этапа…')

    @Slot()
    def _mesh_job_finished(self):
        outcome=self._mesh_job_result
        cancelled=self._mesh_cancel.is_set()
        self._mesh_timer.stop();self._mesh_timer.deleteLater()
        dialog=self._mesh_progress
        self._mesh_worker.deleteLater()
        self._mesh_thread=None;self._mesh_worker=None
        dialog.canceled.disconnect(self._cancel_mesh_job)
        dialog.close();dialog.deleteLater()
        self.centralWidget().setEnabled(self._mesh_controls_enabled)
        if outcome is not None and not cancelled:
            result,error=outcome
            if error is not None:
                from meshbuilder.meshing.mesh_advisor import format_friendly_error
                self.append_mesh_message("Ошибка: "+format_friendly_error(error))
                QMessageBox.critical(self,self._mesh_error_title,format_friendly_error(error))
            else:
                try:
                    if self.mesh_inputs()!=self._mesh_job_inputs:
                        self.mesh_subpanel.lbl_status.setText('Параметры изменились; результат построения отброшен.')
                        self.append_mesh_message('Параметры изменились; результат построения отброшен.')
                    else:self._mesh_completion(result)
                except Exception as exc:
                    self.append_mesh_message("Ошибка применения результата: "+str(exc))
                    QMessageBox.critical(self,self._mesh_error_title,str(exc))
        else:
            self.mesh_subpanel.lbl_status.setText('Построение отменено. Новый результат не применяется.')
            self.append_mesh_message('Построение отменено. Новый результат не применяется.')
        self._mesh_completion=None;self._mesh_job_result=None
        if getattr(self,'_close_after_mesh_job',False):self.close()

    def closeEvent(self,event):
        from meshbuilder.meshing.mesh_export_jobs import defer_export_close
        if defer_export_close(self):event.ignore();return
        if getattr(self,'_mesh_thread',None) is not None:
            self._close_after_mesh_job=True;self._cancel_mesh_job();event.ignore();return
        self._close_after_mesh_job=False
        if self.project_guard.defer('закрытием окна',self.close):event.ignore();return
        super().closeEvent(event)


def analyse_subchannel_result(result, progress):
    """Reuse validated builder topology instead of detecting 3D face pairs again."""
    import numpy as np
    import meshbuilder.meshing.mesh_quality as quality
    from meshbuilder.meshing.mesh_viscous_units import edge_ranges
    result.diagnostics["edge_ranges_m"]=edge_ranges(result)
    z=np.linspace(0,result.params.z_len,result.params.nz+1)
    def blocks():
        for n, block in enumerate(result.blocks):
            progress(55+int(37*(.1+.8*n/len(result.blocks))),f'Качество блока {n+1}/{len(result.blocks)}')
            yield quality.extrude_blocks([block],z)[0]
    lo=np.min([(x.min(),y.min(),0.) for x,y in result.blocks],axis=0)
    hi=np.max([(x.max(),y.max(),result.params.z_len) for x,y in result.blocks],axis=0)
    tolerance=1e-10*float(np.linalg.norm(hi-lo))
    interfaces=[(it.block_a,it.face_a,it.block_b,it.face_b,it.reversed)
        for it in result.interfaces if result.complete or not it.face_a.startswith('j_')]
    report=quality.analyse_blocks(blocks(),interfaces=interfaces,
        block_count=len(result.blocks),tolerance=tolerance,
        progress_callback=lambda fraction,text:progress(55+int(37*fraction),text))
    issues=result.diagnostics.get('interface_problems',[])
    if issues:
        report['interface_problems']=issues
        report['warnings'].append(f'Проблемных стыков: {len(issues)}. Их показатели не входят в метрики конформных интерфейсов.')
    return report
