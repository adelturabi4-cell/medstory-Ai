"""Frozen OCR baseline for comparison with the original two-scale reader."""
from PIL import ImageOps
from tesserocr import PyTessBaseAPI, PSM

from medstory.documents import TESSDATA
from medstory.laboratory import layout_rows


def tess(image, lang, mode, folder=TESSDATA):
    with PyTessBaseAPI(path=str(folder),lang=lang,psm=mode) as api:
        api.SetImage(ImageOps.grayscale(image))
        text = api.GetUTF8Text()
        confidence = api.MeanTextConf() if text.strip() else None
        words = []
        for line in api.GetTSVText(0).splitlines():
            fields = line.split("\t")
            if len(fields)==12 and fields[0]=="5" and fields[11].strip():
                x,y,w,h = map(int,fields[6:10])
                words.append((x,y,x+w,y+h,fields[11]))
        return text,confidence,layout_rows(text,words)


def original(image,language,pdf=True):
    lang = {"en":"eng","ar":"ara","mixed":"ara+eng"}[language]
    mode = PSM.SINGLE_BLOCK if language=="ar" else PSM.AUTO
    text,score,rows = tess(image,lang,mode)
    if language=="ar" and not text.strip():
        text,score,rows = tess(image,lang,PSM.AUTO)
    if language=="ar" and pdf:
        small = image.resize((round(image.width*2/3),round(image.height*2/3)))
        alt,conf,boxes = tess(small,lang,mode)
        if not alt.strip():
            alt,conf,boxes = tess(small,lang,PSM.AUTO)
        if conf and conf>=max(80,(score or 0)-2) and (
                len(alt.split())>len(text.split()) or
                len(alt.split())==len(text.split()) and conf>(score or 0)):
            return alt,conf,boxes
    return text,score,rows
