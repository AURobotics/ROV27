import cv2
import torch
import torch.nn as nn


class UNetDown(nn.Module):
    def __init__(self, in_size, out_size, bn=True):
        super().__init__()
        layers = [nn.Conv2d(in_size, out_size, 4, 2, 1, bias=False)]
        if bn:
            layers.append(nn.BatchNorm2d(out_size))
        layers.append(nn.LeakyReLU(0.2))
        self.model = nn.Sequential(*layers)

    def forward(self, x):
        return self.model(x)


class UNetUp(nn.Module):
    def __init__(self, in_size, out_size):
        super().__init__()
        self.model = nn.Sequential(
            nn.ConvTranspose2d(in_size, out_size, 4, 2, 1, bias=False),
            nn.BatchNorm2d(out_size),
            nn.ReLU(inplace=True),
        )

    def forward(self, x, skip):
        return torch.cat((self.model(x), skip), 1)


class GeneratorFunieGAN(nn.Module):
    def __init__(self):
        super().__init__()
        self.down1 = UNetDown(3, 32, bn=False)
        self.down2 = UNetDown(32, 128)
        self.down3 = UNetDown(128, 256)
        self.down4 = UNetDown(256, 256)
        self.down5 = UNetDown(256, 256, bn=False)
        self.up1 = UNetUp(256, 256)
        self.up2 = UNetUp(512, 256)
        self.up3 = UNetUp(512, 128)
        self.up4 = UNetUp(256, 32)
        self.final = nn.Sequential(
            nn.Upsample(scale_factor=2),
            nn.ZeroPad2d((1, 0, 1, 0)),
            nn.Conv2d(64, 3, 4, padding=1),
            nn.Tanh(),
        )

    def forward(self, x):
        d1 = self.down1(x)
        d2 = self.down2(d1)
        d3 = self.down3(d2)
        d4 = self.down4(d3)
        d5 = self.down5(d4)
        u1 = self.up1(d5, d4)
        u2 = self.up2(u1, d3)
        u3 = self.up3(u2, d2)
        u4 = self.up4(u3, d1)
        return self.final(u4)


class Enhancer:
    def __init__(self, weights, device=None):
        self.device = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
        self.net = GeneratorFunieGAN().to(self.device)
        self.net.load_state_dict(torch.load(weights, map_location=self.device))
        self.net.eval()

    @torch.no_grad()
    def enhance(self, frame):
        h, w = frame.shape[:2]
        rgb = cv2.cvtColor(cv2.resize(frame, (256, 256)), cv2.COLOR_BGR2RGB)
        x = torch.from_numpy(rgb).float().div(127.5).sub(1).permute(2, 0, 1).unsqueeze(0).to(self.device)
        y = self.net(x)[0].permute(1, 2, 0).add(1).mul(127.5).clamp(0, 255).byte().cpu().numpy()
        return cv2.resize(cv2.cvtColor(y, cv2.COLOR_RGB2BGR), (w, h))
