"""Deterministic software 3D preview for synthetic Filmtool scenes.

Uses a small orthographic/perspective projection and flat-shaded polygon
rasterization on Tk Canvas. It is a real-time illustrative preview, not a
physically accurate path tracer or measured hardware model.
"""
from __future__ import annotations

import math


def _rotate(point, yaw, pitch):
    x, y, z = point
    cy, sy = math.cos(yaw), math.sin(yaw)
    x, z = x * cy - z * sy, x * sy + z * cy
    cp, sp = math.cos(pitch), math.sin(pitch)
    return x, y * cp - z * sp, y * sp + z * cp


def _project(point, width, height, camera):
    x, y, z = point
    if camera == "perspective":
        focal = 520.0
        depth = max(1.0, focal + z * 105.0)
        scale = focal / depth
    else:
        scale = 1.0
    return width * 0.5 + x * 112.0 * scale, height * 0.51 - y * 112.0 * scale, z


def _box_faces(cx, cy, cz, sx, sy, sz, color, name):
    vertices = [(cx+dx*sx/2, cy+dy*sy/2, cz+dz*sz/2)
                for dx,dy,dz in ((-1,-1,-1),(1,-1,-1),(1,1,-1),(-1,1,-1),
                                 (-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1))]
    faces = ((0,1,2,3),(4,7,6,5),(0,4,5,1),(1,5,6,2),(2,6,7,3),(3,7,4,0))
    return [(tuple(vertices[i] for i in face), color, name) for face in faces]


def draw_scene(canvas, scene, time_seconds):
    """Draw a shaded, depth-sorted 3D assembly and camera framing guides."""
    canvas.delete("all")
    width, height = max(canvas.winfo_width(), 520), max(canvas.winfo_height(), 300)
    camera_name = scene["camera"]["name"]
    yaw, pitch = math.radians(32), math.radians(22)
    if camera_name in ("top_down", "orthographic"):
        yaw, pitch = math.radians(0 if camera_name == "top_down" else 32), math.radians(72 if camera_name == "top_down" else 12)
    elif camera_name == "cutaway":
        yaw, pitch = math.radians(42), math.radians(18)
    elif camera_name == "exploded":
        yaw, pitch = math.radians(38), math.radians(28)
    elif camera_name == "orbit":
        yaw += time_seconds * 0.45
    elif camera_name == "macro":
        yaw, pitch = math.radians(18), math.radians(12)
    elif camera_name == "establishing":
        yaw, pitch = math.radians(42), math.radians(24)

    faces = []
    # Circular base represented by layered octagonal rings and compartment blocks.
    for radius, thick, color, label in ((1.48,.22,"#263746","housing"),(1.16,.16,"#87939b","rotor")):
        points = [(math.cos(i*math.tau/12)*radius, -thick/2, math.sin(i*math.tau/12)*radius) for i in range(12)]
        top = [(x, thick/2, z) for x,_,z in points]
        for i in range(12):
            j=(i+1)%12
            faces.append(((top[i],top[j],points[j],points[i]),color,label))
        faces.append((tuple(top),color,label))
    angle = math.radians(time_seconds * 45.0)
    for i in range(8):
        a=angle+i*math.tau/8
        x,z=math.cos(a)*.78,math.sin(a)*.78
        faces.extend(_box_faces(x,.24,z,.42,.28,.42,"#aebbc4",f"compartment {i+1}"))
    # Rear display and hinged access lid; exploded view separates components.
    offset = .65 if camera_name == "exploded" else 0.0
    faces.extend(_box_faces(0,1.15+offset,-.78,.95,.48,.16,"#8fc9d8","display"))
    door_angle = min(1.0,max(0.0,(time_seconds-1.0)/1.0)) if scene["scenario"]=="mechanical_access" else 0.08
    lid_y = 1.45 + door_angle*.48 + offset
    faces.extend(_box_faces(0,lid_y,-.78,.98,.12,.94,"#40586a","access lid"))
    # Camera and lighting transform.
    transformed=[]
    for vertices,color,label in faces:
        rotated=[_rotate(v,yaw,pitch) for v in vertices]
        projected=[_project(v,width,height,scene["camera"]["projection"]) for v in rotated]
        depth=sum(p[2] for p in rotated)/len(rotated)
        transformed.append((depth,projected,color,label,rotated))
    transformed.sort(key=lambda item:item[0])
    light=(-.35,.82,-.45)
    for _,projected,base,label,rotated in transformed:
        if len(projected)<3: continue
        a,b,c=rotated[:3]
        u=tuple(b[i]-a[i] for i in range(3)); v=tuple(c[i]-a[i] for i in range(3))
        normal=(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0])
        norm=math.sqrt(sum(n*n for n in normal)) or 1
        intensity=.34+.66*abs(sum(normal[i]*light[i] for i in range(3))/norm)
        rgb=tuple(int(int(base[k:k+2],16)*intensity) for k in (1,3,5))
        fill="#"+"".join(f"{max(0,min(255,n)):02x}" for n in rgb)
        canvas.create_polygon(*[coord for p in projected for coord in p[:2]],
                              fill=fill,outline="#d4e0e8",width=1)
    # Emissive status beacon and restrained ground plane.
    bx,by,_=_project(_rotate((0,1.88,0),yaw,pitch),width,height,scene["camera"]["projection"])
    scenario=scene["scenario"]
    beacon="#ef6262" if scenario=="sensor_failure" else "#ffad42" if scenario in ("environmental_warning","unauthorized_action") else "#55d68b"
    canvas.create_oval(bx-10,by-10,bx+10,by+10,fill=beacon,outline="#f8fafc",width=2)
    canvas.create_text(16,14,anchor="nw",fill="#cbd5e1",
                       text=f"SOFTWARE 3D PREVIEW  ·  {camera_name.upper()}  ·  {scene['scenario'].upper()}")
    canvas.create_text(width-14,height-14,anchor="se",fill="#94a3b8",
                       text="Illustrative geometry · flat-shaded · no hardware")
