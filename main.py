#!/usr/bin/env python3
"""Optimax entry point."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QUrl, Qt  # noqa: E402
from PySide6.QtGui import QFont, QGuiApplication, QIcon  # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine  # noqa: E402
from PySide6.QtQuickControls2 import QQuickStyle  # noqa: E402

from optimax.backend import AppBackend  # noqa: E402


def main() -> int:
    QQuickStyle.setStyle("Basic")
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
    app = QGuiApplication(sys.argv)
    app.setApplicationName("Optimax")
    app.setApplicationDisplayName("Optimax")
    app.setOrganizationName("Optimax")
    app.setDesktopFileName("optimax")
    app.setApplicationVersion(__import__("optimax").__version__)
    app.setWindowIcon(QIcon(str(ROOT / "assets" / "icon.svg")))
    app.setFont(QFont("Noto Sans", 10))

    backend = AppBackend()
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("backend", backend)
    engine.addImportPath(str(ROOT / "qml"))

    qml_file = ROOT / "qml" / "Main.qml"
    engine.load(QUrl.fromLocalFile(str(qml_file)))
    if not engine.rootObjects():
        print("Optimax: failed to load QML", file=sys.stderr)
        backend.shutdown()
        return 1

    app.aboutToQuit.connect(backend.shutdown)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
