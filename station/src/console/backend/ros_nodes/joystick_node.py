import platform
import threading
import time

import pyglet
if platform.system() == "Linux":
    pyglet.options.headless = True
import pyglet.input

from PySide6.QtCore import QThread, Signal
from rcl_interfaces.msg import SetParametersResult
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Joy


class JoystickWorker(QThread):
    state_ready = Signal(object, object)
    controller_connected = Signal(str)
    controller_disconnected = Signal(str)
    error_occurred = Signal(str)

    def __init__(self, args=None, parent=None):
        super().__init__(parent)
        self._args = args

    def run(self):
        node = None
        initialized = False
        try:
            if self.isInterruptionRequested():
                return

            rclpy.init(args=self._args)
            initialized = True

            if self.isInterruptionRequested() or not rclpy.ok():
                return

            node = JoystickNode(self)
            next_pub = next_retry = time.monotonic()

            while not self.isInterruptionRequested() and rclpy.ok():
                try:
                    pyglet.app.platform_event_loop.step(0)
                    now = time.monotonic()

                    if not node.is_connected() and now >= next_retry:
                        node.auto_select()
                        next_retry = now + 1.0

                    if now >= next_pub:
                        state = node.read_state()
                        if state is not None:
                            node.publish_state(*state)
                            self.state_ready.emit(*state)
                        next_pub = max(next_pub + node.period, now)
                except Exception as e:
                    node._emit_error(f"Joystick poll error: {e}")

                rclpy.spin_once(node, timeout_sec=0.0)
                self.msleep(5)
        except KeyboardInterrupt:
            pass
        except Exception as e:
            self.error_occurred.emit(str(e))
        finally:
            if node is not None:
                node.destroy_node()
            if initialized:
                rclpy.try_shutdown()

    def stop(self):
        self.requestInterruption()
        self.wait()


class JoystickNode(Node):

    def __init__(self, worker=None):
        super().__init__("joystick_node")
        self._worker = worker
        self._lock = threading.RLock()
        self._controller = None
        self._destroyed = False
        try:
            rate = self.declare_parameter("rate", 50.0).value
            self._deadzone = self.declare_parameter("deadzone", 0.05).value

            if rate <= 0.0:
                raise ValueError("rate must be > 0")
            if not (0.0 <= self._deadzone < 1.0):
                raise ValueError("deadzone must be in [0, 1)")
            self.period = 1.0 / rate
            self.add_on_set_parameters_callback(self._on_parameters)

            self._pub_joy = self.create_publisher(Joy, "joy", 10)
            self._controller_manager = pyglet.input.ControllerManager()

            @self._controller_manager.event
            def on_connect(controller):
                self._on_connect(controller)

            @self._controller_manager.event
            def on_disconnect(controller):
                self._on_disconnect(controller)

            if self._worker is None or not self._worker.isInterruptionRequested():
                self.auto_select()
                if not self.is_connected():
                    self.get_logger().warn("No controller connected. Waiting...")
        except BaseException:
            self.destroy_node()
            raise

    def _on_parameters(self, params):
        with self._lock:
            dz = self._deadzone
            for p in params:
                if p.name == "rate":
                    return SetParametersResult(successful=False, reason="rate can only be set at startup")
                if p.name == "deadzone":
                    if not (0.0 <= p.value < 1.0):
                        return SetParametersResult(successful=False, reason="deadzone must be in [0, 1)")
                    dz = p.value
            self._deadzone = dz
        return SetParametersResult(successful=True)

    def _emit_error(self, message):
        self.get_logger().error(message, throttle_duration_sec=2.0)
        if self._worker is not None:
            self._worker.error_occurred.emit(message)

    def is_connected(self):
        with self._lock:
            return self._controller is not None

    def auto_select(self, exclude=None):
        with self._lock:
            if self._destroyed or self._controller is not None:
                return
            try:
                controllers = self._controller_manager.get_controllers()
            except Exception as e:
                self._emit_error(f"Cannot list controllers: {e}")
                return

            for c in controllers:
                if c is exclude:
                    continue
                self._on_connect(c)
                if self._controller is not None:
                    return

    def _on_connect(self, controller):
        with self._lock:
            if self._destroyed or self._controller is not None:
                return
            try:
                controller.open()
            except Exception as e:
                self._emit_error(f"Cannot open {controller.name}: {e}")
                return
            self._controller = controller
            self.get_logger().info(f"Connected: {controller.name}")
            if self._worker is not None:
                self._worker.controller_connected.emit(controller.name)

    def _on_disconnect(self, controller):
        with self._lock:
            if self._destroyed or controller is not self._controller:
                return
            self.get_logger().warn(f"Disconnected: {controller.name}")
            if self._worker is not None:
                self._worker.controller_disconnected.emit(controller.name)
            try:
                controller.close()
            except Exception as e:
                self._emit_error(f"Error while closing: {e}")
            finally:
                self._controller = None
            self.auto_select(exclude=controller)

    def _apply_deadzone(self, value):
        return 0.0 if abs(value) < self._deadzone else float(value)

    def read_state(self):
        with self._lock:
            c = self._controller
            if c is None:
                return None

            axes = [
                self._apply_deadzone(c.leftx),
                self._apply_deadzone(c.lefty),
                self._apply_deadzone(c.rightx),
                self._apply_deadzone(c.righty),
                self._apply_deadzone(c.lefttrigger),
                self._apply_deadzone(c.righttrigger),
            ]
            buttons = [int(bool(b)) for b in (
                c.a, c.b, c.x, c.y,
                c.back, c.guide, c.start,
                c.leftstick, c.rightstick,
                c.leftshoulder, c.rightshoulder,
                c.dpady > 0, c.dpady < 0,
                c.dpadx < 0, c.dpadx > 0,
            )]
            return axes, buttons

    def publish_state(self):
        axes, buttons = self.read_state()
        msg = Joy()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = "joy"
        msg.axes, msg.buttons = axes, buttons
        self._pub_joy.publish(msg)

    def destroy_node(self):
        lock = getattr(self, "_lock", None)
        if lock is None:
            if not getattr(self, "_destroyed", False):
                self._destroyed = True
                super().destroy_node()
            return

        with lock:
            if self._destroyed:
                return
            self._destroyed = True
            if self._controller is not None:
                try:
                    self._controller.close()
                except Exception as e:
                    self.get_logger().warn(f"Error while closing: {e}")
                self._controller = None
        super().destroy_node()
