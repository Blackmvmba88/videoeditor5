"""Create a Blender shot with an RGBA face patch attached to a proxy head."""
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

texture_path, output_path = map(lambda arg: Path(arg).resolve(), sys.argv[sys.argv.index("--") + 1:])
bpy.ops.wm.read_factory_settings(use_empty=True)


def material(name, color):
    surface = bpy.data.materials.new(name)
    surface.diffuse_color = (*color, 1)
    surface.use_nodes = True
    surface.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = (*color, 1)
    return surface


def ellipsoid(name, location, scale, surface):
    bpy.ops.mesh.primitive_uv_sphere_add(location=location)
    shape = bpy.context.object
    shape.name = name
    shape.scale = scale
    shape.data.materials.append(surface)
    for polygon in shape.data.polygons:
        polygon.use_smooth = True
    return shape


def aim(obj, location):
    obj.rotation_euler = (Vector(location) - obj.location).to_track_quat("-Z", "Y").to_euler()


skin = material("Carcasa", (0.18, 0.25, 0.36))
body = material("Traje", (0.06, 0.12, 0.20))
bpy.ops.object.empty_add(location=(0, 0, 1.62))
head_pivot = bpy.context.object
head_pivot.name = "Pivote de cabeza"
head = ellipsoid("Cabeza proxy", (0, 0, 0), (0.34, 0.27, 0.43), skin)
head.parent = head_pivot
ellipsoid("Cuello", (0, 0, 1.22), (0.15, 0.15, 0.22), skin)
ellipsoid("Torso", (0, 0, 0.76), (0.61, 0.34, 0.5), body)

face = bpy.data.images.load(str(texture_path))
face.pack()
half_height = 0.30
half_width = min(0.28, half_height * face.size[0] / face.size[1])
mesh = bpy.data.meshes.new("Superficie facial UV")
vertices = []
quads = []
steps = 20
for row in range(steps + 1):
    for column in range(steps + 1):
        x = half_width * (2 * column / steps - 1)
        z = half_height * (2 * row / steps - 1)
        y = -0.27 * math.sqrt(max(0, 1 - (x / 0.34)**2 - (z / 0.43)**2)) - 0.009
        vertices.append((x, y, z))
        if row < steps and column < steps:
            index = row * (steps + 1) + column
            quads.append((index, index + 1, index + steps + 2, index + steps + 1))
mesh.from_pydata(vertices, [], quads)
mesh.update()
uv = mesh.uv_layers.new(name="Rostro")
for loop in mesh.loops:
    row, column = divmod(loop.vertex_index, steps + 1)
    uv.data[loop.index].uv = (column / steps, row / steps)
patch = bpy.data.objects.new("Textura facial", mesh)
bpy.context.collection.objects.link(patch)
patch.parent = head_pivot
texture_material = bpy.data.materials.new("Rostro RGBA")
texture_material.use_nodes = True
nodes = texture_material.node_tree.nodes
links = texture_material.node_tree.links
image_node = nodes.new("ShaderNodeTexImage")
image_node.image = face
shader = nodes.get("Principled BSDF")
links.new(image_node.outputs["Color"], shader.inputs["Base Color"])
links.new(image_node.outputs["Alpha"], shader.inputs["Alpha"])
mesh.materials.append(texture_material)

for frame, degrees in [(1, -12), (24, 12), (48, -12)]:
    head_pivot.rotation_euler.z = math.radians(degrees)
    head_pivot.keyframe_insert(data_path="rotation_euler", frame=frame)

scene = bpy.context.scene
scene.unit_settings.system = "METRIC"
scene.render.fps = 24
scene.frame_end = 48
scene.frame_set(24)
scene.render.engine = "CYCLES"
scene.cycles.samples = 8
scene.render.resolution_x = 640
scene.render.resolution_y = 480
scene.render.resolution_percentage = 100
scene.world = bpy.data.worlds.new("Estudio")
scene.world.color = (0.22, 0.22, 0.22)
bpy.ops.object.camera_add(location=(0.12, -4.2, 1.68))
scene.camera = bpy.context.object
aim(scene.camera, (0, 0, 1.17))
for location, energy, size in [((-2, -3, 4), 380, 3), ((2, 0.5, 3), 450, 2)]:
    bpy.ops.object.light_add(type="AREA", location=location)
    light = bpy.context.object
    light.data.energy = energy
    light.data.shape = "DISK"
    light.data.size = size
    aim(light, (0, 0, 1.4))

scene.render.image_settings.file_format = "PNG"
scene.render.filepath = str(output_path.with_suffix(".png"))
bpy.ops.wm.save_as_mainfile(filepath=str(output_path))
bpy.ops.render.render(write_still=True)
