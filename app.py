"""Markdown Conversion API — with auth, rate-limit, ready to monetize."""
import hashlib, hmac, json, os, secrets, tempfile, time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, UploadFile, File, Form, Header, HTTPException, Request, Depends
from fastapi.responses import PlainTextResponse, HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware

# ── Config ────────────────────────────────────────────────────────
DATA_DIR = Path(__file__).parent / "data"
KEYS_FILE = DATA_DIR / "keys.json"
USAGE_FILE = DATA_DIR / "usage.json"
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", secrets.token_urlsafe(12))

FREE_LIMIT = 100      # free tier: 100 calls/month
PRO_LIMIT = None      # pro tier: unlimited
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB free; pro = 100 MB

TIERS = {
    "free":  {"limit": FREE_LIMIT, "max_size": 10 * 1024 * 1024,  "label": "Free"},
    "pro":   {"limit": None,       "max_size": 100 * 1024 * 1024, "label": "Pro"},
}

app = FastAPI(title="Markdown API", version="2.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# Lazy markitdown
_md = None
def get_md():
    global _md
    if _md is None:
        from markitdown import MarkItDown
        _md = MarkItDown()
    return _md

# ── Data layer (JSON files — zero infra) ──────────────────────────
def load_json(path, default):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if path.exists():
        return json.loads(path.read_text())
    return default

def save_json(path, data):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False))

def load_keys():
    return load_json(KEYS_FILE, {})

def save_keys(keys):
    save_json(KEYS_FILE, keys)

def load_usage():
    return load_json(USAGE_FILE, {})

def save_usage(usage):
    save_json(USAGE_FILE, usage)

# ── API Key auth ──────────────────────────────────────────────────
def get_api_key(x_api_key: str = Header(None)) -> dict | None:
    """Return key info dict if valid, None if no key presented."""
    if not x_api_key:
        return None
    keys = load_keys()
    return keys.get(x_api_key)

def require_api_key(request: Request, x_api_key: str = Header(None)):
    """Dependency: require valid API key. Free tier enforced by rate-limit."""
    if not x_api_key:
        raise HTTPException(401, "Missing X-API-Key header. Get a free key at /")
    keys = load_keys()
    info = keys.get(x_api_key)
    if not info:
        raise HTTPException(403, "Invalid API key.")
    # Enforce tier limit
    tier = TIERS.get(info.get("tier", "free"), TIERS["free"])
    limit = tier["limit"]
    if limit:
        usage = load_usage()
        month_key = datetime.now(timezone.utc).strftime("%Y-%m")
        used = usage.get(x_api_key, {}).get(month_key, 0)
        if used >= limit:
            raise HTTPException(429, f"Monthly limit reached ({limit} calls). Upgrade at /pricing")
    # Enforce file size
    content_length = request.headers.get("content-length")
    if content_length and int(content_length) > tier["max_size"]:
        raise HTTPException(413, f"File too large. Max {tier['max_size']//1024//1024}MB for {tier['label']} tier.")
    return info

def bump_usage(api_key: str):
    """Increment usage counter for this key this month."""
    usage = load_usage()
    month_key = datetime.now(timezone.utc).strftime("%Y-%m")
    entry = usage.setdefault(api_key, {})
    entry[month_key] = entry.get(month_key, 0) + 1
    save_usage(usage)

# ── Admin auth ────────────────────────────────────────────────────
def admin_auth(x_admin_key: str = Header(None)):
    if not x_admin_key or x_admin_key != ADMIN_PASSWORD:
        raise HTTPException(401, "Invalid admin key. Set ADMIN_PASSWORD env var.")

# ── Endpoints ─────────────────────────────────────────────────────

@app.post("/convert", response_class=PlainTextResponse)
async def convert(
    request: Request,
    file: UploadFile = File(...),
    key_info: dict = Depends(require_api_key),
):
    """Upload file → Markdown. Requires X-API-Key header."""
    suffix = os.path.splitext(file.filename or "file")[1] or ".bin"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = tmp.name
    try:
        result = get_md().convert(tmp_path)
        bump_usage(key_info.get("key", ""))
        return result.text_content
    finally:
        os.unlink(tmp_path)


@app.get("/v1/me")
async def my_usage(key_info: dict = Depends(require_api_key)):
    """Return current usage for this API key."""
    usage = load_usage()
    month_key = datetime.now(timezone.utc).strftime("%Y-%m")
    used = usage.get(key_info["key"], {}).get(month_key, 0)
    tier = TIERS.get(key_info.get("tier", "free"), TIERS["free"])
    return {
        "tier": key_info.get("tier", "free"),
        "label": key_info.get("label", "Free"),
        "used_this_month": used,
        "limit": tier["limit"],
        "remaining": None if tier["limit"] is None else max(0, tier["limit"] - used),
        "max_file_size_mb": tier["max_size"] // 1024 // 1024,
    }


# ── Admin endpoints ───────────────────────────────────────────────

@app.get("/admin", response_class=HTMLResponse)
def admin_panel():
    return HTMLResponse(f"""<!DOCTYPE html>
<html lang="zh"><head><meta charset="UTF-8"><title>Admin — Markdown API</title>
<style>
* {{ margin:0; padding:0; box-sizing:border-box; }}
body {{ font-family:-apple-system,sans-serif; background:#0d1117; color:#c9d1d9; padding:40px; max-width:800px; margin:0 auto; }}
h1 {{ color:#58a6ff; margin-bottom:24px; }}
h2 {{ margin:24px 0 12px; font-size:18px; }}
table {{ width:100%; border-collapse:collapse; margin-bottom:24px; }}
th, td {{ text-align:left; padding:8px 12px; border-bottom:1px solid #30363d; }}
th {{ color:#8b949e; font-weight:600; font-size:13px; }}
.mono {{ font-family:monospace; font-size:13px; }}
.btn {{ background:#238636; color:white; border:none; padding:8px 16px; border-radius:6px; font-size:13px; cursor:pointer; }}
.btn:hover {{ background:#2ea043; }}
.btn-del {{ background:#da3633; }}
.btn-del:hover {{ background:#f85149; }}
input, select {{ background:#0d1117; border:1px solid #30363d; color:#c9d1d9; padding:8px 12px; border-radius:6px; font-size:14px; width:200px; margin-right:8px; }}
.result {{ margin-top:12px; padding:12px; background:#161b22; border-radius:6px; font-family:monospace; font-size:13px; display:none; }}
.pw {{ font-size:12px; color:#8b949e; margin-bottom:16px; }}
</style></head><body>
<h1>⚙️ Markdown API Admin</h1>
<p class="pw">Admin Key: <code>{ADMIN_PASSWORD}</code>（存为环境变量 ADMIN_PASSWORD）</p>

<h2>🔑 生成新 Key</h2>
<select id="tier"><option value="free">Free</option><option value="pro">Pro</option></select>
<input id="label" placeholder="备注（可选）">
<button class="btn" onclick="genKey()">生成</button>
<div class="result" id="genResult"></div>

<h2>📋 已有 Keys</h2>
<table><thead><tr><th>Key</th><th>Tier</th><th>备注</th><th>创建时间</th><th>操作</th></tr></thead>
<tbody id="keyTable"></tbody></table>

<h2>📊 本月用量</h2>
<table><thead><tr><th>Key</th><th>Tier</th><th>已用/上限</th></tr></thead>
<tbody id="usageTable"></tbody></table>

<script>
const AK = prompt("Admin Key:");

async function api(path, opts={{}}) {{
    const r = await fetch(path, {{...opts, headers:{{...opts.headers, 'X-Admin-Key': AK}}}});
    if (!r.ok) {{ alert((await r.json()).detail||'Error'); return null; }}
    return r.json();
}}

async function load() {{
    const data = await api('/admin/keys');
    if (!data) return;
    document.getElementById('keyTable').innerHTML = Object.entries(data.keys||{{}}).map(([k,v])=>`
        <tr><td class="mono">${{k.slice(0,16)}}...</td><td>${{v.tier}}</td><td>${{v.label||'-'}}</td>
        <td>${{v.created_at||'?'}}</td>
        <td><button class="btn btn-del" onclick="delKey('${{k}}')">删除</button></td></tr>`).join('');
    document.getElementById('usageTable').innerHTML = Object.entries(data.usage||{{}}).map(([k,v])=>{{
        const month = new Date().toISOString().slice(0,7);
        return `<tr><td class="mono">${{k.slice(0,16)}}...</td><td>${{data.keys[k]?.tier||'?'}}</td><td>${{v[month]||0}} / ${{data.keys[k]?.tier=='pro'?'∞':100}}</td></tr>`;
    }}).join('');
}}
window.genKey = async ()=>{{
    const r = await api('/admin/keys',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{tier:document.getElementById('tier').value,label:document.getElementById('label').value}})}});
    if(r){{ document.getElementById('genResult').style.display='block'; document.getElementById('genResult').textContent=JSON.stringify(r,null,2); load(); }}
}};
window.delKey = async (k)=>{{ if(confirm('Delete '+k.slice(0,16)+'...?')) {{ await api('/admin/keys/'+k,{{method:'DELETE'}}); load(); }} }};
load();
</script></body></html>""")


@app.get("/admin/keys")
def list_keys(_=Depends(admin_auth)):
    return {"keys": load_keys(), "usage": load_usage()}


@app.post("/admin/keys")
def create_key(tier: str = "free", label: str = "", _=Depends(admin_auth)):
    key = "mk_" + secrets.token_urlsafe(24)
    keys = load_keys()
    keys[key] = {"key": key, "tier": tier, "label": label, "created_at": datetime.now(timezone.utc).isoformat()}
    save_keys(keys)
    return {"api_key": key, "tier": tier, "label": label}


@app.delete("/admin/keys/{key}")
def delete_key(key: str, _=Depends(admin_auth)):
    keys = load_keys()
    if key in keys:
        del keys[key]
        save_keys(keys)
        return {"deleted": True}
    raise HTTPException(404, "Key not found")


# ── Landing page with try-it box ──────────────────────────────────

@app.get("/", response_class=HTMLResponse)
def landing():
    return HTMLResponse("""<!DOCTYPE html>
<html lang="zh"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>Markdown API — 任意文件转Markdown</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:-apple-system,BlinkMacSystemFont,sans-serif;background:#0d1117;color:#c9d1d9;min-height:100vh;display:flex;align-items:center;justify-content:center;padding:20px}
.card{background:#161b22;border:1px solid #30363d;border-radius:12px;padding:48px;max-width:560px;width:100%;text-align:center}
h1{font-size:28px;margin-bottom:4px;color:#58a6ff}
p.sub{color:#8b949e;margin-bottom:8px;font-size:15px}
.api-section{margin:20px 0;text-align:left;background:#0d1117;border-radius:8px;padding:16px}
.api-section label{font-size:13px;color:#8b949e;display:block;margin-bottom:4px}
.api-section input{width:100%;background:#161b22;border:1px solid #30363d;color:#c9d1d9;padding:10px 12px;border-radius:6px;font-size:13px;font-family:monospace;margin-bottom:12px}
.drop-zone{border:2px dashed #30363d;border-radius:8px;padding:40px 24px;cursor:pointer;transition:border-color .2s;margin-bottom:16px}
.drop-zone:hover,.drop-zone.drag{border-color:#58a6ff}
.drop-zone .icon{font-size:40px;margin-bottom:8px}
.drop-zone p{color:#8b949e;font-size:14px}
input[type=file]{display:none}
#result{margin-top:20px;text-align:left}
#output{background:#0d1117;border:1px solid #30363d;border-radius:8px;padding:16px;max-height:400px;overflow:auto;white-space:pre-wrap;font-family:monospace;font-size:13px;margin-top:8px;display:none}
.btn{display:inline-block;background:#238636;color:white;border:none;padding:10px 24px;border-radius:6px;font-size:14px;cursor:pointer;margin:4px;text-decoration:none}
.btn:hover{background:#2ea043}
.btn-copy{background:#30363d}.btn-copy:hover{background:#484f58}
.btn-getkey{background:#1f6feb;font-size:13px;padding:8px 16px}
.status{font-size:14px;color:#d29922;margin-top:8px;min-height:20px}
.pricing{margin-top:24px;padding:16px;background:#0d1117;border-radius:8px;font-size:13px;color:#8b949e;text-align:left}
.pricing strong{color:#c9d1d9}
.usage{font-size:12px;color:#58a6ff;margin-top:4px}
</style></head><body>
<div class="card">
    <h1>📄 → 📝 Markdown API</h1>
    <p class="sub">任意文件秒转 Markdown · PDF/Word/PPT/图片/音频/HTML</p>

    <div class="api-section">
        <label>🔑 你的 API Key</label>
        <input id="apiKey" placeholder="粘贴 API Key，或点击右侧获取 →">
        <button class="btn btn-getkey" onclick="getFreeKey()" style="width:100%">🆓 获取免费 Key（100次/月）</button>
        <div class="usage" id="usageInfo"></div>
    </div>

    <div class="drop-zone" id="dropZone">
        <div class="icon">📤</div>
        <p>拖拽文件到此处，或点击选择</p>
        <input type="file" id="fileInput">
    </div>
    <div class="status" id="status"></div>

    <div id="result">
        <div style="display:flex;justify-content:space-between;align-items:center;">
            <strong>转换结果</strong>
            <div>
                <button class="btn btn-copy" onclick="copyResult()">📋 复制</button>
                <button class="btn btn-copy" onclick="downloadMd()">💾 下载 .md</button>
            </div>
        </div>
        <div id="output"></div>
    </div>

    <div class="pricing">
        <strong>🆓 Free</strong>：100次/月 · 最大 10MB<br>
        <strong>💰 Pro</strong>：$9/月 · 无限次 · 最大 100MB · API 优先<br>
        <strong>🏢 Team</strong>：$49/月 · 10个Key · 优先支持<br><br>
        📧 Pro 用户请发邮件：发布后上线 Gumroad
    </div>
</div>
<script>
const zone=document.getElementById('dropZone'),input=document.getElementById('fileInput'),
      output=document.getElementById('output'),status=document.getElementById('status'),
      apiKeyEl=document.getElementById('apiKey'),usageInfo=document.getElementById('usageInfo');

// persist key
apiKeyEl.value=localStorage.getItem('mdapi_key')||'';
apiKeyEl.onchange=()=>{localStorage.setItem('mdapi_key',apiKeyEl.value);checkUsage();};
if(apiKeyEl.value) checkUsage();

async function getFreeKey(){
    status.textContent='⏳ 生成中...';
    try{
        const r=await fetch('/admin/keys',{method:'POST',headers:{'Content-Type':'application/json','X-Admin-Key':prompt('Admin Key（公开实例禁用，部署后设为环境变量）:')||''},body:JSON.stringify({tier:'free',label:'web-signup'})});
        if(!r.ok) throw new Error((await r.json()).detail||'Failed');
        const d=await r.json();
        apiKeyEl.value=d.api_key;
        localStorage.setItem('mdapi_key',d.api_key);
        status.textContent='✅ 已生成 Free Key · 请保存！';
        checkUsage();
    }catch(e){status.textContent='❌ '+e.message;}
}

async function checkUsage(){
    if(!apiKeyEl.value) return;
    try{
        const r=await fetch('/v1/me',{headers:{'X-API-Key':apiKeyEl.value}});
        if(r.ok){const d=await r.json();usageInfo.textContent=`${d.label} · 本月已用 ${d.used_this_month}/${d.limit||'∞'} · 剩余 ${d.remaining??'∞'}`;}
        else usageInfo.textContent='';
    }catch(e){}
}

zone.onclick=()=>input.click();
zone.ondragover=e=>{e.preventDefault();zone.classList.add('drag');};
zone.ondragleave=()=>zone.classList.remove('drag');
zone.ondrop=e=>{e.preventDefault();zone.classList.remove('drag');const f=e.dataTransfer.files[0];if(f)upload(f);};
input.onchange=()=>{if(input.files[0])upload(input.files[0]);};

async function upload(file){
    if(!apiKeyEl.value){status.textContent='❌ 请先输入或获取 API Key';return;}
    status.textContent='⏳ 转换中...';output.style.display='none';
    const form=new FormData();form.append('file',file);
    try{
        const r=await fetch('/convert',{method:'POST',headers:{'X-API-Key':apiKeyEl.value},body:form});
        if(!r.ok) throw new Error(await r.text());
        const text=await r.text();
        output.textContent=text;output.style.display='block';
        status.textContent='✅ 转换完成 · '+text.length.toLocaleString()+' 字符';checkUsage();
    }catch(e){status.textContent='❌ '+e.message;}
}
function copyResult(){navigator.clipboard.writeText(output.textContent);status.textContent='📋 已复制到剪贴板';}
function downloadMd(){
    const b=new Blob([output.textContent],{type:'text/markdown'});
    const a=document.createElement('a');a.href=URL.createObjectURL(b);
    a.download='converted.md';a.click();URL.revokeObjectURL(a.href);
}
</script></body></html>""")


@app.get("/pricing", response_class=HTMLResponse)
def pricing_page():
    return HTMLResponse("""<!DOCTYPE html>
<html lang="zh"><head><meta charset="UTF-8"><title>定价 — Markdown API</title>
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:-apple-system,sans-serif;background:#0d1117;color:#c9d1d9;min-height:100vh;display:flex;align-items:center;justify-content:center;padding:20px;gap:24px;flex-wrap:wrap}
.card{background:#161b22;border:1px solid #30363d;border-radius:12px;padding:36px;width:300px;text-align:center}
.card.featured{border-color:#58a6ff;box-shadow:0 0 20px rgba(88,166,255,.15)}
h2{font-size:22px;margin-bottom:8px;color:#58a6ff}
.price{font-size:36px;font-weight:700;margin:16px 0 4px}
.period{color:#8b949e;font-size:14px;margin-bottom:20px}
ul{text-align:left;list-style:none;margin:20px 0}
li{padding:6px 0;font-size:14px;color:#8b949e}
li::before{content:"✓ ";color:#238636}
.btn{display:block;background:#238636;color:white;border:none;padding:12px 24px;border-radius:6px;font-size:15px;cursor:pointer;width:100%;text-decoration:none;margin-top:16px}
.btn:hover{background:#2ea043}
.btn-outline{background:transparent;border:1px solid #30363d}
.btn-outline:hover{background:#161b22}
</style></head><body>
<div class="card"><h2>🆓 Free</h2><div class="price">$0</div><div class="period">永远免费</div>
<ul><li>100 次/月</li><li>最大 10MB/文件</li><li>API Key 访问</li><li>社区支持</li></ul>
<a href="/" class="btn">开始使用</a></div>
<div class="card featured"><h2>💰 Pro</h2><div class="price">$9</div><div class="period">/月</div>
<ul><li>无限转换次数</li><li>最大 100MB/文件</li><li>API 优先队列</li><li>邮件支持</li></ul>
<a href="#" class="btn" onclick="alert('即将上线 Gumroad！')">订阅 Pro</a></div>
<div class="card"><h2>🏢 Team</h2><div class="price">$49</div><div class="period">/月</div>
<ul><li>10 个 API Key</li><li>统一用量管理</li><li>优先支持</li><li>自定义文件大小</li></ul>
<a href="#" class="btn btn-outline" onclick="alert('即将上线！')">联系我们</a></div>
</body></html>""")


@app.get("/health")
def health():
    return {"status": "ok"}


# ── Startup ───────────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    print(f"\n  Admin Key: {ADMIN_PASSWORD}\n")
    uvicorn.run(app, host="0.0.0.0", port=8000)
