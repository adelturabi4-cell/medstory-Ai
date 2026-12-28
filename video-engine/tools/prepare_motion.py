"""Offline, language-neutral cutaways. Coordinates are illustrative, not clinical scales."""
from functools import lru_cache
from io import BytesIO
from math import sin, cos, pi, hypot
from pathlib import Path
import json
import sys
import time
from zipfile import ZipFile

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from physiology import TUBULE, BLOOD_PATH, smooth, curve, spaced_path

OUT = ROOT/'assets/asset_render_cache/library-v4'
SIZE = (1280, 515)
FPS = 24
TEAL = (48, 214, 195)
GOLD = (255, 177, 40)
LILAC = (165, 103, 237)
BLUE = (66, 189, 246)
RED = (208, 45, 42)


@lru_cache(maxsize=256)
def sphere(radius, color, opacity):
    """Rasterize a lit sphere using its surface normals and a fixed key light."""
    axis = np.linspace(-1, 1, radius*2+1)
    x,y = np.meshgrid(axis,axis)
    z = np.sqrt(np.maximum(0,1-x*x-y*y))
    light = np.maximum(0, -.43*x-.63*y+.65*z)
    specular = np.maximum(0,-.25*x-.36*y+.90*z)**28
    rgb = np.array(color)*(.29+.73*light[...,None]) + 104*specular[...,None]
    rgb += (1-z[...,None])**3 * np.array([40,82,92])
    alpha = np.clip((1-np.hypot(x,y))*radius+.5,0,1)*opacity
    return Image.fromarray(np.dstack((rgb,alpha)).clip(0,255).astype('uint8'))


class Camera:
    def __init__(self, angle=0, tilt=0):
        self.angle=angle
        self.tilt=tilt

    def project(self,x,y,z):
        x-=640
        y-=257
        u=x*cos(self.angle)+z*sin(self.angle)
        depth=z*cos(self.angle)-x*sin(self.angle)
        v=y*cos(self.tilt)-depth*sin(self.tilt)
        depth=depth*cos(self.tilt)+y*sin(self.tilt)
        scale=1700/(1700-depth)
        return 640+u*scale,257+v*scale,scale,depth

    def bead(self,image,point,radius,color,opacity=255):
        x,y,scale,_=self.project(*point)
        radius=max(2,round(radius*scale))
        sprite=sphere(radius,color,opacity)
        image.paste(sprite,(round(x)-radius,round(y)-radius),sprite)

    def tube(self,image,path,radius,color):
        """Sweep a circular cross section along a 3D centerline."""
        for a,b in zip(path,path[1:]):
            steps=max(1,round(np.linalg.norm(np.subtract(a,b))/(radius*.16)))
            for i in range(steps):
                point=tuple(x+(y-x)*i/steps for x,y in zip(a,b))
                self.bead(image,point,radius,color)


def background():
    image=Image.new('RGB',SIZE)
    draw=ImageDraw.Draw(image)
    for y in range(515):
        level=round(23*max(0,1-abs(y-240)/300))
        draw.line((0,y,1280,y),fill=(4,23+level,34+level))
    return image


@lru_cache(maxsize=4)
def membrane(variant):
    cam=Camera(.065 if variant else -.04,.19 if variant else .12)
    image=background()
    for z in range(-145,85,26):
        for x in range(-50,1350,25):
            if abs(x-365)<38 and abs(z)<42:
                continue
            for side in (-1,1):
                y=242+side*32
                cam.tube(image,[(x,y,z),(x+4,242+side*5,z-4)],4,(34,105,120))
                cam.bead(image,(x,y,z),12,(76,162,179))
    for x in (328,402):
        cam.tube(image,[(365,295,32),(365,207,32),(x,163,32),(x,137,32)],12,TEAL)
    cam.tube(image,[(365,205,32),(365,286,32)],22,(35,126,151))
    return image.filter(ImageFilter.GaussianBlur(.65)),cam


def cellular(t,variant):
    base,cam=membrane(variant)
    image=base.copy()
    # Ligand binding, intracellular signal, vesicle delivery and GLUT4 insertion.
    y=65+95*smooth(t/.16)
    for n in range(7):
        cam.bead(image,(365+14*cos(n),y+10*sin(n),49+8*sin(n*2)),9,TEAL)
    for i in range(9):
        f=i/8
        point=(365+310*f,290+82*sin(pi*f),33+25*sin(pi*f))
        cam.bead(image,point,7,TEAL if t>.16+.22*f else (34,91,104))
    for i,x in enumerate((690,890)):
        progress=smooth((t-.36-i*.07)/.21)
        y=389-147*progress
        if progress<1:
            cam.bead(image,(x,y,52),58,(87,169,189),int(95*(1-progress)))
        for dx in (-30,30):
            path=[(x+dx,y-45,60),(x+dx*.85,y,56),(x+dx,y+45,60)]
            cam.tube(image,path,18,LILAC)
        for j in range(4):
            crossing=(t-.58-i*.07-j*.065)/.19
            if crossing>=1:
                continue
            py=161-j*31 if crossing<0 else 161+270*crossing
            if crossing>=0:
                py-=j*31*(1-smooth(crossing*4))
            for k in range(6):
                theta=k*pi/3
                cam.bead(image,(x+8*cos(theta),py+8*sin(theta),80+3*sin(2*theta)),6,GOLD)
    return image


def depth(path, amplitude):
    return [(x,y,amplitude*sin(i*.08)) for i,(x,y) in enumerate(path)]


@lru_cache(maxsize=4)
def nephron(variant):
    cam=Camera(-.025 if variant else .025,.08 if variant else -.04)
    image=background()
    # The capsule is translucent. Blood and filtrate travel in separate channels.
    cam.bead(image,(352,250,-42),165,(62,156,184),105)
    tubule=depth(TUBULE,28)
    blood=depth(BLOOD_PATH,40)
    cam.tube(image,tubule,23,(205,142,63))
    cam.tube(image,[(x,y,z+15) for x,y,z in tubule],14,(107,74,50))
    cam.tube(image,blood,16,(159,41,42))
    cam.tube(image,[(x,y,z+10) for x,y,z in blood],10,(109,30,38))
    return image.filter(ImageFilter.GaussianBlur(.85)),cam


def travel(cam,image,path,phase,count,radius,color):
    path=spaced_path(tuple(path))
    for i in range(count):
        j=int(((phase+i/count)%1)*(len(path)-1))
        x,y=path[j]
        cam.bead(image,(x,y,54),radius,color)


def filtration(t,variant):
    base,cam=nephron(variant)
    image=base.copy()
    travel(cam,image,BLOOD_PATH,t*1.6,26,9,RED)
    travel(cam,image,TUBULE,t*1.15,14,7,BLUE)
    for i in range(5):
        f=(t*6+i/5)%1
        cam.bead(image,(430+80*f,216+29*f,70),6,BLUE)
        cam.bead(image,(752+16*f,236+115*f,69),6,BLUE)
    return image


@lru_cache(maxsize=4)
def arteries(system,variant):
    cam=Camera(.08 if variant else -.05,.1)
    image=background()
    # Generic arterial branching. The accompanying organ view provides anatomy.
    root=curve([(0,251),(200,250),(345,214),(475,251),(618,250)])
    branches=[]
    for side in (-1,1):
        branch=curve([(618,250),(744,250+side*74),(1002,250+side*104),(1270,250+side*150)])
        branches.append(branch)
    if system=='cerebral':
        branches.append(curve([(618,250),(775,250),(875,220),(1060,257),(1280,249)]))
    else:
        branches[0]=curve([(618,250),(740,161),(894,146),(1040,115),(1280,116)])
    for path in (root,*branches):
        pts=depth(path,42)
        cam.tube(image,pts,42 if path is root else 30,(188,62,46))
        cam.tube(image,[(x,y,z+23) for x,y,z in pts],29 if path is root else 21,(86,21,32))
    return image.filter(ImageFilter.GaussianBlur(.8)),cam,root,branches


def circulation(t,variant,system):
    base,cam,root,branches=arteries(system,variant)
    image=base.copy()
    phase=t*2.4
    if system=='coronary':
        phase+=.016*sin(t*18*pi)
    for i,branch in enumerate(branches):
        travel(cam,image,root+branch,phase+i*.07,7,13,RED)
        travel(cam,image,root+branch,phase+i*.11,10,5,TEAL)
    return image


def build(name,variant):
    path=OUT/f'{name}-{variant}.zip'
    if path.is_file():
        return
    start=time.perf_counter()
    frames=384 if name in ('cellular','filtration') else 240
    with ZipFile(path.with_suffix('.tmp'),'w') as archive:
        for i in range(frames):
            t=i/(frames-1)
            if name=='cellular':
                image=cellular(t,variant)
            elif name=='filtration':
                image=filtration(t,variant)
            else:
                image=circulation(t,variant,name)
            buffer=BytesIO()
            image.save(buffer,'JPEG',quality=94,subsampling=0)
            archive.writestr(f'{i:04d}.jpg',buffer.getvalue())
    path.with_suffix('.tmp').replace(path)
    print(path.name,frames,round(time.perf_counter()-start,2),flush=True)


if __name__=='__main__':
    for name in ('cellular','filtration','coronary','cerebral'):
        for variant in (0,1):
            build(name,variant)
