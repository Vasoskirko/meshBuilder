"""GUI bridge to the native TDC exporter; legacy reference routing is disabled."""
from copy import deepcopy
from pathlib import Path
from PySide6.QtWidgets import QFileDialog,QMessageBox
from meshbuilder.starccm.starccm_export_profile import validate_options
from meshbuilder.starccm.starccm_export_contract import GENERATOR_ID


def tdc_options(d,workflow):
    """Compatibility entry point follows the same current GUI settings."""
    values=d.read_options()
    if values['export_mode']!='tdc':
        raise ValueError('Включите нативный экспорт TDC')
    return validate_options(values,d.sub_count)


def export_tdc(d):
    from meshbuilder.meshing.mesh_export_jobs import run_export,ExportCancelled
    try:
        options=d.read_options()
        if options['export_mode']!='tdc':raise ValueError('Старый Action-экспорт отключён. Используйте нативный TDC.')
        from meshbuilder.starccm.starccm_tmc_export import bundle_names
        xyz=d.edit_xyz.text().strip();bundle_names(xyz)
    except (ValueError,TypeError) as exc:QMessageBox.warning(d,'Проверьте TDC',str(exc));return
    parent=d.parent()
    if parent is not None and hasattr(parent,'can_export_mesh') and (not parent.can_export_mesh() or parent.current_mesh_result is not d.mesh_result):
        QMessageBox.warning(d,'Экспорт недоступен','Сетка устарела; перестройте её.');return
    directory=QFileDialog.getExistingDirectory(d,'Папка комплекта TDC')
    if not directory:return
    names=(xyz,'setup_starccm_subchannels.java','TDC_Hybrid.java','TDC_export.json','TDC_START.txt')
    existing=[name for name in names if (Path(directory)/name).exists()]
    if existing and QMessageBox.question(d,'Заменить файлы?', '\n'.join(existing),QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
    result=d.mesh_result;model=deepcopy(d.bundle_model)
    fluid=deepcopy(d.read_fluid());yplus=deepcopy(d.yplus_data)
    def compute(progress):
        from meshbuilder.starccm.tdc.starccm_tdc_export import write_bundle
        return write_bundle(directory,xyz,result,model,fluid,yplus,options,progress)
    def success(paths):
        QMessageBox.information(d,'Комплект TDC создан',GENERATOR_ID+' · одно общее окно AllTime'+'\n'+'\n'.join(map(str,paths))+'\nПорядок запуска: TDC_START.txt.');d.accept()
    def failure(exc):
        if not isinstance(exc,ExportCancelled):QMessageBox.critical(d,'Ошибка экспорта TDC',str(exc))
    run_export(d,'Экспорт TDC',compute,success,failure)
