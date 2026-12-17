import sys
from pathlib import Path
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from ros_nodes.camera_node import RosWorker , BackendReceiver 

def main():
    app = QGuiApplication(sys.argv)
    engine = QQmlApplicationEngine()
    ros_worker=RosWorker()
    backend=BackendReceiver()

    ros_worker.data_received.connect(backend.update_data)
    ros_worker.start()
    
    app.aboutToQuit.connect(ros_worker.stop)

    qml_file = Path(__file__).resolve().parent / "qml" / "main.qml"
    engine.load(qml_file.as_posix())

    if not engine.rootObjects():
        sys.exit(-1)

    sys.exit(app.exec())

if __name__ == "__main__":
    main()