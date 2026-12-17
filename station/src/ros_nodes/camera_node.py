from typing import Final

import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image
from PySide6.QtCore import QObject, QThread, Signal, Slot


CAMERA_1_TOPIC: Final = "/camera1"
CAMERA_2_TOPIC: Final = "/camera2"
CAMERA_3_TOPIC: Final = "/camera3"
CAMERA_4_TOPIC: Final = "/camera4"
CAMERA_5_TOPIC: Final = "/camera5"


class RosWorker(QThread):

    data_received = Signal(int,object)
    
    def run(self):

        rclpy.init()
        #node name 
        self.node = Node("pyside_camera_node")

        #subscripers 
        self.sub1 = self.node.create_subscription(
            Image, CAMERA_1_TOPIC, self.camera1_callback,
            qos_profile_sensor_data
        )
        self.sub2 = self.node.create_subscription(
            Image, CAMERA_2_TOPIC, self.camera2_callback,
            qos_profile_sensor_data
        )
        self.sub3 = self.node.create_subscription(
            Image, CAMERA_3_TOPIC, self.camera3_callback,
            qos_profile_sensor_data
        )
        self.sub4 = self.node.create_subscription(
            Image, CAMERA_4_TOPIC, self.camera4_callback,
            qos_profile_sensor_data
        )
        self.sub5 = self.node.create_subscription(
            Image, CAMERA_5_TOPIC, self.camera5_callback,
            qos_profile_sensor_data
        )

        #keep node running 
        try:
            rclpy.spin(self.node)
        finally:
            self.node.destroy_node()
            if rclpy.ok():
                rclpy.shutdown()

    def stop(self):
        if rclpy.ok():
            rclpy.shutdown()
        self.wait()

    def camera1_callback(self, msg):
        self.data_received.emit(1, msg)
        print("massege receive")
        print(f"Received camera 1: {msg.width}x{msg.height}")

    def camera2_callback(self, msg):
        self.data_received.emit(2, msg)

    def camera3_callback(self, msg):
        self.data_received.emit(3, msg)

    def camera4_callback(self, msg):
        self.data_received.emit(4, msg)

    def camera5_callback(self, msg):
        self.data_received.emit(5, msg)


# currently backend only to save received image 
class BackendReceiver(QObject):
    def __init__(self):
        super().__init__()
        self.current_images = {}

    @Slot(int, object)
    def update_data(self, camera_id, image_msg):
        self.current_images[camera_id] = image_msg