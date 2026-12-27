"""Find people in a picture and describe how each one looks. OpenVINO on the processor."""
from pathlib import Path

import cv2
import numpy as np
import openvino as ov

MODELS = Path(__file__).resolve().parents[2] / "models"
SIZE, MAX_PEOPLE = 416, 6


class People:
    def __init__(self):
        core = ov.Core()

        def load(name):
            return core.compile_model(core.read_model(MODELS / name), "CPU", {"PERFORMANCE_HINT": "LATENCY", "INFERENCE_NUM_THREADS": 4})
        self.finder, self.looker = load("yolox_nano.onnx"), load("person-reidentification-retail-0287.xml")
        grid, step = [], []
        for k in (8, 16, 32):
            y, x = np.mgrid[:SIZE // k, :SIZE // k]
            grid.append(np.stack([x, y], -1).reshape(-1, 2))
            step.append(np.full((grid[-1].shape[0], 1), k))
        self.grid, self.step = np.concatenate(grid), np.concatenate(step)

    def find(self, img, least=0.45):
        """[(x1, y1, x2, y2)] in pixels, biggest first."""
        h, w = img.shape[:2]
        k = min(SIZE / h, SIZE / w)
        pad = np.full((SIZE, SIZE, 3), 114, np.uint8)
        small = cv2.resize(img, (int(w * k), int(h * k)))
        pad[:small.shape[0], :small.shape[1]] = small
        o = self.finder([pad.transpose(2, 0, 1)[None].astype(np.float32)])[0][0]
        score = o[:, 4] * o[:, 5]
        on = score > least
        if not on.any():
            return []
        wh = np.exp(o[on, 2:4]) * self.step[on]
        xy = (o[on, :2] + self.grid[on]) * self.step[on] - wh / 2
        boxes, score = np.concatenate([xy, wh], 1) / k, score[on]
        out = []
        for i in np.array(cv2.dnn.NMSBoxes(boxes.tolist(), score.tolist(), least, 0.5)).flatten():
            x, y, bw, bh = boxes[i]
            b = max(0, int(x)), max(0, int(y)), min(w, int(x + bw)), min(h, int(y + bh))
            if b[2] - b[0] >= 16 and b[3] - b[1] >= 32:
                out.append(b)
        return sorted(out, key=lambda b: (b[0] - b[2]) * (b[3] - b[1]))[:MAX_PEOPLE]

    def look(self, img, b):
        crop = cv2.resize(img[b[1]:b[3], b[0]:b[2]], (128, 256))
        e = self.looker([crop.transpose(2, 0, 1)[None].astype(np.float32)])[0].reshape(-1)
        return e / (np.linalg.norm(e) + 1e-9)

    def __call__(self, img, depth=None, unit=0.001):
        h, w = img.shape[:2]
        return [{"box": (b[0] / w, b[1] / h, b[2] / w, b[3] / h), "px": b, "dist": distance(depth, b, unit),
                 "emb": self.look(img, b)} for b in self.find(img)]


def distance(depth, b, unit=0.001):
    """Metres to the person's chest area. Leans to the near side, so the wall behind does not count."""
    if depth is None:
        return None
    w, h = b[2] - b[0], b[3] - b[1]
    z = depth[b[1] + int(h * .2):b[1] + int(h * .65), b[0] + int(w * .3):b[0] + int(w * .7)]
    ok = z[z > 0]
    if ok.size < max(20, 0.1 * z.size):
        return None
    return round(float(np.percentile(ok, 35)) * unit, 2)
