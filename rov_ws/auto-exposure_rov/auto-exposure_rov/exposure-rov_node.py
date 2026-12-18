import rclpy
from rclpy.node import Node
from cv.auto_exposure import AutoExposure

from camera_exposure_interfaces.srv import (
    SetExposureMode,
    SetExposure
)

class ExposureROVNode(Node):

    def __init__(self):

        super().__init__('camera_exposure_node')

        # Initialize camera
        self.camera = AutoExposure("/dev/video0")

        # Service 1: Change exposure mode
        self.mode_service = self.create_service(
            SetExposureMode,
            '/camera/set_exposure_mode',
            self.set_mode_callback
        )

        # Service 2: Set manual exposure
        self.exposure_service = self.create_service(
            SetExposure,
            '/camera/set_exposure',
            self.set_exposure_callback
        )

        self.get_logger().info("Camera exposure node started")

    def set_mode_callback(self, request, response):
        try:
            self.camera.set_mode(request.mode)

            response.success = True
            response.message = "Exposure mode changed successfully"

        except Exception as e:
            response.success = False
            response.message = str(e)

        return response

    def set_exposure_callback(self, request, response):
        try:
            self.camera.set_manual_exposure(
                request.exposure_time_us
            )

            response.success = True
            response.message = "Exposure updated successfully"

        except Exception as e:
            response.success = False
            response.message = str(e)

        return response

    def destroy_node(self):

        self.camera.close()
        super().destroy_node() 


def main(args=None):

    rclpy.init(args=args)
    node = ExposureROVNode()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()