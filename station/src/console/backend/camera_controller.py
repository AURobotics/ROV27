from PySide6.QtCore import QObject, Slot, Property, Signal
from sensor_msgs.msg import Image
from console.backend.ros_nodes.camera_node import CameraWorker

class CameraController(QObject):
    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.current_images = {}

        self.camera_worker = CameraWorker(self)
        self.camera_worker.data_received.connect(self.update_data)
        self.camera_worker.start()

    @Slot(int, Image)
    def update_data(self, camera_id, image_msg):
        self.current_images[camera_id] = image_msg

    def shutdown(self):
        self.camera_worker.stop()