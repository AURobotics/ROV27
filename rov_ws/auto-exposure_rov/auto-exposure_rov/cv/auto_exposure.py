#!/usr/bin/env python3
import math
import re
import subprocess
import sys
import threading
import time

import cv2
import numpy as np


class AutoExposure:
    # Image limits
    TARGET = 100
    DARK, BRIGHT = 45, 175
    CLIP_LIMIT = 0.10
    BAD_SECONDS = 2.0

    # Control speed
    ANALYZE_EVERY = 5
    UPDATE_SECONDS = 0.5

    # V4L2 camera values
    V4L2_MANUAL = 1
    V4L2_AUTO = 3

    # ROS exposure modes
    CAMERA_AUTO = 0
    CUSTOM_AUTO = 1
    MANUAL_MODE = 2

    def __init__(self, device="/dev/video0", width=640, height=480, fps=30):
        self.device = device
        self.mode = "CAMERA_AUTO"
        self.brightness = 0.0
        self.fps = 0.0
        self.error = None
        self._control_lock = threading.RLock()  # serialize camera commands

        # Save original camera settings
        controls = self._v4l2("--list-ctrls")
        self._original_mode = self._parse(controls, "auto_exposure", "value")
        self._original_exp = self._parse(controls, "exposure_time_absolute", "value")

        # Exposure limits in microseconds
        low = self._parse(controls, "exposure_time_absolute", "min") * 100
        high = self._parse(controls, "exposure_time_absolute", "max") * 100
        self._min_us = max(200, low)
        self._max_us = min(16000, high, 0.85 * 1_000_000 / fps)
        self.exposure_us = self._original_exp * 100

        # Open camera
        self._cap = cv2.VideoCapture(device, cv2.CAP_V4L2)
        if not self._cap.isOpened():
            raise RuntimeError(f"Cannot open camera {device}")
        self._cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        self._cap.set(cv2.CAP_PROP_FPS, fps)
        self._cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        # Frame management
        self._frame = None
        self._frame_id = 0
        self._read_id = 0
        self._new_frame = threading.Condition()
        self._toggle = threading.Event()
        self._stop = threading.Event()
        self._closed = False

        try:
            self._set("auto_exposure", self.V4L2_AUTO)
            self._threads = [
                threading.Thread(target=job, daemon=True)
                for job in (self._capture_loop, self._exposure_loop)
            ]
            for t in self._threads:
                t.start()
        except Exception:
            self._threads = []
            self.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    # ---------------- public ----------------

    def set_mode(self, mode):
        with self._control_lock:
            if mode == self.CAMERA_AUTO:
                self._set("auto_exposure", self.V4L2_AUTO)
                self.mode = "CAMERA_AUTO"
            elif mode == self.CUSTOM_AUTO:
                self._enter_custom()
            elif mode == self.MANUAL_MODE:
                self._set("auto_exposure", self.V4L2_MANUAL)
                self.mode = "MANUAL"
            else:
                raise ValueError("Invalid exposure mode")

    def set_manual_exposure(self, exposure_us):
        with self._control_lock:
            if self.mode != "MANUAL":
                raise RuntimeError("Camera is not in manual mode")
            exposure_us = max(self._min_us, min(float(exposure_us), self._max_us))
            self._set("exposure_time_absolute", round(exposure_us / 100))
            self.exposure_us = exposure_us

    def read(self, timeout=3.0):
        with self._new_frame:
            if not self._new_frame.wait_for(
                lambda: self._frame_id != self._read_id, timeout
            ):
                raise RuntimeError("No frames from camera")
            self._read_id = self._frame_id
            return self._frame.copy()

    def toggle(self):
        self._toggle.set()

    def close(self):
        if self._closed:
            return
        self._closed = True
        self._stop.set()
        for t in self._threads:
            t.join(timeout=5)
        if any(t.is_alive() for t in self._threads):
            return
        self._cap.release()
        try:  # restore original camera settings
            self._set("auto_exposure", self.V4L2_MANUAL)
            self._set("exposure_time_absolute", self._original_exp)
            self._set("auto_exposure", self._original_mode)
        except Exception as e:
            print("Could not restore camera settings:", e)

    # ---------------- camera commands ----------------

    def _v4l2(self, *args):
        with self._control_lock:
            return subprocess.run(
                ["v4l2-ctl", "-d", self.device, *args],
                capture_output=True, text=True, check=True, timeout=3,
            ).stdout

    def _set(self, name, value):
        self._v4l2("--set-ctrl", f"{name}={int(value)}")

    @staticmethod
    def _parse(text, control, key):
        m = re.search(rf"^\s*{control}\b.*?\b{key}=(-?\d+)", text, re.M)
        if not m:
            raise RuntimeError(f"Camera does not support {control}")
        return int(m.group(1))

    def _enter_custom(self):
        """Switch to manual V4L2 control, starting from the camera's current exposure."""
        with self._control_lock:
            self._set("auto_exposure", self.V4L2_MANUAL)
            raw = int(self._v4l2("--get-ctrl", "exposure_time_absolute").split(":")[1])
            self.exposure_us = min(max(raw * 100, self._min_us), self._max_us)
            self._set("exposure_time_absolute", round(self.exposure_us / 100))
            self.mode = "CUSTOM_AUTO"

    # ---------------- threads ----------------

    def _capture_loop(self):
        count, start = 0, time.monotonic()
        while not self._stop.is_set():
            ok, frame = self._cap.read()
            if not ok:
                time.sleep(0.005)
                continue
            with self._new_frame:
                self._frame = frame
                self._frame_id += 1
                self._new_frame.notify_all()
            count += 1
            elapsed = time.monotonic() - start
            if elapsed >= 1.0:
                self.fps = count / elapsed
                count, start = 0, time.monotonic()

    @staticmethod
    def _measure(frame):
        h, w = frame.shape[:2]
        center = frame[int(0.15 * h):int(0.85 * h), int(0.15 * w):int(0.85 * w)]
        small = cv2.resize(center, (160, 120), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        return float(np.median(gray)), float(np.mean(gray >= 250))

    def _exposure_loop(self):
        last_id, average, bad_since, last_update = 0, None, None, 0.0
        try:
            while not self._stop.is_set():
                with self._new_frame:
                    ready = self._new_frame.wait_for(
                        lambda: self._frame_id - last_id >= self.ANALYZE_EVERY,
                        timeout=0.1,
                    )
                    frame, frame_id = self._frame, self._frame_id

                switch = self._toggle.is_set()
                self._toggle.clear()

                # Toggle from custom auto back to camera auto
                if switch:
                    with self._control_lock:
                        if self.mode == "CUSTOM_AUTO":
                            self.set_mode(self.CAMERA_AUTO)
                            average = bad_since = None
                            continue

                if not ready:
                    continue
                last_id = frame_id

                level, clipped = self._measure(frame)
                average = level if average is None else 0.25 * level + 0.75 * average
                self.brightness = average
                now = time.monotonic()

                if self.mode == "CAMERA_AUTO":
                    bad = (
                        average < self.DARK
                        or average > self.BRIGHT
                        or clipped > self.CLIP_LIMIT
                    )
                    bad_since = (bad_since or now) if bad else None
                    if switch or (bad and now - bad_since >= self.BAD_SECONDS):
                        self._enter_custom()

                elif self.mode == "CUSTOM_AUTO" and now - last_update >= self.UPDATE_SECONDS:
                    last_update = now
                    error = math.log2(self.TARGET / max(average, 1))
                    if clipped > self.CLIP_LIMIT:
                        error = min(error, -0.5)
                    if abs(error) < 0.35:
                        continue
                    step = max(-0.25, min(0.25, 0.25 * error))

                    with self._control_lock:
                        if self.mode != "CUSTOM_AUTO":  # ROS may have changed it
                            continue
                        old_raw = round(self.exposure_us / 100)
                        self.exposure_us = min(
                            max(self.exposure_us * 2 ** step, self._min_us),
                            self._max_us,
                        )
                        new_raw = round(self.exposure_us / 100)
                        if new_raw != old_raw:
                            self._set("exposure_time_absolute", new_raw)

        except Exception as e:
            self.error = str(e)
            self.mode = "ERROR"
            print("Exposure control stopped:", e)


def demo():
    device = sys.argv[1] if len(sys.argv) > 1 else "/dev/video0"
    with AutoExposure(device) as cam:
        while True:
            frame = cam.read()
            for y, text in ((30, f"{cam.mode} brightness {cam.brightness:.0f}"),
                            (60, f"FPS {cam.fps:.1f}")):
                cv2.putText(frame, text, (15, y), cv2.FONT_HERSHEY_SIMPLEX,
                            0.7, (0, 255, 0), 2)
            cv2.imshow("Underwater camera", frame)
            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            if key == ord("a"):
                cam.toggle()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    demo()