"""Synthetic OCR fixtures only. No NHANES rows, identifiers or dates."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from medstory.documents import read_document
from medstory.labs import analyze_report

PANELS = {
    "chemistry": ["Fasting glucose 103 mg/dL", "HbA1c 5.8%", "Serum creatinine 1.2 mg/dL",
                  "Urine albumin creatinine ratio 22 mg/g"],
    "lipids": ["Total cholesterol 180 mg/dL", "HDL cholesterol 52 mg/dL",
               "LDL cholesterol 95 mg/dL", "Triglycerides 145 mg/dL"],
    "blood": ["Hemoglobin 13.2 g/dL","Hematocrit 40%","Platelets 240 1000 cells/uL",
              "hs-Troponin T (Roche) 12 ng/L"],
}


def main():
    folder = Path("data/synthetic_labs")
    folder.mkdir(exist_ok=True)
    for name,lines in PANELS.items():
        img = Image.new("RGB",(1500,620),"white")
        draw = ImageDraw.Draw(img)
        draw.text((60,40),"SYNTHETIC OCR TEST - FICTIONAL VALUES",fill="black",
                  font=ImageFont.truetype("arialbd.ttf",44))
        for i,line in enumerate(lines):
            draw.text((60,150+95*i),line,fill="black",font=ImageFont.truetype("arial.ttf",48))
        path = folder/f"synthetic_{name}.png"
        img.save(path)
        text = read_document(path.read_bytes(),"en")[0]["text"]
        results = analyze_report(text)
        print(name, len(results), [r["text"] for r in results])
        assert [r["text"] for r in results] == lines


if __name__=="__main__":
    main()
