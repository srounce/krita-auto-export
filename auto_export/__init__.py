from krita import Krita, DockWidgetFactory, DockWidgetFactoryBase

from .auto_export import AutoExportController, AutoExportDocker

PLUGIN_ID = "auto_export"

_controller = AutoExportController()

def _create_docker():
    return AutoExportDocker(_controller)


def _dock_right_position():
    # Krita 6 uses nested enum access; Krita 5 exposes DockRight directly.
    dock_position = getattr(DockWidgetFactoryBase, "DockPosition", None)
    if dock_position is not None and hasattr(dock_position, "DockRight"):
        return dock_position.DockRight
    return DockWidgetFactoryBase.DockRight


Krita.instance().addDockWidgetFactory(
    DockWidgetFactory(
        PLUGIN_ID,
        _dock_right_position(),
        _create_docker,
    )
)
