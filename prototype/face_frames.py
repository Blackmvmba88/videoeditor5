"""Transfer a reference face onto frames using a tracked facial mesh."""
import argparse
import json
import subprocess
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np


def landmarks(mesh, image):
    result = mesh.process(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
    if not result.multi_face_landmarks:
        return None
    height, width = image.shape[:2]
    points = [(p.x * width, p.y * height) for p in result.multi_face_landmarks[0].landmark]
    return np.array(points, dtype=np.float32)


def triangulate(points, width, height):
    subdivision = cv2.Subdiv2D((0, 0, width, height))
    for x, y in points:
        subdivision.insert((float(x), float(y)))
    return [
        [int(np.argmin(np.linalg.norm(points - p, axis=1))) for p in triangle.reshape(3, 2)]
        for triangle in subdivision.getTriangleList()
    ]


def composite(reference, source, frame, target, triangles, outline):
    canvas = np.zeros_like(frame)
    for indices in triangles:
        origin = source[indices]
        destination = target[indices]
        x, y, width, height = cv2.boundingRect(destination)
        if abs(cv2.contourArea(destination)) < 0.5:
            continue
        local = destination - np.array([x, y], dtype=np.float32)
        transform = cv2.getAffineTransform(origin, local)
        warped = cv2.warpAffine(reference, transform, (width, height), borderMode=cv2.BORDER_REFLECT)
        region = canvas[y:y + height, x:x + width]
        triangle_mask = np.zeros((height, width), dtype=np.uint8)
        cv2.fillConvexPoly(triangle_mask, np.rint(local).astype(np.int32), 255)
        cv2.copyTo(warped, triangle_mask, region)
    mask = np.zeros(frame.shape[:2], dtype=np.uint8)
    cv2.fillConvexPoly(mask, cv2.convexHull(np.rint(target[outline]).astype(np.int32)), 255)
    x, y, width, height = cv2.boundingRect(mask)
    if x == 0 or y == 0 or x + width >= frame.shape[1] or y + height >= frame.shape[0]:
        raise ValueError("El rostro toca el borde del fotograma")
    blended = cv2.seamlessClone(canvas, frame, mask.copy(), (x + width // 2, y + height // 2), cv2.NORMAL_CLONE)
    blended[mask == 0] = frame[mask == 0]
    texture = cv2.cvtColor(canvas[y:y + height, x:x + width], cv2.COLOR_BGR2BGRA)
    texture[:, :, 3] = mask[y:y + height, x:x + width]
    return blended, texture


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clip", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("output", type=Path, help="Directorio nuevo")
    parser.add_argument("--fps", type=int, choices=range(1, 61), default=24)
    args = parser.parse_args()
    reference = cv2.imread(str(args.reference))
    if reference is None or not args.clip.is_file():
        parser.error("Se requieren un clip y una imagen de referencia válidos")

    outline = sorted({index for edge in mp.solutions.face_mesh.FACEMESH_FACE_OVAL for index in edge})
    with mp.solutions.face_mesh.FaceMesh(static_image_mode=True) as detector:
        source = landmarks(detector, reference)
    if source is None:
        parser.error("No se detectó una cara en la referencia")
    # Use vertices inside the face contour, excluding exterior landmarks.
    hull = cv2.convexHull(source[outline])
    indices = [i for i, p in enumerate(source) if i in outline or cv2.pointPolygonTest(hull, tuple(p), False) >= 0]
    source_mesh = source[indices].copy()
    ref_height, ref_width = reference.shape[:2]
    if np.any(source_mesh < 0) or np.any(source_mesh >= [ref_width, ref_height]):
        parser.error("La cara de referencia debe estar completa dentro de la imagen")
    triangles = triangulate(source_mesh, ref_width, ref_height)
    if not triangles:
        parser.error("No se pudo triangular el rostro de referencia")

    args.output.mkdir(parents=True, exist_ok=False)
    raw = args.output / "original"
    edited = args.output / "editados"
    raw.mkdir()
    edited.mkdir()
    subprocess.run([
        "ffmpeg", "-nostdin", "-v", "error", "-i", str(args.clip), "-map", "0:v:0",
        "-vf", f"fps={args.fps}", str(raw / "%06d.png"),
    ], check=True)
    previous = None
    records = []
    with mp.solutions.face_mesh.FaceMesh(max_num_faces=2) as tracker:
        for path in sorted(raw.glob("*.png")):
            frame = cv2.imread(str(path))
            result = tracker.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            status = "sin_rostro_unico"
            if result.multi_face_landmarks and len(result.multi_face_landmarks) == 1:
                height, width = frame.shape[:2]
                target = np.array([(p.x * width, p.y * height)
                                   for p in result.multi_face_landmarks[0].landmark], dtype=np.float32)
                if previous is not None:
                    target = 0.75 * target + 0.25 * previous
                try:
                    if np.any(target[indices] < 0) or np.any(target[indices] >= [width - 1, height - 1]):
                        raise ValueError("Hay puntos faciales fuera del área editable")
                    frame, texture = composite(reference, source_mesh, frame, target[indices], triangles,
                                               [indices.index(i) for i in outline])
                    if not (args.output / "cara.png").exists():
                        if not cv2.imwrite(str(args.output / "cara.png"), texture):
                            raise OSError("No se pudo guardar cara.png")
                    status = "editado"
                except (ValueError, cv2.error):
                    status = "revisar_borde_o_malla"
                previous = target if status == "editado" else None
            else:
                previous = None
            if not cv2.imwrite(str(edited / path.name), frame):
                raise OSError(f"No se pudo guardar {path.name}")
            records.append(dict(frame=path.name, seconds=(int(path.stem) - 1) / args.fps, status=status))
    (args.output / "fotogramas.json").write_text(
        json.dumps(dict(fps=args.fps, frames=records), indent=2) + "\n"
    )
    subprocess.run([
        "ffmpeg", "-nostdin", "-v", "error", "-framerate", str(args.fps),
        "-i", str(edited / "%06d.png"), "-i", str(args.clip),
        "-map", "0:v:0", "-map", "1:a:0?", "-c:v", "libx264",
        "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-shortest", str(args.output / "resultado.mp4"),
    ], check=True)
    count = sum(record["status"] == "editado" for record in records)
    print(f"{count}/{len(records)} fotogramas editados. Salida: {args.output}")
    return 0 if count else 2


if __name__ == "__main__":
    raise SystemExit(main())
