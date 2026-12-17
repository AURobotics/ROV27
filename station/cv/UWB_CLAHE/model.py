import torch
from torch import nn
import torch.nn.functional as F
from blocks import DepthwiseSeparableConv, ResidualRefinementBlock, DownBlock, UpBlock

class GlobalColorBranch(nn.Module):
    """Predicts per-channel gain/bias from global image context; initialized as identity."""
    def __init__(self, channels=24, hidden=32, max_gain_delta=0.35, max_bias=0.15):
        super().__init__()
        self.max_gain_delta = max_gain_delta
        self.max_bias = max_bias
        self.net = nn.Sequential(
            nn.Conv2d(3, hidden, 3, padding=1), nn.ReLU(inplace=True),
            nn.Conv2d(hidden, hidden, 3, padding=1), nn.ReLU(inplace=True),
            nn.AdaptiveAvgPool2d(1),
            nn.Flatten(),
            nn.Linear(hidden, 32), nn.ReLU(inplace=True),
            nn.Linear(32, 6)
        )
        nn.init.zeros_(self.net[-1].weight)
        nn.init.zeros_(self.net[-1].bias)

    def forward(self, x):
        # Work from a compact global descriptor; parameters are bounded for stability.
        small = F.adaptive_avg_pool2d(x, (32, 32))
        p = self.net(small)
        gain = 1.0 + self.max_gain_delta * torch.tanh(p[:, :3]).view(-1, 3, 1, 1)
        bias = self.max_bias * torch.tanh(p[:, 3:]).view(-1, 3, 1, 1)
        return x * gain + bias, gain, bias

class CorNet(nn.Module):
    """
    Lightweight Hybrid CorNet.
    Input/output: RGB float tensors in [0,1], shape Bx3xHxW.
    Residual prediction: output = clamp(input + global_delta + local_correction).
    """
    def __init__(self, base_ch=24, num_refine=2, global_branch=True,
                 space_to_depth=False, pad_mode="reflect", max_correction=0.35):
        super().__init__()
        self.global_branch_enabled = global_branch
        self.space_to_depth = space_to_depth
        self.pad_mode = pad_mode
        self.max_correction = max_correction
        in_ch = 12 if space_to_depth else 3
        self.global_color = GlobalColorBranch() if global_branch else None
        self.stem = DepthwiseSeparableConv(in_ch, base_ch)
        self.enc1 = nn.Sequential(ResidualRefinementBlock(base_ch), DownBlock(base_ch, base_ch * 2))
        self.enc2 = nn.Sequential(ResidualRefinementBlock(base_ch * 2), DownBlock(base_ch * 2, base_ch * 3))
        self.bottleneck = nn.Sequential(*[ResidualRefinementBlock(base_ch * 3) for _ in range(num_refine)])
        self.dec1 = UpBlock(base_ch * 3, base_ch * 2, base_ch * 2)
        self.dec2 = UpBlock(base_ch * 2, base_ch, base_ch)
        self.head = nn.Conv2d(base_ch, 3, 3, padding=1)
        nn.init.zeros_(self.head.weight)
        nn.init.zeros_(self.head.bias)

    def _pad(self, x):
        if not self.space_to_depth:
            return x, (0, 0, 0, 0)
        h, w = x.shape[-2:]
        ph, pw = h % 2, w % 2
        if ph or pw:
            mode = self.pad_mode if self.pad_mode != "zeros" else "constant"
            x = F.pad(x, (0, pw, 0, ph), mode=mode)
        b, c, h, w = x.shape
        x = F.pixel_unshuffle(x, 2)
        return x, (0, pw, 0, ph)

    def forward(self, x, return_aux=False):
        original = x
        z, pad = self._pad(x)
        s0 = self.stem(z)
        s1 = self.enc1(s0)
        s2 = self.enc2(s1)
        b = self.bottleneck(s2)
        d1 = self.dec1(b, s1)
        d2 = self.dec2(d1, s0)
        correction = self.max_correction * torch.tanh(self.head(d2))
        if self.space_to_depth:
            correction = F.interpolate(correction, size=(original.shape[-2] + pad[3],
                                                        original.shape[-1] + pad[1]),
                                    mode="bilinear", align_corners=False)
            correction = correction[..., :original.shape[-2], :original.shape[-1]]
        if self.global_color_enabled:
            globally_adjusted, gain, bias = self.global_color(original)
            global_delta = globally_adjusted - original
        else:
            gain = bias = None
            global_delta = torch.zeros_like(original)
        out = torch.clamp(original + global_delta + correction, 0.0, 1.0)
        if return_aux:
            return out, {"correction": correction, "global_delta": global_delta,
                        "gain": gain, "bias": bias}
        return out

    @property
    def global_color_enabled(self):
        return self.global_branch_enabled
