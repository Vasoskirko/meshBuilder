"""Qt finished may precede TLS cleanup: joining must leave the GUI responsive."""
import os
os.environ['QT_QPA_PLATFORM']='offscreen'
import time
import threading
import unittest
from unittest.mock import Mock,patch
from PySide6.QtCore import QObject,QTimer,Qt,QThread,QCoreApplication,QEvent
from PySide6.QtWidgets import QApplication,QDialog
from PySide6.QtTest import QTest
from meshbuilder.bundle.bundle_mesh_jobs import MeshJobController
from meshbuilder.meshing.mesh_export_jobs import ExportJob


class DeferredThread(QObject):
    def __init__(self,parent):
        super().__init__(parent);self.ready=False;self.waits=[];self.disposed=False
    def wait(self,timeout=None):
        self.waits.append(timeout);return self.ready
    def deleteLater(self):self.disposed=True;super().deleteLater()


class WorkerJoinLifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        # Earlier GUI tests may leave many deferred widget deletions. Drain them
        # on the GUI thread before starting a timed asynchronous scenario.
        self.flush_deletions()
        self.addCleanup(self.flush_deletions)

    def flush_deletions(self):
        QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        self.app.processEvents()

    def wait_for(self,predicate):
        deadline=time.monotonic()+3
        while not predicate() and time.monotonic()<deadline:QTest.qWait(10)
        self.assertTrue(predicate())

    def test_mesh_cleanup_waits_for_tls_without_blocking_or_deleting_thread(self):
        owner=QDialog();self.addCleanup(owner.deleteLater)
        thread=DeferredThread(owner);owner._mesh_thread=thread
        owner._mesh_job_finished=Mock()
        controller=MeshJobController(owner);owner._mesh_controller=controller
        controller.complete()
        owner._mesh_job_finished.assert_not_called()
        self.assertFalse(thread.disposed)
        ticks=[];timer=QTimer(owner);timer.setInterval(1);timer.timeout.connect(lambda:ticks.append(1));timer.start()
        self.wait_for(lambda:len(ticks)>=3)
        owner._mesh_job_finished.assert_not_called()
        thread.ready=True
        self.wait_for(lambda:owner._mesh_job_finished.called)
        owner._mesh_job_finished.assert_called_once()
        self.assertTrue(thread.disposed);self.assertTrue(thread.waits)
        self.assertEqual(set(thread.waits),{0})

    def test_export_keeps_controls_and_callbacks_pending_until_join_ready(self):
        owner=QDialog();owner.show();self.addCleanup(owner.deleteLater)
        success=Mock();failure=Mock()
        job=ExportJob(owner,'test',lambda progress:42,success,failure)
        owner._export_job=job
        deleted=[]
        job.worker.destroyed.connect(lambda:deleted.append(QThread.currentThread()==self.app.thread()),Qt.DirectConnection)
        original_wait=job.thread.wait
        ready=False;waits=[]
        def join(timeout=None):
            waits.append(timeout)
            return original_wait(0) if ready else False
        # Hold join readiness without adding a Python callback to Qt's native
        # thread-finalization path, where it would itself contend for the GIL.
        with patch.object(job.thread,'wait',side_effect=join):
            job.start()
            try:
                self.wait_for(lambda:bool(waits))
                self.assertIs(owner._export_job,job)
                success.assert_not_called();failure.assert_not_called()
                ticks=[];timer=QTimer(owner);timer.setInterval(1);timer.timeout.connect(lambda:ticks.append(1));timer.start()
                self.wait_for(lambda:len(ticks)>=3)
                success.assert_not_called()
            finally:
                ready=True
                self.wait_for(lambda:owner._export_job is None)
        success.assert_called_once_with(42);failure.assert_not_called()
        self.assertEqual(set(waits),{0})
        QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        self.assertEqual(deleted,[True])

    def test_repeated_close_and_cancel_join_real_mesh_threads(self):
        from meshbuilder.bundle.bundle_subchannel_builder import BundleBuilderWindow
        window=BundleBuilderWindow();self.addCleanup(window.deleteLater)
        adopted=[];deleted=[]
        for cycle in range(20):
            with self.subTest(cycle=cycle):
                window.show();self.app.processEvents()
                gate=threading.Event()
                def compute(progress):
                    gate.wait(.05);progress(90,'done');return 42
                window._run_mesh_task('test',compute,adopted.append,'error')
                self.assertIsNotNone(window._mesh_thread)
                window._mesh_worker.destroyed.connect(lambda:deleted.append(QThread.currentThread()==self.app.thread()),Qt.DirectConnection)
                window.close();gate.set()
                self.wait_for(lambda:window._mesh_thread is None)
                self.assertFalse(window.isVisible())
        self.assertEqual(adopted,[])
        QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)
        self.assertEqual(deleted,[True]*20)
