import asyncio
import json
import uuid

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse

from app.database import save_session as db_save_session, load_session as db_load_session
from app.state import state
from app.tokenizer import count_tokens

router = APIRouter()


def save_session_to_disk(session_id: str):
    if session_id in state.sessions:
        try:
            db_save_session(session_id, state.sessions[session_id])
        except Exception:
            pass


def load_session_from_disk(session_id: str) -> dict | None:
    try:
        return db_load_session(session_id)
    except Exception:
        return None


def rag_retrieve_context(user_msg: str) -> str | None:
    if not state.vector_store:
        return None
    from rag import ContextCompressor
    results = state.vector_store.search(user_msg, top_k=5)
    if not results:
        return None
    return ContextCompressor.compress(results, user_msg)


def _ensure_session(session_id: str):
    if session_id not in state.sessions:
        saved = load_session_from_disk(session_id)
        state.sessions[session_id] = saved or {
            "full_text": "", "done": False, "history": [],
            "total_input_tokens": 0, "total_output_tokens": 0,
        }


@router.post("/chat/stream")
async def chat_stream(request: Request):
    body = await request.json()
    session_id = request.headers.get("X-Session-ID") or str(uuid.uuid4())
    received_len = int(request.headers.get("X-Received-Length", "0"))
    session = state.sessions.get(session_id)

    if session and received_len > 0 and received_len < len(session.get("full_text", "")):
        remaining = session["full_text"][received_len:]

        async def resume():
            yield remaining

        return StreamingResponse(resume(), media_type="text/plain",
                                headers={"X-Session-ID": session_id})

    _ensure_session(session_id)

    history = body.get("history", state.sessions[session_id].get("history", []))
    user_msg = body.get("message", "")
    selected_model = body.get("model") or None
    messages = history + [{"role": "user", "content": user_msg}]

    input_tokens = count_tokens(user_msg)
    for h in history:
        if h.get("role") == "user":
            input_tokens += count_tokens(h.get("content", ""))
    state.sessions[session_id]["total_input_tokens"] = input_tokens

    if user_msg:
        rag_context = await asyncio.to_thread(rag_retrieve_context, user_msg)
        if rag_context:
            context_msg = {"role": "user", "content": rag_context + "\n\n---\n用户问题:\n" + user_msg}
            messages = history + [context_msg]

    state.sessions[session_id]["history"] = history + [{"role": "user", "content": user_msg}]

    async def stream():
        full_text = ""
        try:
            async for chunk in state.provider.stream(messages, model=selected_model):
                full_text += chunk
                state.sessions[session_id]["full_text"] = full_text
                yield chunk
        except Exception as e:
            msg = f"\n[错误: {e}]"
            yield msg
            full_text += msg
        state.sessions[session_id]["full_text"] = full_text
        state.sessions[session_id]["done"] = True
        state.sessions[session_id]["history"].append({"role": "assistant", "content": full_text})
        output_tokens = count_tokens(full_text)
        state.sessions[session_id]["total_output_tokens"] = (
            state.sessions[session_id].get("total_output_tokens", 0) + output_tokens
        )
        save_session_to_disk(session_id)

    return StreamingResponse(stream(), media_type="text/plain",
                            headers={"X-Session-ID": session_id})


@router.post("/chat/send")
async def send_message():
    return HTMLResponse("")


@router.get("/api/session/{session_id}")
async def get_session(session_id: str):
    _ensure_session(session_id)
    s = state.sessions[session_id]
    return JSONResponse({
        "ok": True,
        "history": s.get("history", []),
        "total_input_tokens": s.get("total_input_tokens", 0),
        "total_output_tokens": s.get("total_output_tokens", 0),
    })


SHARE_PAGE_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1.0,maximum-scale=1.0,user-scalable=no">
<title>共享会话</title>
<style>
*{{margin:0;padding:0;box-sizing:border-box}}
html,body{{height:100%;background:#1a1b1d;color:#d1d3db;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;font-size:14px;line-height:20px}}
.app{{display:flex;flex-direction:column;height:100vh}}
.header{{padding:12px 16px;border-bottom:1px solid rgba(224,226,242,0.09);font-size:15px;font-weight:600;flex-shrink:0}}
.msg-area{{flex:1;overflow-y:auto;padding:16px;display:flex;flex-direction:column;gap:12px}}
.msg{{max-width:85%;display:flex;flex-direction:column}}
.msg-user{{align-self:flex-end;align-items:flex-end}}
.msg-ai{{align-self:flex-start;align-items:flex-start}}
.msg-label{{font-size:11px;color:#666b75;margin-bottom:4px}}
.msg-bubble{{padding:10px 14px;border-radius:8px;line-height:20px;white-space:pre-wrap;word-break:break-word;font-size:13px}}
.msg-user .msg-bubble{{background:#2a2d31;border:1px solid rgba(224,226,242,0.09);border-bottom-right-radius:4px}}
.msg-ai .msg-bubble{{background:#222427;border:1px solid rgba(224,226,242,0.09);border-bottom-left-radius:4px}}
.input-area{{flex-shrink:0;padding:12px 16px 20px;border-top:1px solid rgba(224,226,242,0.09)}}
.input-wrap{{display:flex;gap:8px;background:rgba(224,226,242,0.03);border-radius:12px;border:1px solid rgba(224,226,242,0.13);padding:8px 12px}}
.input-wrap textarea{{flex:1;background:none;border:none;outline:none;color:#d1d3db;font-size:14px;font-family:inherit;resize:none;min-height:20px;max-height:120px}}
.input-wrap button{{width:32px;height:32px;border:none;border-radius:6px;background:#32f08c;color:#0c0c0d;cursor:pointer;flex-shrink:0;font-size:16px;display:flex;align-items:center;justify-content:center}}
.loading{{text-align:center;padding:20px;color:#666b75;font-size:13px}}
</style>
</head>
<body>
<div class="app">
<div class="header">● 共享会话</div>
<div class="msg-area" id="msg-area"><div class="loading">加载中...</div></div>
<div class="input-area">
<div class="input-wrap">
<textarea id="input" rows="1" placeholder="输入消息..." oninput="this.style.height='auto';this.style.height=Math.min(this.scrollHeight,120)+'px'"></textarea>
<button id="send-btn" onclick="sendMsg()">↵</button>
</div>
</div>
</div>
<script>
const sessionId = "{session_id}";
let history = [];
async function loadSession() {{
try {{
const r=await fetch('/api/session/'+sessionId);const d=await r.json();if(d.ok){{history=d.history;render()}}
}}catch(e){{document.getElementById('msg-area').innerHTML='<div class="loading">加载失败</div>'}}
}}
function render(){{
const area=document.getElementById('msg-area');area.innerHTML='';
for(const m of history){{
const div=document.createElement('div');
div.className='msg '+(m.role==='user'?'msg-user':'msg-ai');
div.innerHTML='<div class="msg-label">'+(m.role==='user'?'你':'AI')+'</div><div class="msg-bubble">'+escapeHtml(m.content)+'</div>';
area.appendChild(div)
}}
area.scrollTop=area.scrollHeight
}}
function escapeHtml(s){{var d=document.createElement('div');d.textContent=s;return d.innerHTML}}
async function sendMsg(){{
const ta=document.getElementById('input');const msg=ta.value.trim();if(!msg)return;
ta.value='';ta.style.height='auto';
history.push({{role:'user',content:msg}});render();
const btn=document.getElementById('send-btn');btn.disabled=true;btn.textContent='…';
try{{
const r=await fetch('/chat/stream',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{message:msg,history:history}})}});
const reader=r.body.getReader();const dec=new TextDecoder();let full='';
while(true){{const{{done,value}}=await reader.read();if(done)break;full+=dec.decode(value,{{stream:true}})}}
if(full){{history.push({{role:'assistant',content:full}});render()}}
}}catch(e){{}}
btn.disabled=false;btn.textContent='↵'
}}
document.getElementById('input').addEventListener('keydown',function(e){{if(e.key==='Enter'&&!e.shiftKey){{e.preventDefault();sendMsg()}}}});
loadSession();
</script>
</body>
</html>"""


@router.get("/share/{session_id}")
async def share_page(session_id: str):
    _ensure_session(session_id)
    html = SHARE_PAGE_HTML.format(session_id=session_id)
    return HTMLResponse(html)
