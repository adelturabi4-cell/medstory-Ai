"""Language-independent educational cutaways. Time and particle counts are illustrative."""
from functools import lru_cache
from math import sin, pi, hypot

from PIL import Image, ImageDraw

SIZE = (1280, 515)
BACKGROUND = (4, 24, 33)
INSULIN = '#6af4df'
GLUCOSE = '#ffcb55'
FLUID = '#67deff'
BLOOD = '#fa655e'


def particle(draw, x, y, radius, color):
    draw.ellipse((x-radius, y-radius, x+radius, y+radius), fill=color)
    draw.ellipse((x-radius*.64, y-radius*.7, x-radius*.08, y-radius*.2), fill='#fff8e3')


def pipe(draw, path, width, color, edge):
    draw.line(path, fill=edge, width=width+6, joint='curve')
    draw.line(path, fill=color, width=width, joint='curve')
    draw.line([(x,y-width*.15) for x,y in path], fill=edge, width=2)


@lru_cache(maxsize=2)
def backdrop(shot):
    image = Image.new('RGB', SIZE, BACKGROUND)
    draw = ImageDraw.Draw(image)
    if shot == 'cellular':
        for y in range(515):
            shade = int(26 * abs(y-240)/275)
            draw.line((0,y,1280,y), fill=(7,51-shade,65-shade) if y<240 else (23,72-shade,82-shade))
        for x in range(10,1280,22):
            for side in (-1,1):
                y = 240+side*31
                draw.line((x-4,y,x-3,240+side*3),fill='#347b8b',width=4)
                draw.line((x+4,y,x+3,240+side*6),fill='#347b8b',width=4)
                particle(draw,x,y,9,'#77b6c9')
    else:
        draw.ellipse((196,88,522,414),fill='#123e50',outline='#76b5b9',width=5)
        pipe(draw, TUBULE, 37, '#84582f', '#edb96f')
        pipe(draw, BLOOD_PATH, 24, '#742f37', '#cb675e')
    return image


def smooth(t):
    t = min(1,max(0,t))
    return t*t*(3-2*t)


def cellular(frame):
    image = backdrop('cellular').copy()
    draw = ImageDraw.Draw(image)
    time = frame / 24
    # Insulin binds outside. The signal propagates inside to a transporter vesicle.
    draw.rounded_rectangle((345,195,395,283),22,fill='#236579',outline=INSULIN,width=3)
    for x in (340,400):
        draw.line((370,210,x,165,x,145),fill='#70cdba',width=13,joint='curve')
    particle(draw,370,65+99*smooth(time/1.1),15,INSULIN)
    for i in range(7):
        pos = i/6
        active = time > 1.1+pos*.8
        particle(draw,370+pos*320,288+82*sin(pos*pi),6,INSULIN if active else '#418498')
    arrival = smooth((time-1.8)/1.2)
    for x in (700,886):
        y = 387-147*arrival
        if arrival < 1:
            draw.ellipse((x-51,y-51,x+51,y+51),fill='#103347',outline='#83bdcd',width=3)
        draw.rounded_rectangle((x-34,y-42,x+34,y+42),16,fill='#103347')
        for dx in (-30,30):
            draw.rounded_rectangle((x+dx-17,y-49,x+dx+17,y+49),14,
                                   fill='#9269c5',outline='#d4b5ff',width=3)
        # Glucose crosses only after transporter insertion. No insulin crosses the membrane.
        for i in range(3):
            t = time-3-i*.72-(x-700)/600
            if t<0:
                py = 158-i*43
            elif t<1.9:
                py = 158+282*t/1.9
            else:
                continue
            particle(draw,x,py,12,GLUCOSE)
    if frame >= 136:
        return Image.blend(image,cellular(0),(frame-135)/9)
    return image


def curve(points):
    """Sample a smooth path through its control points."""
    result = []
    padded = [points[0], *points, points[-1]]
    for a,b,c,d in zip(padded,padded[1:],padded[2:],padded[3:]):
        for i in range(12):
            t = i/12
            result.append(tuple((2*y+(z-x)*t+(2*x-5*y+4*z-w)*t*t+
                                 (-x+3*y-3*z+w)*t**3)/2 for x,y,z,w in zip(a,b,c,d)))
    return result+[points[-1]]


TUBULE = curve([(505,245),(590,245),(635,145),(720,150),(740,234),(825,236),
                (840,148),(930,135),(949,243),(949,393),(1003,438),(1055,390),
                (1055,166),(1122,135),(1184,193),(1240,175)])
TUFT = curve([(220,245),(260,216),(262,161),(317,144),(337,196),(304,238),
              (330,285),(360,278),(365,176),(411,149),(451,179),(429,219),
              (387,236),(398,291),(450,263),(471,306),(421,346),(367,322),
              (323,362),(277,320),(263,274),(220,251)])
BLOOD_PATH = (curve([(24,241),(152,241),(220,245)])+TUFT+
              curve([(220,251),(160,326),(270,449),(490,451),(630,370),
                     (820,345),(880,284),(884,170),(946,82),(1160,83),(1260,68)]))


@lru_cache(maxsize=2)
def spaced_path(path):
    points = [path[0]]
    for (x,y),(a,b) in zip(path,path[1:]):
        steps = max(1,round(hypot(a-x,b-y)/2))
        points.extend((x+(a-x)*i/steps,y+(b-y)*i/steps) for i in range(1,steps+1))
    return points


def flow(draw, path, phase, count, radius, color):
    path = spaced_path(tuple(path))
    for i in range(count):
        index = int(((phase+i/count)%1)*(len(path)-1))
        particle(draw,*path[index],radius,color)


def filtration(frame):
    image = backdrop('filtration').copy()
    draw = ImageDraw.Draw(image)
    cycle = frame/144
    flow(draw,BLOOD_PATH,cycle,25,8,BLOOD)
    flow(draw,TUBULE,cycle,14,7,FLUID)
    # Small solutes and water cross into the capsule, then return from tubule to blood.
    for i in range(5):
        t = (cycle*3+i/5)%1
        particle(draw,430+81*t,216+29*t,6,FLUID)
        particle(draw,750+15*t,231+120*t,6,FLUID)
    return image


@lru_cache(maxsize=288)
def sequence(shot, frame):
    return cellular(frame) if shot == 'cellular' else filtration(frame)
