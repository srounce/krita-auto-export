from krita import Krita, DockWidgetFactory, DockWidgetFactoryBase

from .auto_export import AutoExportController, AutoExportDocker

PLUGIN_ID = "auto_export"

_controller = AutoExportController()

def _create_docker():
    return AutoExportDocker(_controller)

Krita.instance().addDockWidgetFactory(
    DockWidgetFactory(
        PLUGIN_ID,
        DockWidgetFactoryBase.DockRight,
        _create_docker,
    )
)
