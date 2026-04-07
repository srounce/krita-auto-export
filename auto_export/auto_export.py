import os
import re
from datetime import datetime

from krita import DockWidget, DockWidgetFactory, DockWidgetFactoryBase, InfoObject, Krita

try:
    # Krita 6.x (Qt6/PyQt6)
    from PyQt6.QtCore import QEvent, QObject, QTimer
    from PyQt6.QtWidgets import (
        QApplication,
        QButtonGroup,
        QCheckBox,
        QComboBox,
        QDoubleSpinBox,
        QFileDialog,
        QHBoxLayout,
        QLabel,
        QLineEdit,
        QMessageBox,
        QPushButton,
        QRadioButton,
        QVBoxLayout,
        QWidget,
    )
except ImportError:
    # Krita 5.x (Qt5/PyQt5)
    from PyQt5.QtCore import QEvent, QObject, QTimer
    from PyQt5.QtWidgets import (
        QApplication,
        QButtonGroup,
        QCheckBox,
        QComboBox,
        QDoubleSpinBox,
        QFileDialog,
        QHBoxLayout,
        QLabel,
        QLineEdit,
        QMessageBox,
        QPushButton,
        QRadioButton,
        QVBoxLayout,
        QWidget,
    )


PLUGIN_ID = "auto_export"
SETTINGS_GROUP = "auto_export"


def _dock_right_position():
    dock_position = getattr(DockWidgetFactoryBase, "DockPosition", None)
    if dock_position is not None and hasattr(dock_position, "DockRight"):
        return dock_position.DockRight
    return DockWidgetFactoryBase.DockRight


def _event_type(name: str):
    qevent_type = getattr(QEvent, "Type", None)
    if qevent_type is not None and hasattr(qevent_type, name):
        return getattr(qevent_type, name)
    return getattr(QEvent, name)


ACTIVITY_EVENT_TYPES = (
    _event_type("TabletPress"),
    _event_type("TabletMove"),
    _event_type("TabletRelease"),
    _event_type("MouseButtonPress"),
    _event_type("MouseMove"),
    _event_type("MouseButtonRelease"),
    _event_type("KeyPress"),
    _event_type("KeyRelease"),
)


def _read_setting(key: str, default: str) -> str:
    # readSetting(group, key, default)
    return Krita.instance().readSetting(SETTINGS_GROUP, key, default)


def _write_setting(key: str, value: str) -> None:
    Krita.instance().writeSetting(SETTINGS_GROUP, key, value)


def _ensure_dir(path: str) -> None:
    if not path:
        return
    os.makedirs(path, exist_ok=True)


def _sanitize_filename(name: str) -> str:
    # Very conservative filename sanitation for cross-platform use.
    name = name.strip()
    if not name:
        return "export"
    return re.sub(r'[\\/:*?"<>|]+', "_", name)


def _split_path_no_ext(path: str):
    d = os.path.dirname(path)
    base = os.path.basename(path)
    root, _ext = os.path.splitext(base)
    return d, root


def _next_incremented_filename(directory: str, base: str, ext: str) -> str:
    """
    Finds next filename: base_001.ext, base_002.ext, ...
    """
    pattern = re.compile(r"^" + re.escape(base) + r"_(\d{3})" + re.escape(ext) + r"$")
    max_n = 0
    try:
        for fn in os.listdir(directory):
            m = pattern.match(fn)
            if m:
                n = int(m.group(1))
                if n > max_n:
                    max_n = n
    except FileNotFoundError:
        pass

    return os.path.join(directory, f"{base}_{max_n + 1:03d}{ext}")


def _default_output_basename_for_doc(doc) -> str:
    try:
        name = doc.name()
    except Exception:
        name = "export"
    name = _sanitize_filename(name)
    if not name:
        name = "export"
    return name


class AutoExportEventFilter(QObject):
    """
    Global event filter that restarts a single-shot timer on user activity.

    We treat "activity" as mouse/tablet/key events. When the user stops producing
    those events for delay seconds, we export once.
    """

    def __init__(self, controller):
        super().__init__()
        self._controller = controller

    def eventFilter(self, obj, event):
        if not self._controller.enabled:
            return False

        # Ignore events coming from our own docker widget (typing in settings
        # should not trigger exports).
        if self._controller.is_ignored_object(obj):
            return False

        t = event.type()
        if t in ACTIVITY_EVENT_TYPES:
            self._controller.bump_activity()

        return False


class AutoExportController(QObject):
    def __init__(self):
        super().__init__()

        # Always start disabled on app launch.
        self.enabled = False
        self.delay_s = float(_read_setting("delay_s", "2.0"))
        self.output_dir = _read_setting("output_dir", "")
        self.base_name = _read_setting("base_name", "")
        self.format_str = _read_setting("format", "png").lower()
        self.mode = _read_setting("mode", "overwrite")  # overwrite | increment | timestamp

        # Keep persisted state aligned with startup default.
        _write_setting("enabled", "0")

        self._ignored_roots = set()

        self._timer = QTimer()
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._export_now)

        self._filter = AutoExportEventFilter(self)

        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self._filter)

    def register_ignored_root(self, widget: QWidget) -> None:
        if widget is not None:
            self._ignored_roots.add(widget)

    def is_ignored_object(self, obj) -> bool:
        if obj is None:
            return False
        # Walk up parents to see if it's inside our docker.
        w = obj if isinstance(obj, QWidget) else None
        while w is not None:
            if w in self._ignored_roots:
                return True
            w = w.parentWidget()
        return False

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = bool(enabled)
        _write_setting("enabled", "1" if self.enabled else "0")
        if not self.enabled:
            self._timer.stop()

    def set_delay(self, delay_s: float) -> None:
        self.delay_s = max(0.1, float(delay_s))
        _write_setting("delay_s", str(self.delay_s))

    def set_output_dir(self, output_dir: str) -> None:
        self.output_dir = output_dir or ""
        _write_setting("output_dir", self.output_dir)

    def set_base_name(self, base_name: str) -> None:
        self.base_name = base_name or ""
        _write_setting("base_name", self.base_name)

    def set_format(self, fmt: str) -> None:
        self.format_str = (fmt or "png").lower()
        _write_setting("format", self.format_str)

    def set_mode(self, mode: str) -> None:
        if mode not in ("overwrite", "increment", "timestamp"):
            mode = "overwrite"
        self.mode = mode
        _write_setting("mode", self.mode)

    def bump_activity(self) -> None:
        # Restart debounce timer.
        delay_ms = int(self.delay_s * 1000.0)
        self._timer.start(delay_ms)

    def _resolve_output_path(self, doc) -> str:
        fmt = self.format_str.lower().strip()
        if not fmt:
            fmt = "png"

        out_dir = self.output_dir.strip()
        if not out_dir:
            # Default: alongside document if it has a file, else user home.
            try:
                doc_path = doc.fileName()
            except Exception:
                doc_path = ""
            if doc_path:
                out_dir = os.path.dirname(doc_path)
            else:
                out_dir = os.path.expanduser("~")

        _ensure_dir(out_dir)

        base = self.base_name.strip()
        if not base:
            base = _default_output_basename_for_doc(doc)
        base = _sanitize_filename(base)

        ext = "." + fmt
        candidate = os.path.join(out_dir, base + ext)

        if self.mode == "overwrite":
            return candidate

        if self.mode == "timestamp":
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            return os.path.join(out_dir, f"{base}_{stamp}{ext}")

        # increment
        return _next_incremented_filename(out_dir, base, ext)

    def _export_now(self) -> None:
        doc = Krita.instance().activeDocument()
        if doc is None:
            return

        output_path = self._resolve_output_path(doc)

        info = InfoObject()
        # Keep options minimal and broadly compatible.
        # Many formats accept no options; Krita uses sensible defaults.

        if self.format_str == "tga":
            # Common TGA options
            info.setProperty("rle", False)        # RLE compression
            info.setProperty("bitsPerPixel", 32) # 24 or 32 typically

        try:
            doc.exportImage(output_path, info)
        except Exception as e:
            # Avoid spamming modal dialogs; show once per failure event.
            # (Still modal, but rare and actionable.)
            QMessageBox.critical(
                None,
                "Auto Export",
                f"Export failed:\n{output_path}\n\n{e}",
            )


class AutoExportDocker(DockWidget):
    def __init__(self, controller: AutoExportController):
        super().__init__()
        self.setWindowTitle("Auto Export")

        self._c = controller
        
        self._canvas = None

        root = QWidget()
        layout = QVBoxLayout()
        root.setLayout(layout)

        # Enable
        self.enable_cb = QCheckBox("Enable auto export")
        self.enable_cb.setChecked(self._c.enabled)
        # Use boolean signal to avoid Qt5/Qt6 enum/int differences.
        self.enable_cb.toggled.connect(self._on_enable_changed)
        layout.addWidget(self.enable_cb)

        # Delay
        delay_row = QHBoxLayout()
        delay_row.addWidget(QLabel("Delay (seconds):"))
        self.delay_spin = QDoubleSpinBox()
        self.delay_spin.setMinimum(0.1)
        self.delay_spin.setMaximum(3600.0)
        self.delay_spin.setDecimals(1)
        self.delay_spin.setSingleStep(0.5)
        self.delay_spin.setValue(self._c.delay_s)
        self.delay_spin.valueChanged.connect(self._on_delay_changed)
        delay_row.addWidget(self.delay_spin)
        layout.addLayout(delay_row)

        # Output directory
        out_dir_row = QHBoxLayout()
        out_dir_row.addWidget(QLabel("Output folder:"))
        self.out_dir_edit = QLineEdit(self._c.output_dir)
        self.out_dir_edit.editingFinished.connect(self._on_out_dir_edited)
        out_dir_row.addWidget(self.out_dir_edit)
        browse_btn = QPushButton("Browse…")
        browse_btn.clicked.connect(self._browse_output_dir)
        out_dir_row.addWidget(browse_btn)
        layout.addLayout(out_dir_row)

        # Base name
        base_row = QHBoxLayout()
        base_row.addWidget(QLabel("Base name:"))
        self.base_edit = QLineEdit(self._c.base_name)
        self.base_edit.setPlaceholderText("(defaults to document name)")
        self.base_edit.editingFinished.connect(self._on_base_edited)
        base_row.addWidget(self.base_edit)
        layout.addLayout(base_row)

        # Format
        fmt_row = QHBoxLayout()
        fmt_row.addWidget(QLabel("Format:"))
        self.fmt_combo = QComboBox()
        # Keep this conservative. You can add more formats if your Krita build supports them.
        self.fmt_combo.addItems(["png", "jpg", "jpeg", "tif", "tiff", "webp", "tga"])
        idx = self.fmt_combo.findText(self._c.format_str)
        if idx >= 0:
            self.fmt_combo.setCurrentIndex(idx)
        self.fmt_combo.currentTextChanged.connect(self._on_format_changed)
        fmt_row.addWidget(self.fmt_combo)
        layout.addLayout(fmt_row)

        # Mode
        layout.addWidget(QLabel("Filename mode:"))
        self.mode_overwrite = QRadioButton("Overwrite (base.ext)")
        self.mode_increment = QRadioButton("Increment (base_001.ext, …)")
        self.mode_timestamp = QRadioButton("Timestamp (base_YYYYMMDD_HHMMSS.ext)")

        mode_group = QButtonGroup(root)
        mode_group.addButton(self.mode_overwrite)
        mode_group.addButton(self.mode_increment)
        mode_group.addButton(self.mode_timestamp)

        if self._c.mode == "increment":
            self.mode_increment.setChecked(True)
        elif self._c.mode == "timestamp":
            self.mode_timestamp.setChecked(True)
        else:
            self.mode_overwrite.setChecked(True)

        self.mode_overwrite.toggled.connect(self._on_mode_changed)
        self.mode_increment.toggled.connect(self._on_mode_changed)
        self.mode_timestamp.toggled.connect(self._on_mode_changed)

        layout.addWidget(self.mode_overwrite)
        layout.addWidget(self.mode_increment)
        layout.addWidget(self.mode_timestamp)

        # Manual export button (useful for testing config)
        test_row = QHBoxLayout()
        test_row.addStretch(1)
        test_btn = QPushButton("Export now")
        test_btn.clicked.connect(self._export_now_clicked)
        test_row.addWidget(test_btn)
        layout.addLayout(test_row)

        layout.addStretch(1)

        self.setWidget(root)

        # Prevent our own UI interactions from triggering exports.
        self._c.register_ignored_root(root)
        self._c.register_ignored_root(self)

    def _on_enable_changed(self, checked: bool) -> None:
        self._c.set_enabled(checked)

    def _on_delay_changed(self, value: float) -> None:
        self._c.set_delay(value)

    def _on_out_dir_edited(self) -> None:
        self._c.set_output_dir(self.out_dir_edit.text())

    def _on_base_edited(self) -> None:
        self._c.set_base_name(self.base_edit.text())

    def _on_format_changed(self, text: str) -> None:
        self._c.set_format(text)

    def _on_mode_changed(self) -> None:
        if self.mode_increment.isChecked():
            self._c.set_mode("increment")
        elif self.mode_timestamp.isChecked():
            self._c.set_mode("timestamp")
        else:
            self._c.set_mode("overwrite")

    def _browse_output_dir(self) -> None:
        start = self.out_dir_edit.text().strip() or os.path.expanduser("~")
        d = QFileDialog.getExistingDirectory(None, "Select Output Folder", start)
        if d:
            self.out_dir_edit.setText(d)
            self._c.set_output_dir(d)

    def _export_now_clicked(self) -> None:
        # Trigger an immediate export using the same code path.
        self._c._export_now()

    def canvasChanged(self, canvas):
        # Required override by Krita.
        # Keep a reference if you want to use canvas-specific signals later.
        self._canvas = canvas


class AutoExportExtension(QObject):
    """
    This object is created by Krita when the plugin loads.
    We register a DockWidget factory once per process.
    """

    _registered = False
    _controller = None

    def __init__(self, window):
        super().__init__()
        self.window = window

        if AutoExportExtension._controller is None:
            AutoExportExtension._controller = AutoExportController()

        if not AutoExportExtension._registered:
            AutoExportExtension._registered = True

            def docker_creator():
                return AutoExportDocker(AutoExportExtension._controller)

            factory = DockWidgetFactory(
                PLUGIN_ID,
                _dock_right_position(),
                docker_creator,
            )
            Krita.instance().addDockWidgetFactory(factory)
