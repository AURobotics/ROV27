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
    # Image limits (brightness is 0-255)
    TARGET = 100          # brightness we aim for
    DARK, BRIGHT = 45, 175
    CLIP_LIMIT = 0.10     # max fraction of burned-out pixels
    BAD_SECONDS = 2.0     # how long before taking over

    # Control speed
    ANALYZE_EVERY = 5     # analyze one frame out of 5
    UPDATE_SECONDS = 0.5  # time between exposure changes

    # V4L2 values for this camera
    MANUAL, AUTO = 1, 3

    def __init__(self, device="/dev/video0", width=640, height=480, fps=30):
        self.device = device
        self.mode = "CAMERA_AUTO"   # or "CUSTOM_AUTO" / "ERROR"
        self.brightness = 0.0
        self.fps = 0.0              # measured frames per second
        self.error = None

        # Save the original settings so close() can restore them
        controls = self._v4l2("--list-ctrls")
        self._original_mode = self._parse(controls, "auto_exposure", "value")
        self._original_exp = self._parse(controls, "exposure_time_absolute", "value")

        # Exposure limits in microseconds (1 camera unit = 100 us).
        # Staying under the frame time keeps the frame rate up.
        low = self._parse(controls, "exposure_time_absolute", "min") * 100
        high = self._parse(controls, "exposure_time_absolute", "max") * 100
        self._min_us = max(200, low)
        self._max_us = min(16000, high, 0.85 * 1_000_000 / fps)

        self._cap = cv2.VideoCapture(device, cv2.CAP_V4L2)
        if not self._cap.isOpened():
            raise RuntimeError(f"Cannot open camera {device}")

        # Low latency: compressed video and the smallest buffer
        self._cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        self._cap.set(cv2.CAP_PROP_FPS, fps)
        self._cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        self._frame = None
        self._frame_id = 0
        self._read_id = 0
        self._new_frame = threading.Condition()
        self._toggle = threading.Event()
        self._stop = threading.Event()
        self._threads = []

        try:
            self._set("auto_exposure", self.AUTO)
            # Two threads, so slow camera commands never delay the video
            for job in (self._capture_loop, self._exposure_loop):
                thread = threading.Thread(target=job, daemon=True)
                thread.start()
                self._threads.append(thread)
        except Exception:
            self.close()
            raise

    # ---------------- public methods ----------------

    def read(self, timeout=3.0):
        """Wait for the next new frame and return the newest one."""
        with self._new_frame:
            if not self._new_frame.wait_for(
                    lambda: self._frame_id != self._read_id, timeout):
                raise RuntimeError("No frames from camera")
            self._read_id = self._frame_id
            return self._frame.copy()

    def toggle(self):
        """Switch between camera AE and custom AE."""
        self._toggle.set()

    def close(self):
        """Stop the threads and restore the original camera settings."""
        self._stop.set()
        for thread in self._threads:
            thread.join(timeout=5)
        if not any(thread.is_alive() for thread in self._threads):
            self._cap.release()
        try:
            self._set("auto_exposure", self.MANUAL)
            self._set("exposure_time_absolute", self._original_exp)
            self._set("auto_exposure", self._original_mode)
        except Exception as error:
            print("Could not restore camera settings:", error)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    # ---------------- camera commands ----------------

    def _v4l2(self, *args):
        return subprocess.run(["v4l2-ctl", "-d", self.device, *args],
                              capture_output=True, text=True,
                              check=True, timeout=3).stdout

    def _set(self, name, value):
        self._v4l2("--set-ctrl", f"{name}={int(value)}")

    @staticmethod
    def _parse(text, control, key):
        match = re.search(rf"^\s*{control}\b.*?\b{key}=(-?\d+)", text, re.M)
        if not match:
            raise RuntimeError(f"Camera does not support {control}")
        return int(match.group(1))

    # ---------------- background work ----------------

    def _capture_loop(self):
        count, start = 0, time.monotonic()
        while not self._stop.is_set():
            ok, frame = self._cap.read()
            if not ok:
                time.sleep(0.005)
                continue
            with self._new_frame:
                self._frame = frame        # old frames are dropped
                self._frame_id += 1
                self._new_frame.notify_all()

            # Update the FPS value once per second
            count += 1
            elapsed = time.monotonic() - start
            if elapsed >= 1.0:
                self.fps = count / elapsed
                count, start = 0, time.monotonic()

    @staticmethod
    def _measure(frame):
        """Brightness and burned-out fraction of the image center."""
        h, w = frame.shape[:2]
        center = frame[int(.15 * h):int(.85 * h), int(.15 * w):int(.85 * w)]
        small = cv2.resize(center, (160, 120), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        return float(np.median(gray)), float(np.mean(gray >= 250))

    def _exposure_loop(self):
        last_id = 0
        average = None
        bad_since = None
        last_update = 0.0
        exposure = None     # microseconds, only used in custom mode

        try:
            while not self._stop.is_set():
                with self._new_frame:
                    ready = self._new_frame.wait_for(
                        lambda: self._frame_id - last_id >= self.ANALYZE_EVERY,
                        timeout=0.1)
                    frame, frame_id = self._frame, self._frame_id

                switch = self._toggle.is_set()
                self._toggle.clear()

                if switch and self.mode == "CUSTOM_AUTO":
                    self._set("auto_exposure", self.AUTO)
                    self.mode = "CAMERA_AUTO"
                    average = bad_since = None
                    continue

                if not ready and not switch:
                    continue

                clipped = 0.0
                if ready:
                    last_id = frame_id
                    level, clipped = self._measure(frame)
                    average = level if average is None else \
                        0.25 * level + 0.75 * average    # smoothing
                    self.brightness = average

                now = time.monotonic()

                if self.mode == "CAMERA_AUTO":
                    bad = ready and (average < self.DARK
                                     or average > self.BRIGHT
                                     or clipped > self.CLIP_LIMIT)
                    bad_since = (bad_since or now) if bad else None

                    if switch or (bad and now - bad_since >= self.BAD_SECONDS):
                        self._set("auto_exposure", self.MANUAL)
                        # Reads the stored value (see note on takeover)
                        text = self._v4l2("--get-ctrl", "exposure_time_absolute")
                        raw = int(text.split(":")[1])
                        exposure = min(max(raw * 100, self._min_us), self._max_us)
                        self._set("exposure_time_absolute", round(exposure / 100))
                        self.mode = "CUSTOM_AUTO"

                elif ready and now - last_update >= self.UPDATE_SECONDS:
                    last_update = now
                    # Error in stops: +1 means we need twice the light
                    error = math.log2(self.TARGET / max(average, 1))
                    if clipped > self.CLIP_LIMIT:
                        error = min(error, -0.5)
                    if abs(error) < 0.35:       # close enough
                        continue
                    step = min(max(0.25 * error, -0.25), 0.25)
                    old_raw = round(exposure / 100)
                    exposure = min(max(exposure * 2 ** step, self._min_us),
                                   self._max_us)
                    if round(exposure / 100) != old_raw:
                        self._set("exposure_time_absolute", round(exposure / 100))

        except Exception as error:
            self.error = str(error)
            self.mode = "ERROR"
            print("Exposure control stopped:", error)


def demo():
    device = sys.argv[1] if len(sys.argv) > 1 else "/dev/video0"
    with AutoExposure(device) as cam:
        while True:
            frame = cam.read()
            cv2.putText(frame, f"{cam.mode}  brightness {cam.brightness:.0f}",
                        (15, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            cv2.putText(frame, f"FPS {cam.fps:.1f}",
                        (15, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            cv2.imshow("Underwater camera", frame)
            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            if key == ord("a"):
                cam.toggle()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    demo()