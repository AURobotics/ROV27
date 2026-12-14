import threading
import time
import platform
from rclpy.parameter import Parameter
import pyglet
import pyglet.window 
if platform.system() == "Linux":
    pyglet.options.headless = True
from pyglet.input import Controller, ControllerManager
from rclpy.node import Node
from sensor_msgs.msg import Joy
import rclpy


class JoystickNode(Node):

    def __init__(self):
        super().__init__("joystick_node")
        self.declare_parameter("rate", 50.0)       # publish rate 
        self.declare_parameter("deadzone", 0.05)   # stick deadzone
        rate = self.get_parameter("rate").value
        self._deadzone = self.get_parameter("deadzone").value

        self._controller = None
        self._pub_joy = self.create_publisher(Joy, "joy", 10)
        self._controller_manager = pyglet.input.ControllerManager()

        @self._controller_manager.event
        def on_connect(controller):
            self._on_connect(controller)

        @self._controller_manager.event
        def on_disconnect(controller):
            self._on_disconnect(controller)

        self._auto_select()

        self._lock = threading.Lock()
        self._state = None  
        self._running = True
        self._thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._thread.start()
        self.create_timer(1.0 / rate, self._publish)

    def _auto_select(self):
        for controller in self._controller_manager.get_controllers():
            self._on_connect(controller)
            if self._controller is not None:
                return
        self.get_logger().warn("No controller connected.")

    def _on_connect(self, controller):
        if self._controller is not None:
            return  
        try:
            controller.open()
        except Exception as e:
            self.get_logger().error(f"Cannot open {controller.name}: {e}")
            return
        self._controller = controller
        self.get_logger().info(f"Connected: {controller.name}")

    def _on_disconnect(self, controller):
        if controller is not self._controller:
            return
        self.get_logger().warn(f"Disconnected: {controller.name}")
        controller.close()
        self._controller = None
        self._auto_select()

    def _apply_deadzone(self, value):
        return 0.0 if abs(value) < self._deadzone else float(value)

    def _poll_loop(self):
        while self._running:
            pyglet.app.platform_event_loop.step(0) 
            state = self._read_state()
            with self._lock:
                self._state = state
            time.sleep(0.005)

    def _read_state(self):
        c = self._controller
        if c is None:
            return None


        lx = self._apply_deadzone(c.leftx)
        ly = self._apply_deadzone(c.lefty)
        rx = self._apply_deadzone(c.rightx)
        ry = self._apply_deadzone(c.righty)
        l2 = self._apply_deadzone(c.lefttrigger)
        r2 = self._apply_deadzone(c.righttrigger)

        axes = [
            lx, ly, rx, ry, l2, r2
        ]

        buttons = [int(bool(b)) for b in (
            c.a, c.b, c.x, c.y,                
            c.back, c.guide, c.start,          
            c.leftstick, c.rightstick,         
            c.leftshoulder, c.rightshoulder,    
            c.dpady > 0, c.dpady < 0,          
            c.dpadx < 0, c.dpadx > 0,          
        )]


        self._state = (axes, buttons)
        return axes, buttons

    def _publish(self):
        with self._lock:
            state = self._state
        if state is None:
            return

        msg = Joy()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = "joy"
        msg.axes, msg.buttons = state
        self._pub_joy.publish(msg)

    def destroy_node(self):
        self._running = False
        self._thread.join()
        if self._controller is not None:
            self._controller.close()
        super().destroy_node()


# def main(args=None):
#     rclpy.init(args=args)
#     node = JoystickNode()
#     try:
#         rclpy.spin(node)
#     except KeyboardInterrupt:
#         pass
#     finally:
#         node.destroy_node()
#         rclpy.try_shutdown()


# if __name__ == "__main__":
#     main()
