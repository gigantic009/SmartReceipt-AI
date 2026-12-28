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


@app.middleware("http")
async def privacy_security_headers(request, call_next):
    """Security headers and cache controls for receipt data and exports."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Content-Security-Policy", "default-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'")
    if request.url.path.startswith("/receipts/") or request.url.path == "/upload-receipt":
        response.headers["Cache-Control"] = "no-store, private"
        response.headers["Pragma"] = "no-cache"
    return response


@app.get("/privacy", response_class=HTMLResponse)
def privacy_notice():
    """A product-specific transparency notice; update it when providers/data flows change."""
    return HTMLResponse(content="""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SmartReceipt AI — Privacy Notice</title></head><body>
<main><h1>SmartReceipt AI Privacy Notice</h1>
<p>SmartReceipt AI accepts receipt images to perform image preprocessing and OCR, then stores the original and processed image, OCR text, extracted fields, validation results and processing metadata in its configured storage and SQLite database.</p>
<h2>Purpose and minimization</h2><p>Receipt information is processed only to provide scanning, extraction, validation and download features. Avoid uploading receipts containing information not needed for this task.</p>
<h2>External processing</h2><p>The current application uses its configured OCR and hosting environment. Operators must disclose any added third-party OCR, AI, analytics or storage provider, including what data it receives and its retention terms.</p>
<h2>Retention and deletion</h2><p>Records remain in configured storage until deleted by the receipt deletion feature or by an operator's documented retention process. The DELETE /receipts/{receipt_id} endpoint removes the stored record and associated image files. Backups and hosting-level copies may have separate retention periods.</p>
<h2>Security and limitations</h2><p>Receipt contents may contain personal or financial information. This application is a portfolio project and is not a certified financial or privacy product. Do not upload sensitive real receipts to a public demo. OCR results can be incorrect and require human review.</p>
<h2>Contact</h2><p>For privacy questions, contact the operator responsible for the deployment.</p>
<p>This notice is informational and must be reviewed for the actual deployment and applicable law. It is not legal advice or a compliance certification.</p><p><a href="/">Return to app</a></p></main></body></html>""")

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
(()=> {
"use strict";
const fileInput=document.getElementById("file");
const dropZone=document.getElementById("drop");
const chooseBtn=document.getElementById("choose");
const scanBtn=document.getElementById("scan");
const clearBtn=document.getElementById("clear");
const errBox=document.getElementById("err");
const statusBox=document.getElementById("status");
let selectedFile=null,previewURL=null;
function showError(message){errBox.textContent=message;errBox.classList.remove("hidden")}
function resetSelection(){selectedFile=null;fileInput.value="";scanBtn.disabled=true;clearBtn.disabled=true;document.getElementById("prev").classList.add("hidden");document.getElementById("preview").removeAttribute("src");errBox.classList.add("hidden");statusBox.textContent="";if(previewURL){URL.revokeObjectURL(previewURL);previewURL=null}}
function chooseFile(){fileInput.click()}
function acceptFile(file){if(!file)return;resetSelection();if(!["image/png","image/jpeg"].includes(file.type)){showError("Unsupported format. Please choose JPG or PNG.");return}if(file.size>10*1024*1024){showError("File is larger than 10 MB. Please choose a smaller image.");return}selectedFile=file;previewURL=URL.createObjectURL(file);document.getElementById("preview").src=previewURL;document.getElementById("prev").classList.remove("hidden");scanBtn.disabled=false;clearBtn.disabled=false;statusBox.textContent="Image ready to scan."}
chooseBtn.addEventListener("click",chooseFile);
dropZone.addEventListener("click",chooseFile);
dropZone.addEventListener("keydown",e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();chooseFile()}});
fileInput.addEventListener("change",()=>acceptFile(fileInput.files&&fileInput.files[0]));
dropZone.addEventListener("dragover",e=>{e.preventDefault();dropZone.classList.add("drag")});
dropZone.addEventListener("dragleave",()=>dropZone.classList.remove("drag"));
dropZone.addEventListener("drop",e=>{e.preventDefault();dropZone.classList.remove("drag");acceptFile(e.dataTransfer&&e.dataTransfer.files&&e.dataTransfer.files[0])});
clearBtn.addEventListener("click",resetSelection);
scanBtn.addEventListener("click",async()=>{if(!selectedFile)return;scanBtn.disabled=true;statusBox.textContent="Uploading and processing…";errBox.classList.add("hidden");try{const fd=new FormData();fd.append("file",selectedFile);const response=await fetch("/upload-receipt",{method:"POST",body:fd});const result=await response.json();if(!response.ok)throw new Error(result.detail||"Processing failed");renderResult(result);statusBox.textContent="Scan complete"}catch(error){showError(error.message||"Upload failed");statusBox.textContent="Upload failed"}finally{scanBtn.disabled=!selectedFile}});
function renderResult(d){
 const get=id=>document.getElementById(id);
 get("empty").classList.add("hidden");
 get("result").classList.remove("hidden");
 const badge=document.createElement("p");
 const status=document.createElement("span");
 status.className="pill "+(d.status==="success"?"good":"warn");
 status.textContent=String(d.status||"unknown");
 badge.append(status,document.createTextNode(" · Confidence "+String(d.ocr?.average_confidence??"—")+"%"));
 get("badge").replaceChildren(badge);
 const keys=["bill_number","issue_date","guest_name","subtotal","cgst","sgst","igst","total","advance","final_payment","amount_paid","balance","round_off"];
 const fieldNodes=keys.map(key=>{
  const field=document.createElement("div");field.className="field";
  const label=document.createElement("small");label.textContent=key.replaceAll("_"," ");
  const value=document.createElement("b");value.textContent=String(d.receipt?.[key]??"—");
  field.append(label,value);return field;
 });
 get("fields").replaceChildren(...fieldNodes);
 get("ocr").textContent=String(d.ocr_text||"");
 get("validation").textContent=JSON.stringify(d.validation,null,2);
 const links=[["Download all (ZIP)",d.downloads.bundle],["JSON",d.downloads.json],["CSV",d.downloads.csv],["Original image",d.downloads.original],["Processed image",d.downloads.processed]];
 const linkNodes=links.map(([label,url])=>{
  const link=document.createElement("a");link.className="btn secondary";link.download=true;
  link.textContent=label;
  if(typeof url==="string" && url.startsWith("/receipts/")) link.href=url;
  return link;
 });
 get("downloads").replaceChildren(...linkNodes);
 get("processedCard").classList.remove("hidden");
 get("processed").src=d.downloads.processed;
 get("del").onclick=async()=>{
  if(!confirm("Delete receipt and stored files?"))return;
  const response=await fetch("/receipts/"+encodeURIComponent(d.receipt_id),{method:"DELETE",credentials:"same-origin"});
  if(response.ok){
   get("result").classList.add("hidden");get("empty").classList.remove("hidden");
   get("processedCard").classList.add("hidden");statusBox.textContent="Receipt deleted.";
  }else showError("Deletion failed.");
 };
}
})();
</script></body></html>"""
