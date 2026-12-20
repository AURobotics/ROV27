from PySide6.QtCore import QObject, Property, Signal

from console.backend.camera_controller import CameraController

class BackendRoot(QObject):
    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._camera_controller = CameraController(self)

    @Property(QObject, constant=True)
    def cameraController(self):
        return self._camera_controller

    def shutdown(self):
        self._camera_controller.shutdown()