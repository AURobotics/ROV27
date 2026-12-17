import torch
from torch import nn
import torch.nn.functional as F

def conv3x3(in_ch, out_ch, stride=1, bias=False):
    return nn.Conv2d(in_ch, out_ch, 3, stride=stride, padding=1, bias=bias)

def _group_norm(channels):
    groups = min(8, channels)
    while channels % groups != 0:
        groups -= 1
    return nn.GroupNorm(groups, channels)

class DepthwiseSeparableConv(nn.Module):
    """Depthwise spatial filtering followed by pointwise channel mixing."""
    def __init__(self, in_ch, out_ch, stride=1, activation=True):
        super().__init__()
        layers = [
            nn.ReflectionPad2d(1),
            nn.Conv2d(in_ch, in_ch, 3, stride=stride, padding=0,
                    groups=in_ch, bias=False),
            _group_norm(in_ch),
            nn.Conv2d(in_ch, out_ch, 1, bias=False),
            _group_norm(out_ch),
        ]
        if activation:
            layers.append(nn.ReLU(inplace=True))
        self.block = nn.Sequential(*layers)

    def forward(self, x):
        return self.block(x)

class ChannelAttention(nn.Module):
    def __init__(self, channels, reduction=8):
        super().__init__()
        hidden = max(channels // reduction, 4)
        self.mlp = nn.Sequential(
            nn.Conv2d(channels, hidden, 1), nn.ReLU(inplace=True),
            nn.Conv2d(hidden, channels, 1)
        )
    def forward(self, x):
        a = self.mlp(F.adaptive_avg_pool2d(x, 1))
        m = self.mlp(F.adaptive_max_pool2d(x, 1))
        return x * torch.sigmoid(a + m)

class SpatialAttention(nn.Module):
    def __init__(self):
        super().__init__()
        self.pad = nn.ReflectionPad2d(3)
        self.conv = nn.Conv2d(2, 1, 7, padding=0, bias=False)
    def forward(self, x):
        avg = x.mean(dim=1, keepdim=True)
        mx = x.amax(dim=1, keepdim=True)
        return x * torch.sigmoid(self.conv(self.pad(torch.cat([avg, mx], dim=1))))

class CBAM(nn.Module):
    def __init__(self, channels):
        super().__init__()
        self.channel = ChannelAttention(channels)
        self.spatial = SpatialAttention()
    def forward(self, x):
        return self.spatial(self.channel(x))

class ResidualRefinementBlock(nn.Module):
    def __init__(self, channels, res_scale=0.2, attention=True):
        super().__init__()
        self.conv1 = DepthwiseSeparableConv(channels, channels)
        self.conv2 = DepthwiseSeparableConv(channels, channels, activation=False)
        self.attn = CBAM(channels) if attention else nn.Identity()
        self.res_scale = res_scale
    def forward(self, x):
        y = self.conv2(self.conv1(x))
        y = self.attn(y)
        return x + self.res_scale * y

class DownBlock(nn.Module):
    def __init__(self, in_ch, out_ch):
        super().__init__()
        self.block = nn.Sequential(
            DepthwiseSeparableConv(in_ch, out_ch, stride=2),
            ResidualRefinementBlock(out_ch)
        )
    def forward(self, x):
        return self.block(x)

class UpBlock(nn.Module):
    def __init__(self, in_ch, skip_ch, out_ch):
        super().__init__()
        self.reduce = DepthwiseSeparableConv(in_ch + skip_ch, out_ch)
        self.refine = ResidualRefinementBlock(out_ch)
    def forward(self, x, skip):
        x = F.interpolate(x, size=skip.shape[-2:], mode="bilinear", align_corners=False)
        return self.refine(self.reduce(torch.cat([x, skip], dim=1)))
