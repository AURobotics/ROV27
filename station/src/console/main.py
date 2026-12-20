import sys
from pathlib import Path
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

from console.backend.root import BackendRoot

def main():
    app = QGuiApplication(sys.argv)
    engine = QQmlApplicationEngine()

    backend_root = BackendRoot(app)
    engine.setInitialProperties({"backend": backend_root})

    app.aboutToQuit.connect(backend_root.shutdown)

    qml_file = Path(__file__).resolve().parent / "qml" / "main.qml"
    engine.load(qml_file.as_posix())

    if not engine.rootObjects():
        backend_root.shutdown()
        sys.exit(-1)

    exit_code = app.exec()
    backend_root.shutdown()
    sys.exit(exit_code)

if __name__ == "__main__":
    main()