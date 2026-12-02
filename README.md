# BlackMamba Video Editor

Editor de video mínimo, rápido y no destructivo para cortar clips sin cargar un editor gigante.

## Enfoque

**WebUI-first**: el editor corre primero en el navegador local con Vite. Tauri/Rust queda como wrapper de escritorio opcional para integrar FFmpeg, filesystem nativo y builds instalables.

```text
Browser WebUI (localhost)
        |
        v
Playback + Timeline + IN/OUT
        |
        v
Edit Decision List (EDL)
        |
        +--> Web preview
        |
        `--> Tauri/Rust bridge --> FFmpeg --> Video final
```

## Objetivo V0

Abrir un video, reproducirlo, marcar IN/OUT, crear cortes y exportar el resultado.

## Principios

- El archivo original nunca se modifica.
- La timeline es la fuente de verdad.
- Los cortes son instrucciones, no cambios destructivos.
- La UI debe funcionar en navegador local sin depender de Tauri.
- Exportación con FFmpeg cuando corre con backend local/Tauri.
- Copia de streams cuando sea posible para evitar recomprimir.
- Estado de sesión serializable para autosave y recuperación.

## Ejecutar WebUI

```bash
npm install
npm run dev
```

Abrir la URL que imprime Vite, normalmente `http://localhost:5173`.

## Ejecutar como app de escritorio

```bash
npm install
npm run tauri dev
```

## Atajos iniciales

| Tecla | Acción |
|---|---|
| Space | Play / Pause |
| I | Marcar IN |
| O | Marcar OUT |
| Cmd/Ctrl + K | Crear corte |
| Delete | Eliminar segmento seleccionado |
| Cmd/Ctrl + Z | Undo |
| Cmd/Ctrl + Shift + Z | Redo |

## Modelo de sesión

```json
{
  "version": 1,
  "source": "video.mp4",
  "durationSeconds": 42.5,
  "inPoint": 3.2,
  "outPoint": 31.08,
  "cuts": [12.42, 18.2]
}
```

## Roadmap

### V0
- [x] WebUI local
- [x] Abrir video desde navegador
- [x] Preview
- [x] Timeline básica
- [x] Playhead
- [x] IN / OUT
- [ ] Cortes múltiples
- [ ] Undo / Redo
- [ ] Export FFmpeg

### V0.1
- [ ] Thumbnails en timeline
- [ ] Waveform de audio
- [ ] Zoom de timeline
- [ ] Autosave
- [ ] Recuperación de sesión

### Futuro
- [ ] Snap a beats
- [ ] Integración BlackMamba Deck
- [ ] Detección de silencios
- [ ] Marcadores y cues
- [ ] Automatización desde Grimorio

## Regla central

> Primero cortamos el pinche video. Luego dejamos que el editor crezca solo cuando el flujo real lo exija.

## Boceto de identidad facial y escenas 3D

El prototipo procesa una toma de una sola persona y una foto de referencia autorizada.
Puede recuperar el rostro de la misma modelo o aplicar otro rostro al movimiento de la toma.
Se ejecuta desde terminal. El MP4 resultante se puede abrir en la timeline del editor.

### Preparar y ejecutar en macOS

Requiere Python 3.11 y FFmpeg. Si faltan, instalar con `brew install python@3.11 ffmpeg`.

```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -r prototype/requirements.txt
.venv/bin/python prototype/face_frames.py toma.mp4 referencia.jpg runs/toma --fps 24
```

Usar una toma corta, con una cara visible y centrada, y una referencia bien iluminada.
MediaPipe localiza la malla facial y OpenCV deforma la textura de referencia por triángulos,
suaviza las posiciones entre cuadros consecutivos y compone dentro del contorno.
La geometría 2D del cuadro destino dirige el movimiento y puede arrastrar parte de sus proporciones.
El proceso trabaja a FPS constante y guarda originales, cuadros editados, un manifiesto
con tiempos y estado por cuadro, el primer recorte facial válido en RGBA y un MP4 con
el audio de entrada cuando existe. Los cuadros sin cara única o con problemas de
malla mantienen el original y quedan marcados para revisión. La CLI devuelve código 2
si ningún cuadro pudo editarse. El directorio de salida debe ser nuevo.

Es un primer paso para tomas frontales y giros leves. Pelo, manos, gafas, perfiles y
gestos fuertes requieren un sistema de oclusión y un modelo de geometría más robusto.
La boca y los ojos siguen el movimiento de la malla, con los píxeles disponibles en
la foto de referencia. Conviene revisar la secuencia en reproducción antes de exportar.

### Retoque puntual con Stable Diffusion

El adaptador usa la API local de [Stable Diffusion WebUI](https://github.com/Blackmvmba88/sixth-virtual-optimizer).
Para activarlo, el WebUI debe estar arrancado en localhost con `--api`, un checkpoint
cargado y el puerto 7860 disponible. El repositorio del WebUI incluye el código y requiere
pesos por separado. Empezar con una máscara PNG del mismo tamaño que el cuadro.
Negro conserva el original, blanco aplica el retoque y gris mezcla ambos.

```sh
.venv/bin/python prototype/sd_inpaint.py runs/toma/editados/000001.png mascara.png retoque.png \
  --prompt "soften the edge lighting, preserve facial details"
```

Usarlo para corregir bordes o luz en cuadros seleccionados. El adaptador recompone el
original fuera de la máscara. Dentro de la máscara, la difusión puede alterar los rasgos.
La transferencia facial y la escena 3D funcionan localmente sin ejecutar el WebUI.

### Montar el rostro en un personaje 3D

Con Blender instalado, tomar el recorte RGBA de la primera edición válida y generar
una escena editable con busto provisional, superficie facial curva con UV, textura
empaquetada, cámara, luces y un giro de cabeza con fotogramas clave.

```sh
/Applications/Blender.app/Contents/MacOS/Blender -b --python-exit-code 1 \
  --python prototype/blender_scene.py -- runs/toma/cara.png runs/toma/personaje.blend
```

Se guardan `personaje.blend` y una vista previa `personaje.png`. La escena usa metros,
Z hacia arriba y 24 fps. El rostro se mueve con el pivote de cabeza. La textura
corresponde a un cuadro y el busto es un marcador de escala y encuadre.

### De una toma a escenas completas

1. **Personaje.** Construir el contorno completo con referencias frontal, lateral y
   posterior. Modelar cabeza, pelo, cuerpo y vestuario en Blender, con UV y materiales
   propios. Fijar proporciones y usar la imagen facial como referencia de textura.
2. **Actuación.** Retargetear pose de cabeza, mirada y expresiones del clip a huesos y
   claves de forma. Añadir seguimiento de cuerpo y manos, máscaras de oclusión y
   revisión de tramos con pérdida de seguimiento.
3. **Plano.** Referenciar el mismo personaje en cada escena con identificador, versión,
   cámara, luz y rango de cuadros. Renderizar en secuencia PNG o EXR con alfa cuando
   haga falta componer sobre un fondo.
4. **Película.** Ensamblar planos en la timeline del editor, conservar cortes y audio
   como datos de sesión y producir el máster con FFmpeg. Validar sincronía, continuidad
   facial y estabilidad de máscaras al reproducir, además de revisar cuadros clave.

### Validación del boceto

La prueba local usa seis cuadros derivados de una foto, una referencia diferente y
una pista de audio de prueba. Se comprobó el flujo de composición, el MP4 con video y
audio, y el guardado y render de la escena Blender. Queda por probar continuidad con
actuación real y generación con un checkpoint cargado en Stable Diffusion.
