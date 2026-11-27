from pathlib import Path
import csv,io,json,os,uuid,zipfile
from fastapi import FastAPI,File,HTTPException,UploadFile
from fastapi.responses import FileResponse,HTMLResponse,StreamingResponse
from PIL import Image,UnidentifiedImageError
from backend.app.database import save_receipt,get_receipt,delete_receipt,initialize_database
from backend.app.image_security import validate_image_dimensions
from backend.app.image_processor import PreprocessConfig,load_image,preprocess_receipt,save_image
from backend.app.ocr_engine import extract_text,extract_text_with_confidence
from backend.app.receipt_parser import parse_receipt,validate_parsed_receipt

STORAGE_DIR=Path(os.environ.get("RECEIPT_STORAGE_DIR",str(Path(__file__).resolve().parents[2]/"backend")))
UPLOAD_DIR=STORAGE_DIR/"uploads"; OCR_READY_DIR=STORAGE_DIR/"ocr_ready"
UPLOAD_DIR.mkdir(parents=True,exist_ok=True); OCR_READY_DIR.mkdir(parents=True,exist_ok=True)
MAX_UPLOAD_BYTES=10*1024*1024; ALLOWED={"JPEG":{".jpg",".jpeg"},"PNG":{".png"}}
initialize_database()
app=FastAPI(title="SmartReceipt AI",description="Receipt scanning, OCR, validation and downloads",version="1.0.0")
def file_for(rid,kind):
 rec=get_receipt(rid)
 if not rec: raise HTTPException(404,"Receipt not found")
 name=rec["original_filename"] if kind=="original" else rec["processed_filename"]
 path=(UPLOAD_DIR if kind=="original" else OCR_READY_DIR)/name
 if not path.is_file(): raise HTTPException(404,"Image unavailable")
 return path
def csv_text(rec):
 out=io.StringIO(); w=csv.writer(out); w.writerow(["field","value"]); w.writerow(["receipt_id",rec["receipt_id"]]);w.writerow(["status",rec["status"]]);w.writerow(["created_at",rec["created_at"]])
 for k,v in rec["receipt"].items(): w.writerow([k,json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v])
 w.writerow(["ocr_text",rec["ocr_text"]]);w.writerow(["validation",json.dumps(rec["validation"],ensure_ascii=False)]);return out.getvalue()
@app.get("/",response_class=HTMLResponse)
def home(): return HTML
@app.get("/health")
def health(): return {"status":"healthy"}
@app.get("/api")
def api(): return {"message":"SmartReceipt AI API running","docs":"/docs"}
@app.post("/upload-receipt")
async def upload_receipt(file:UploadFile=File(...)):
 ext=Path(file.filename or "").suffix.lower()
 if ext not in {".jpg",".jpeg",".png"}: raise HTTPException(400,"Only JPG/JPEG and PNG files allowed")
 rid=str(uuid.uuid4()); original=UPLOAD_DIR/f"{rid}{ext}"; processed=OCR_READY_DIR/f"{rid}.png"
 try:
  size=0
  with original.open("wb") as dst:
   while chunk:=await file.read(1024*1024):
    size+=len(chunk)
    if size>MAX_UPLOAD_BYTES: raise HTTPException(413,"Image maximum is 10 MB")
    dst.write(chunk)
  if not size: raise HTTPException(400,"Empty upload")
  try:
   with Image.open(original) as im:
    fmt=im.format;w,h=im.size;validate_image_dimensions(w,h);im.verify()
  except ValueError as e: raise HTTPException(413,str(e)) from e
  except (UnidentifiedImageError,OSError,Image.DecompressionBombError): raise HTTPException(400,"Invalid image")
  if fmt not in ALLOWED or ext not in ALLOWED[fmt]: raise HTTPException(400,"Image format and extension must match")
  save_image(processed,preprocess_receipt(load_image(original),PreprocessConfig()))
  text=extract_text(processed)
  if not text.strip(): raise HTTPException(422,"No readable text detected")
  parsed=parse_receipt(text); validation=validate_parsed_receipt(parsed); words=extract_text_with_confidence(processed)
  confidence=round(sum(x["confidence"] for x in words)/len(words),2) if words else None
  review=validation["overall_status"]!="valid" or confidence is None or confidence<85
  status="review_required" if review else "success"; ocr={"average_confidence":confidence,"word_count":len(words),"review_required":review}
  save_receipt(receipt_id=rid,original_filename=original.name,processed_filename=processed.name,status=status,ocr_text=text,receipt=parsed,validation=validation,ocr=ocr)
  return {"message":"Receipt processed","status":status,"receipt_id":rid,"filename":original.name,"processed_filename":processed.name,"ocr_text":text,"receipt":parsed,"validation":validation,"ocr":ocr,"downloads":{"original":f"/receipts/{rid}/original","processed":f"/receipts/{rid}/processed","json":f"/receipts/{rid}/json","csv":f"/receipts/{rid}/csv","bundle":f"/receipts/{rid}/download"}}
 except HTTPException:
  original.unlink(missing_ok=True);processed.unlink(missing_ok=True);raise
 except (RuntimeError,FileNotFoundError) as e:
  original.unlink(missing_ok=True);processed.unlink(missing_ok=True);raise HTTPException(503,"OCR unavailable; check server configuration") from e
 except Exception as e:
  original.unlink(missing_ok=True);processed.unlink(missing_ok=True);raise HTTPException(500,"Unexpected receipt processing error") from e
 finally: await file.close()
@app.get("/receipts/{rid}/original")
def original(rid): p=file_for(rid,"original");return FileResponse(p,filename="receipt_original"+p.suffix)
@app.get("/receipts/{rid}/processed")
def processed(rid): return FileResponse(file_for(rid,"processed"),filename="receipt_processed.png")
@app.get("/receipts/{rid}/json")
def json_export(rid):
 rec=get_receipt(rid)
 if not rec: raise HTTPException(404,"Receipt not found")
 payload={k:rec[k] for k in ("receipt_id","status","ocr_text","receipt","validation","ocr","created_at")}
 return StreamingResponse(io.BytesIO(json.dumps(payload,indent=2,ensure_ascii=False).encode()),media_type="application/json",headers={"Content-Disposition":f'attachment; filename="receipt_{rid}.json"'})
@app.get("/receipts/{rid}/csv")
def csv_export(rid):
 rec=get_receipt(rid)
 if not rec: raise HTTPException(404,"Receipt not found")
 return StreamingResponse(io.BytesIO(csv_text(rec).encode("utf-8-sig")),media_type="text/csv",headers={"Content-Disposition":f'attachment; filename="receipt_{rid}.csv"'})
@app.get("/receipts/{rid}/download")
def bundle(rid):
 rec=get_receipt(rid)
 if not rec: raise HTTPException(404,"Receipt not found")
 a=file_for(rid,"original");b=file_for(rid,"processed");payload={k:rec[k] for k in ("receipt_id","status","ocr_text","receipt","validation","ocr","created_at")}
 mem=io.BytesIO()
 with zipfile.ZipFile(mem,"w",zipfile.ZIP_DEFLATED) as z:
  z.writestr("receipt.json",json.dumps(payload,indent=2,ensure_ascii=False));z.writestr("receipt.csv",csv_text(rec));z.writestr("ocr_text.txt",rec["ocr_text"]);z.write(a,"original_receipt"+a.suffix);z.write(b,"processed_receipt.png")
 mem.seek(0);return StreamingResponse(mem,media_type="application/zip",headers={"Content-Disposition":f'attachment; filename="receipt_{rid}.zip"'})
@app.delete("/receipts/{rid}")
def delete(rid):
 rec=get_receipt(rid)
 if not rec: raise HTTPException(404,"Receipt not found")
 for p in (UPLOAD_DIR/rec["original_filename"],OCR_READY_DIR/rec["processed_filename"]): p.unlink(missing_ok=True)
 if not delete_receipt(rid): raise HTTPException(500,"Deletion failed")
 return {"status":"deleted"}

HTML=r"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>SmartReceipt AI</title><style>
*{box-sizing:border-box}body{margin:0;background:#0b1020;color:#edf3ff;font:16px/1.5 system-ui}main{max-width:1100px;margin:auto;padding:30px 18px}.grid{display:grid;grid-template-columns:1fr 1fr;gap:18px}.card{background:#152138;border:1px solid #293953;border-radius:18px;padding:22px}.muted{color:#9eabc0}.drop{border:2px dashed #526783;border-radius:14px;padding:28px;text-align:center;cursor:pointer}.btn{display:inline-block;border:0;border-radius:10px;padding:12px 15px;margin:6px 4px 0 0;background:#70e0c0;color:#07131e;font-weight:700;text-decoration:none;cursor:pointer}.secondary{background:#2b3d56;color:#eef}.danger{background:#8b3444;color:white}.fields{display:grid;grid-template-columns:1fr 1fr;gap:10px}.field{background:#0b1525;border:1px solid #293953;border-radius:10px;padding:12px}.field small{display:block;color:#9eabc0;text-transform:capitalize}.pre{white-space:pre-wrap;overflow-wrap:anywhere;max-height:260px;overflow:auto;background:#0b1525;padding:14px;border-radius:10px}.hidden{display:none}.pill{padding:6px 10px;border-radius:99px;background:#263951}.good{background:#174b3c;color:#a6f5d8}.warn{background:#4a3821;color:#ffdf9b}@media(max-width:800px){.grid{grid-template-columns:1fr}.fields{grid-template-columns:1fr}}img{max-width:100%;border-radius:12px}
</style></head><body><main><h1>🧾 SmartReceipt AI</h1><p class="muted">Upload, scan, review and download your receipt.</p><div class="grid"><section class="card"><h2>Scan receipt</h2><p class="muted">JPG or PNG · 10 MB maximum</p><div class="drop" id="drop" tabindex="0" role="button">Drop an image here or click to select</div><input hidden type="file" id="file" accept=".jpg,.jpeg,.png,image/jpeg,image/png"><button class="btn secondary" id="choose">Choose image</button><button class="btn" id="scan" disabled>Scan</button><button class="btn danger" id="clear" disabled>Remove image ✕</button><div id="err" class="hidden"></div><div id="prev" class="hidden"><h3>Preview</h3><img id="preview"></div><p id="status" class="muted"></p></section><section class="card"><h2>Results</h2><div id="empty" class="muted">Results appear after scanning.</div><div id="result" class="hidden"><div id="badge"></div><div class="fields" id="fields"></div><h3>OCR text</h3><pre class="pre" id="ocr"></pre><h3>Validation</h3><pre class="pre" id="validation"></pre><div id="downloads"></div><button class="btn danger" id="del">Delete receipt and files</button></div></section></div><section id="processedCard" class="card hidden" style="margin-top:18px"><h2>Processed image</h2><img id="processed"></section><p class="muted">OCR can make mistakes; review extracted values before relying on them.</p></main><script>
const f=document.getElementById('file'),drop=document.getElementById('drop'),scan=document.getElementById('scan'),clearBtn=document.getElementById('clear');let selected=null,data=null,previewUrl=null;
function clearSelection(){selected=null;f.value='';scan.disabled=true;clearBtn.disabled=true;document.getElementById('prev').classList.add('hidden');document.getElementById('preview').removeAttribute('src');document.getElementById('err').classList.add('hidden');document.getElementById('status').textContent='';if(previewUrl){URL.revokeObjectURL(previewUrl);previewUrl=null}}
function pick(x){if(!x)return;if(!['image/png','image/jpeg'].includes(x.type)||x.size>10485760){clearSelection();document.getElementById('err').textContent='Invalid file. Choose a PNG or JPEG image under 10 MB. Your selection has been cleared so you can choose another.';document.getElementById('err').classList.remove('hidden');return}clearSelection();selected=x;scan.disabled=false;clearBtn.disabled=false;document.getElementById('prev').classList.remove('hidden');previewUrl=URL.createObjectURL(x);document.getElementById('preview').src=previewUrl;document.getElementById('err').classList.add('hidden')}\nclearBtn.onclick=clearSelection;
document.getElementById('choose').onclick=(e)=>{e.preventDefault();f.click()};drop.onclick=(e)=>{e.preventDefault();f.click()};drop.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();f.click()}};f.onchange=()=>pick(f.files[0]);drop.ondragover=e=>{e.preventDefault()};drop.ondrop=e=>{e.preventDefault();pick(e.dataTransfer.files[0])};
scan.onclick=async()=>{scan.disabled=true;document.getElementById('status').textContent='Uploading and processing…';try{let fd=new FormData();fd.append('file',selected);let r=await fetch('/upload-receipt',{method:'POST',body:fd}),d=await r.json();if(!r.ok)throw Error(d.detail||'Processing failed');data=d;render(d);document.getElementById('status').textContent='Scan complete'}catch(e){document.getElementById('err').textContent=e.message;document.getElementById('err').classList.remove('hidden');document.getElementById('status').textContent='Failed'}finally{scan.disabled=!selected}};
function render(d){document.getElementById('empty').classList.add('hidden');document.getElementById('result').classList.remove('hidden');document.getElementById('badge').innerHTML='<p><span class="pill '+(d.status==='success'?'good':'warn')+'">'+d.status+'</span> · Confidence '+(d.ocr.average_confidence??'—')+'%</p>';let keys=['bill_number','issue_date','guest_name','subtotal','cgst','sgst','igst','total','advance','final_payment','amount_paid','balance','round_off'];document.getElementById('fields').innerHTML=keys.map(k=>'<div class="field"><small>'+k.replaceAll('_',' ')+'</small><b>'+(d.receipt[k]??'—')+'</b></div>').join('');document.getElementById('ocr').textContent=d.ocr_text;document.getElementById('validation').textContent=JSON.stringify(d.validation,null,2);let choices=[['Download all (ZIP)',d.downloads.bundle],['JSON',d.downloads.json],['CSV',d.downloads.csv],['Original image',d.downloads.original],['Processed image',d.downloads.processed]];document.getElementById('downloads').innerHTML=choices.map(([t,u])=>'<a class="btn secondary" download href="'+u+'">'+t+'</a>').join('');document.getElementById('processedCard').classList.remove('hidden');document.getElementById('processed').src=d.downloads.processed;document.getElementById('del').onclick=async()=>{if(confirm('Delete the receipt, database record and images?')){let r=await fetch('/receipts/'+d.receipt_id,{method:'DELETE'});if(r.ok){document.getElementById('result').classList.add('hidden');document.getElementById('empty').classList.remove('hidden');document.getElementById('processedCard').classList.add('hidden');document.getElementById('status').textContent='Deleted'}}}}
</script></body></html>"""
