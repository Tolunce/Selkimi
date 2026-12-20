"""Offline inference for the installed Microsoft Florence-2 snapshot."""
import json
import os
from pathlib import Path
import sys

def snapshot():
    folder = Path.home()/".cache/huggingface/hub/models--microsoft--Florence-2-base/snapshots"
    return next((p.parent for p in folder.glob("*/model.safetensors")), None)

def infer(image_path, tag):
    os.environ["HF_HUB_OFFLINE"] = "1"
    from PIL import Image
    import torch
    from transformers import AutoModelForCausalLM, AutoProcessor
    folder = snapshot()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.float16 if device == "cuda" else torch.float32
    processor = AutoProcessor.from_pretrained(folder, local_files_only=True, trust_remote_code=True)
    model = AutoModelForCausalLM.from_pretrained(folder, local_files_only=True, trust_remote_code=True,
                                                  attn_implementation="eager", dtype=dtype).to(device).eval()
    with Image.open(image_path) as im:
        image = im.convert("RGB")
    batch = processor(text=tag, images=image, return_tensors="pt").to(device,dtype)
    with torch.inference_mode():
        ids = model.generate(**batch, max_length=model.config.text_config.max_position_embeddings, num_beams=1, do_sample=False, use_cache=False)
    return processor.batch_decode(ids, skip_special_tokens=True)[0].strip()

if __name__ == "__main__":
    try:
        print(json.dumps({"answer":infer(sys.argv[1],sys.argv[2])}))
    except Exception as exc:
        print(json.dumps({"error":str(exc)}))

