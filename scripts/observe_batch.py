"""Generate one image-only observation per ready image; each row retains its source hash."""
import argparse, csv, hashlib, json, os, time
from pathlib import Path
from PIL import Image, ImageOps
import torch
from transformers import AutoProcessor, AutoModelForVision2Seq

PROMPT="Describe the visible layout of the ground and its edges in one short sentence. Describe only what you see. If the image is unclear, say unclear."

def sha(path):
    with Path(path).open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()

def run(model_dir, manifest, output, batch_size=8):
    with Path(manifest).open(encoding="utf-8-sig",newline="") as f: rows=list(csv.DictReader(f))
    seen={}
    if output.exists():
        for line in output.read_text(encoding="utf8").splitlines():
            if line.strip():
                r=json.loads(line); seen[(r["id"],r.get("input_sha256"))]=r
    output.parent.mkdir(parents=True,exist_ok=True)
    weights=sha(Path(model_dir)/"model.safetensors")
    if weights!="d05b567eeaf534e83d375551f068ed57b5f52d37c657197f644af5ef9db091a2": raise ValueError("unexpected visual model revision")
    device="cuda" if torch.cuda.is_available() else "cpu"
    dtype=torch.bfloat16 if device=="cuda" and torch.cuda.is_bf16_supported() else torch.float32
    p=AutoProcessor.from_pretrained(model_dir,local_files_only=True)
    p.image_processor.do_image_splitting=False
    p.tokenizer.padding_side="left"
    m=AutoModelForVision2Seq.from_pretrained(model_dir,torch_dtype=dtype,attn_implementation="eager",local_files_only=True).to(device).eval()
    prompt=p.apply_chat_template([{"role":"user","content":[{"type":"image"},{"type":"text","text":PROMPT}]}],add_generation_prompt=True,tokenize=False)
    def predict(items):
        t=time.perf_counter(); images=[]
        for row,path,digest in items:
            with Image.open(path) as f:
                im=ImageOps.exif_transpose(f).convert("RGB")
                im.thumbnail((640,640)); images.append([im])
        x=p(text=[prompt]*len(items),images=images,padding=True,return_tensors="pt")
        x={k:v.to(device=device,dtype=dtype) if v.is_floating_point() else v.to(device=device) for k,v in x.items()}
        with torch.inference_mode():
            y=m.generate(**x,do_sample=False,max_new_tokens=28)
        texts=p.batch_decode(y[:,x["input_ids"].shape[1]:],skip_special_tokens=True)
        elapsed=round(time.perf_counter()-t,3)
        return [{"id":r["id"],"figure_id":r.get("figure_id"),"input_sha256":h,"visual_hypothesis":cap.strip(),"model_sha256":weights,
                 "batch_seconds":elapsed,"batch_size":len(items),"status":"ok"} for (r,_,h),cap in zip(items,texts)]
    def attempt(items):
        try:return predict(items)
        except Exception as e:
            if len(items)==1:
                r,_,h=items[0];return [{"id":r["id"],"figure_id":r.get("figure_id"),"input_sha256":h,"status":"error","error":str(e)[:500]}]
            if torch.cuda.is_available(): torch.cuda.empty_cache()
            mid=len(items)//2
            return attempt(items[:mid])+attempt(items[mid:])
    todo=[]
    for row in rows:
        path=Path(row["local_path"])
        if not path.is_file(): continue
        h=sha(path)
        if seen.get((row["id"],h),{}).get("status")!="ok":todo.append((row,path,h))
    with output.open("a",encoding="utf8") as f:
        for i in range(0,len(todo),batch_size):
            for result in attempt(todo[i:i+batch_size]): f.write(json.dumps(result,ensure_ascii=False)+"\n")
            f.flush()
            if i%(batch_size*10)==0:print("processed",min(i+batch_size,len(todo)),"of",len(todo),flush=True)
if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--model",required=True);ap.add_argument("--images",required=True);ap.add_argument("--out",required=True,type=Path)
    args=ap.parse_args()
    run(args.model,args.images,args.out)
