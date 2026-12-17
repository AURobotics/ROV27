"""
Underwater enhancement inference: Stage 1 (UWB + CLAHE) -> Stage 2 (CorNet).
Input and output: BGR uint8 frame of shape (H, W, 3), same size in and out.
"""

import cv2
import numpy as np
import torch
import torch.nn.functional as F

from model import CorNet
from UWB_CLAHE import underwater_white_balance, clahe_RGB


def stage1(frame_bgr):
    return clahe_RGB(underwater_white_balance(frame_bgr))


class Pipeline:
    def __init__(self, weights, device=None, amp=False, short_side=256, multiple=8,look=True, contrast=1.0, clip=1.5, cast=0.7, gamma=1.5, smooth=0.1):
        self.device = torch.device(
            device or ("cuda" if torch.cuda.is_available() else "cpu")
        )
        self.amp = bool(amp and self.device.type == "cuda")
        self.short_side = short_side
        self.multiple = multiple

        self.look = look          
        self.contrast = contrast  
        self.clip = clip          
        self.cast = cast          
        self.gamma = gamma        
        self.smooth = smooth      
        self._pstate = {}

        ckpt = torch.load(weights, map_location="cpu", weights_only=False)
        if isinstance(ckpt, dict) and "model" in ckpt:
            state = ckpt["model"]
            model_cfg = (ckpt.get("config") or {}).get("model", {})
        else:
            state, model_cfg = ckpt, {}

        self.net = CorNet(**model_cfg)
        self.net.load_state_dict(state)
        self.net.to(self.device).eval()
        del ckpt, state

        if self.device.type == "cuda":
            torch.backends.cudnn.benchmark = True  

        name = torch.cuda.get_device_name(0) if self.device.type == "cuda" else "cpu"
        print(f"Running on {name} | fp16 {self.amp}")

    def reset_post(self):
        self._pstate = {}

    def _ema(self, key, value):
        old = self._pstate.get(key)
        new = value if old is None else (1 - self.smooth) * old + self.smooth * value
        self._pstate[key] = new
        return new

    def _enhance(self, out_bgr):
        img = out_bgr.astype(np.float32) / 255.0
        sub = img[::4, ::4].reshape(-1, 3)
        valid = sub.max(1) > 0.06
        if valid.sum() > 100:
            sub = sub[valid]

        if self.cast > 0:
            mean = sub.mean(0)
            gain = mean.mean() / (mean + 1e-6)
            gain = self._ema("gain", 1.0 + self.cast * (gain - 1.0))
            img = np.clip(img * gain.astype(np.float32), 0, 1)

        if self.contrast > 0:
            lo, hi = np.percentile(sub, (self.clip, 100 - self.clip))
            lo, hi = self._ema("lo", lo), self._ema("hi", hi)
            stretched = np.clip((img - lo) / (hi - lo + 1e-6), 0, 1)
            img = (1 - self.contrast) * img + self.contrast * stretched

        if self.gamma != 1.0:
            lum = (img * np.array([0.114, 0.587, 0.299], np.float32)).sum(-1, keepdims=True)
            img = np.clip(img * (np.power(lum, self.gamma) / (lum + 1e-6)), 0, 1)

        return (img * 255.0 + 0.5).astype(np.uint8)



    def target_size(self, h, w):
        scale = self.short_side / min(h, w)
        return max(1, round(h * scale)), max(1, round(w * scale))

    def preprocess(self, frame):
        if (frame is None or frame.ndim != 3
                or frame.shape[2] != 3 or frame.dtype != np.uint8):
            raise ValueError("expected a BGR uint8 frame of shape (H, W, 3)")

        h, w = frame.shape[:2]
        s1 = stage1(frame)
        th, tw = self.target_size(h, w)
        interp = cv2.INTER_AREA if th * tw < h * w else cv2.INTER_CUBIC
        small = cv2.resize(s1, (tw, th), interpolation=interp)
        rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
        x = (torch.from_numpy(rgb).to(self.device)
            .permute(2, 0, 1).unsqueeze(0).float().div(255.0))
        ph, pw = (-th) % self.multiple, (-tw) % self.multiple
        if ph or pw:
            x = F.pad(x, (0, pw, 0, ph), mode="reflect")
        return x, (h, w, th, tw)

    def forward(self, x):
        with torch.autocast(device_type=self.device.type, dtype=torch.float16,
                            enabled=self.amp):
            return self.net(x)

    def postprocess(self, y, dims):
        h, w, th, tw = dims
        y = (y.float()[:, :, :th, :tw].clamp(0, 1).mul(255).round().byte()[0]
            .permute(1, 2, 0).cpu().numpy())
        out = cv2.cvtColor(np.ascontiguousarray(y), cv2.COLOR_RGB2BGR)
        if self.look:
            out = self._enhance(out)       
            out = cv2.resize(out, (w, h), interpolation=cv2.INTER_CUBIC)
        return out

    @torch.inference_mode()
    def process(self, frame):
        x, dims = self.preprocess(frame)
        y = self.forward(x)
        return self.postprocess(y, dims)

    def warmup(self, h, w, n=3):
        
        dummy = np.random.randint(0, 256, (h, w, 3), dtype=np.uint8)
        for _ in range(n):
            self.process(dummy)
        self.reset_post()