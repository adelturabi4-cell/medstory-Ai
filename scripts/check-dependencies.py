from pathlib import Path
import sys
root = Path(__file__).resolve().parents[1]
name = sys.argv[1]
sys.path.insert(0,str(root/name))
if name=='medical-ai':
    import torch, medstory.experimental, tesserocr
    print("CUDA available", torch.cuda.is_available())
elif name=='video-engine':
    sys.path.insert(0,str(root/name/'src'))
    import service, azure_batch, azure.cognitiveservices.speech, video
    print("Encoder", video.encoder_options()[0])
else:
    import fastapi,sqlalchemy,httpx,dotenv
    print("Platform backend dependencies available")
