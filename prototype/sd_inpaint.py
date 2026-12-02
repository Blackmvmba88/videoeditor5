"""Retouch a single frame through the local Stable Diffusion WebUI API."""
import argparse
import base64
import json
from pathlib import Path
from urllib.request import HTTPRedirectHandler, Request, build_opener

import cv2
import numpy as np


class LocalOnly(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frame", type=Path)
    parser.add_argument("mask", type=Path, help="PNG en escala de grises, blanco donde editar")
    parser.add_argument("output", type=Path, help="PNG nuevo")
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--port", type=int, default=7860)
    args = parser.parse_args()
    frame = cv2.imread(str(args.frame))
    mask = cv2.imread(str(args.mask), cv2.IMREAD_GRAYSCALE)
    if frame is None or mask is None or mask.shape != frame.shape[:2] or not mask.any():
        parser.error("La máscara debe ser legible, tener píxeles activos y medir lo mismo que el fotograma")
    if args.output.suffix.lower() != ".png" or args.output.exists():
        parser.error("La salida debe ser un PNG nuevo")
    height, width = mask.shape
    payload = dict(
        init_images=[base64.b64encode(args.frame.read_bytes()).decode("ascii")],
        mask=base64.b64encode(args.mask.read_bytes()).decode("ascii"),
        width=width, height=height, inpaint_full_res=True, mask_blur=4,
        denoising_strength=0.22, steps=20, seed=42, prompt=args.prompt,
    )
    request = Request(
        f"http://127.0.0.1:{args.port}/sdapi/v1/img2img",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with build_opener(LocalOnly()).open(request, timeout=180) as response:
        image = json.load(response)["images"][0]
    raw = base64.b64decode(image.rsplit(",", 1)[-1])
    generated = cv2.imdecode(np.frombuffer(raw, dtype=np.uint8), cv2.IMREAD_COLOR)
    if generated is None or generated.shape != frame.shape:
        raise ValueError("El WebUI devolvió una imagen de dimensiones diferentes")
    weight = mask[:, :, None] / 255.0
    merged = np.rint(frame * (1 - weight) + generated * weight).astype(np.uint8)
    ok, png = cv2.imencode(".png", merged)
    if not ok:
        raise OSError("No se pudo codificar el resultado")
    with args.output.open("xb") as output:
        output.write(png.tobytes())


if __name__ == "__main__":
    main()
