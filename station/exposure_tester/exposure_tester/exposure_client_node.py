import rclpy
from camera_exposure_interfaces.srv import SetExposure, SetExposureMode
from rclpy.node import Node


# These numbers match the mode constants in the service node's AutoExposure class.
MODE_CAMERA_AUTO = 0
MODE_CUSTOM_AUTO = 1
MODE_MANUAL = 2

EXPOSURE_STEP_US = 1000
MIN_EXPOSURE_US = 200
START_EXPOSURE_US = 10000
SERVICE_TIMEOUT_SEC = 5.0


class ExposureKeyboardClient(Node):
    def __init__(self):
        super().__init__("exposure_keyboard_client")
        self.mode_client = self.create_client(
            SetExposureMode, "/camera/set_exposure_mode"
        )
        self.exposure_client = self.create_client(SetExposure, "/camera/set_exposure")
        self.exposure_time_us = START_EXPOSURE_US
        self.manual_mode = False

    def _call(self, client, request, service_name):
        if not client.wait_for_service(timeout_sec=SERVICE_TIMEOUT_SEC):
            self.get_logger().error(f"Service {service_name} is unavailable")
            return False

        future = client.call_async(request)
        rclpy.spin_until_future_complete(self, future, timeout_sec=SERVICE_TIMEOUT_SEC)
        if not future.done() or future.result() is None:
            self.get_logger().error(f"No response from {service_name}")
            return False

        response = future.result()
        if response.success:
            self.get_logger().info(response.message)
            return True
        self.get_logger().error(response.message)
        return False

    def set_mode(self, mode):
        request = SetExposureMode.Request()
        request.mode = mode
        if self._call(self.mode_client, request, "/camera/set_exposure_mode"):
            self.manual_mode = mode == MODE_MANUAL

    def set_exposure(self):
        if not self.manual_mode:
            self.get_logger().info("Choose manual mode (m) before changing exposure time.")
            return

        request = SetExposure.Request()
        request.exposure_time_us = self.exposure_time_us
        if self._call(self.exposure_client, request, "/camera/set_exposure"):
            self.get_logger().info(f"Exposure is now {self.exposure_time_us} us")


def main(args=None):
    rclpy.init(args=args)
    node = ExposureKeyboardClient()
    node.get_logger().info("Camera exposure keyboard control")
    node.get_logger().info("c: camera auto | u: custom auto | m: manual")
    node.get_logger().info("+: longer exposure | -: shorter exposure | q: quit")
    node.get_logger().info(f"Manual exposure starts at {node.exposure_time_us} us")

    try:
        while rclpy.ok():
            command = input("Command: ").strip().lower()
            if command == "q":
                break
            elif command == "c":
                node.set_mode(MODE_CAMERA_AUTO)
            elif command == "u":
                node.set_mode(MODE_CUSTOM_AUTO)
            elif command == "m":
                node.set_mode(MODE_MANUAL)
            elif command == "+":
                node.exposure_time_us += EXPOSURE_STEP_US
                node.set_exposure()
            elif command == "-":
                node.exposure_time_us = max(
                    MIN_EXPOSURE_US, node.exposure_time_us - EXPOSURE_STEP_US
                )
                node.set_exposure()
            elif command:
                print("Use c, u, m, +, -, or q.")
    except (EOFError, KeyboardInterrupt):
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
