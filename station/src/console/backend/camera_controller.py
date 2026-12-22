from PySide6.QtCore import QObject, Slot, Property, Signal
from sensor_msgs.msg import Image
from console.backend.ros_nodes.camera_node import CameraWorker
from PySide6.QtMultimedia import QVideoSink
import numpy as np
from PySide6.QtGui import QImage
from PySide6.QtMultimedia import QVideoSink, QVideoFrame
class CameraController(QObject):
    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.sinks = {}

        self.camera_worker = CameraWorker(self)
        self.camera_worker.data_received.connect(self.update_data)
        self.camera_worker.start()

    @Slot(int, Image)
    def update_data(self, camera_id, image_msg):
        sink=self.sinks.get(camera_id)
        if sink is None :
            return
        #check the ROS image 
        if image_msg.encoding not in ("bgr8", "rgb8"):
            return
        # image to numpy
        image = np.frombuffer(image_msg.data, dtype=np.uint8)
        image = image.reshape(image_msg.height, image_msg.step)
        #numpy to Qimage

        #image form <rgb or bgr>
        fmt = (
            QImage.Format.Format_BGR888
            if image_msg.encoding == "bgr8"
            else QImage.Format.Format_RGB888
            )

        qimg = QImage(
            image.data,
            image_msg.width,
            image_msg.height,
            image_msg.step,
            fmt
            ).copy()
        #create Qvideoframe
        frame = QVideoFrame(qimg)
        sink.setVideoFrame(frame)


    @Slot(int, QVideoSink)
    def setSink(self, camera_id, sink):
        self.sinks[camera_id] = sink
    
    def shutdown(self):
        self.camera_worker.stop()