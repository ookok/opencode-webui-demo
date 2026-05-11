/* ---- State ---- */
let isTyping = false;
let lastPayload = null;
let isAtBottom = true;
let fullText = "";
let typedLength = 0;
let currentSessionId = loadActiveSession();
let sessions = loadSessions();
let _streamTimeoutId = null;

/* ---- Session Persistence ---- */
function loadActiveSession() {
    try { return localStorage.getItem('active_session') || 'default'; }
    catch { return 'default'; }
}

function saveActiveSession() {
    try { localStorage.setItem('active_session', currentSessionId); }
    catch {}
}

function loadSessions() {
    try {
        const raw = JSON.parse(localStorage.getItem('sessions_data'));
        if (raw && typeof raw === 'object') return raw;
    } catch {}
    return { 'default': [] };
}

function saveSessions() {
    try { localStorage.setItem('sessions_data', JSON.stringify(sessions)); }
    catch {}
}

function getCurrentMessages() {
    if (!sessions[currentSessionId]) {
        sessions[currentSessionId] = [];
        saveSessions();
    }
    return sessions[currentSessionId];
}

/* ---- Stream Client ---- */
const streamClient = new StreamClient({
    url: '/chat/stream',
    baseDelay: 1000,
    maxRetries: 5,
    onChunk: (chunk) => appendChunk(chunk),
    onStatus: (status) => handleStatus(status),
    onComplete: () => {
        if (fullText) {
            var msgs = getCurrentMessages();
            var last = msgs[msgs.length - 1];
            if (!last || last.role !== 'assistant' || last.content !== fullText) {
                msgs.push({ role: 'assistant', content: fullText });
                saveSessions();
                renderSessionList();
            }
            var aiBubble = document.getElementById('ai-bubble');
            if (aiBubble && aiBubble.style.display !== 'none') {
                var container = document.getElementById('messages');
                var sentinel = document.getElementById('scroll-sentinel');
                var el = document.createElement('div');
                el.className = 'message message--ai animate-in';
                var bubbleId = 'bubble_' + Date.now() + '_' + Math.random().toString(36).slice(2, 6);
                el.innerHTML =
                    '<div class="message__header">' +
                    '<div class="message__avatar message__avatar--ai">AI</div>' +
                    '<span>Assistant</span>' +
                    '<div class="message__actions">' +
                    '<button class="msg-action-btn" onclick="copyMessageContent(this)" title="复制">📋</button>' +
                    '<button class="msg-action-btn" onclick="shareMessage(this)" title="分享">📤</button>' +
                    '<button class="msg-action-btn" onclick="retryMessage(this)" title="重新生成">🔄</button>' +
                    '</div></div>' +
                    '<div class="message__bubble" id="' + bubbleId + '">' + renderMarkdown(fullText) + '</div>';
                container.insertBefore(el, sentinel);
                aiBubble.style.display = 'none';
                scrollBottom();
            }
        }
    },
});

/* ---- Scroll Management ---- */
const scrollSentinel = document.getElementById('scroll-sentinel');
const scrollDownBtn = document.getElementById('scroll-down-btn');
const scrollObserver = new IntersectionObserver(([entry]) => {
    isAtBottom = entry.isIntersecting;
    scrollDownBtn.style.display = entry.isIntersecting ? 'none' : 'flex';
}, { root: document.getElementById('messages'), threshold: 0 });
scrollObserver.observe(scrollSentinel);

let _scrollTimer = null;
function scrollBottom() {
    document.getElementById('messages').scrollTop = document.getElementById('messages').scrollHeight;
}
function autoScroll() {
    if (!isAtBottom) return;
    if (_scrollTimer) cancelAnimationFrame(_scrollTimer);
    _scrollTimer = requestAnimationFrame(() => {
        const c = document.getElementById('messages');
        if (c) c.scrollTop = c.scrollHeight;
        _scrollTimer = null;
    });
}

/* ---- Chat / Send ---- */
function sendMessage() {
    const input = document.getElementById('user-input');
    const msg = input.value.trim();
    if (!msg) return;
    input.value = '';
    input.style.height = 'auto';
    const msgs = getCurrentMessages();
    msgs.push({ role: 'user', content: msg });
    saveSessions();
    renderSessionList();
    addUserMessage(msg);
    const history = msgs.map(m => ({ role: m.role, content: m.content }));
    lastPayload = { message: msg, history: history, model: getSelectedModel() };
    streamClient.reset();
    streamClient.sessionId = currentSessionId;
    showTypingUI();
    streamClient.connect(lastPayload);
}

function retryLastMessage() {
    if (!lastPayload) return;
    document.getElementById('failed-banner').classList.remove('banner--visible');
    streamClient.reset();
    showTypingUI();
    streamClient.connect(lastPayload);
}

/* ---- Session Management ---- */
function newSession() {
    const id = 'session_' + Date.now() + '_' + Math.random().toString(36).slice(2, 6);
    sessions[id] = [];
    saveSessions();
    switchSession(id);
}

function switchSession(id) {
    if (currentSessionId === id) return;
    if (isTyping) {
        streamClient.stop();
        isTyping = false;
    }
    currentSessionId = id;
    saveActiveSession();
    clearChatPanel();
    renderHistory();
    renderSessionList();
    lastPayload = null;
}

function deleteSession(id, e) {
    e.stopPropagation();
    if (Object.keys(sessions).length <= 1) return;
    delete sessions[id];
    saveSessions();
    if (currentSessionId === id) {
        const keys = Object.keys(sessions);
        switchSession(keys[keys.length - 1]);
    } else {
        renderSessionList();
    }
}

/* ---- Session Names ---- */
function getSessionDisplayName(id, msgs) {
    const names = loadSessionNames();
    if (names[id]) return names[id];
    for (let i = msgs.length - 1; i >= 0; i--) {
        if (msgs[i].role === 'user') {
            return msgs[i].content.slice(0, 40);
        }
    }
    return '新会话';
}

function loadSessionNames() {
    try { return JSON.parse(localStorage.getItem('session_names')) || {}; } catch { return {}; }
}

function saveSessionName(id, name) {
    const names = loadSessionNames();
    if (name) {
        names[id] = name;
    } else {
        delete names[id];
    }
    localStorage.setItem('session_names', JSON.stringify(names));
}

function startRenameSession(id, spanEl) {
    const currentName = spanEl.textContent;
    const input = document.createElement('input');
    input.className = 'session-rename-input';
    input.value = currentName;
    input.maxLength = 60;
    spanEl.replaceWith(input);
    input.focus();
    input.select();

    function finish() {
        const name = input.value.trim();
        saveSessionName(id, name);
        renderSessionList();
    }

    input.addEventListener('blur', finish);
    input.addEventListener('keydown', function(e) {
        if (e.key === 'Enter') { e.preventDefault(); input.blur(); }
        if (e.key === 'Escape') { input.value = currentName; input.blur(); }
    });
}

/* ---- Chat UI ---- */
function clearChatPanel() {
    const container = document.getElementById('messages');
    const typingArea = document.getElementById('typing-area');
    const aiBubble = document.getElementById('ai-bubble');
    const retryBanner = document.getElementById('retry-banner');
    const failedBanner = document.getElementById('failed-banner');
    const sentinel = document.getElementById('scroll-sentinel');
    container.innerHTML = '';
    container.appendChild(typingArea);
    container.appendChild(aiBubble);
    container.appendChild(retryBanner);
    container.appendChild(failedBanner);
    container.appendChild(sentinel);
    aiBubble.style.display = 'none';
    typingArea.classList.remove('typing-area--visible');
    document.getElementById('typewriter-text').innerHTML = '';
}

function clearStreamTimeout() {
    if (_streamTimeoutId) { clearTimeout(_streamTimeoutId); _streamTimeoutId = null; }
}

function startStreamTimeout() {
    clearStreamTimeout();
    _streamTimeoutId = setTimeout(function() {
        streamClient.stop();
        isTyping = false;
        document.getElementById('typing-area').classList.remove('typing-area--visible');
        document.getElementById('failed-banner').classList.add('banner--visible');
    }, 30000);
}

function showTypingUI() {
    clearStreamTimeout();
    startStreamTimeout();
    document.getElementById('typing-area').classList.add('typing-area--visible');
    document.getElementById('typing-area').classList.remove('message--ai');
    void document.getElementById('typing-area').offsetHeight;
    document.getElementById('typing-area').classList.add('message--ai', 'animate-in');
    document.getElementById('ai-bubble').style.display = 'none';
    document.getElementById('typewriter-text').innerHTML = '';
    document.getElementById('cursor').classList.remove('typewriter-cursor--visible');
    fullText = "";
    typedLength = 0;
    if (isAtBottom) scrollBottom();
}

function appendChunk(chunk) {
    clearStreamTimeout();
    document.getElementById('typing-area').classList.remove('typing-area--visible');
    document.getElementById('ai-bubble').style.display = 'flex';
    document.getElementById('cursor').classList.add('typewriter-cursor--visible');
    fullText += chunk;
    if (!isTyping) {
        isTyping = true;
        typeStream();
    }
}

function typeStream() {
    if (typedLength >= fullText.length) {
        autoScroll();
        isTyping = false;
        if (fullText) {
            const msgs = getCurrentMessages();
            msgs.push({ role: 'assistant', content: fullText });
            saveSessions();
            renderSessionList();
        }
        return;
    }
    typedLength++;
    document.getElementById('typewriter-text').innerHTML = renderMarkdown(fullText.slice(0, typedLength));
    autoScroll();
    const delay = typedLength < fullText.length ? Math.random() * 20 + 15 : 0;
    if (delay > 0) {
        setTimeout(() => requestAnimationFrame(typeStream), delay);
    } else {
        isTyping = false;
    }
}

function handleStatus(status) {
    if (status === 'reconnecting') {
        document.getElementById('retry-banner').classList.add('banner--visible');
        document.getElementById('cursor').classList.remove('typewriter-cursor--visible');
    } else if (status === 'streaming') {
        document.getElementById('retry-banner').classList.remove('banner--visible');
        document.getElementById('cursor').classList.add('typewriter-cursor--visible');
    } else if (status === 'failed') {
        clearStreamTimeout();
        document.getElementById('retry-banner').classList.remove('banner--visible');
        document.getElementById('failed-banner').classList.add('banner--visible');
        document.getElementById('cursor').classList.remove('typewriter-cursor--visible');
        isTyping = false;
        fullText = "";
        typedLength = 0;
    }
}

function addUserMessage(msg) {
    const container = document.getElementById('messages');
    appendUserMessageEl(msg, container);
    if (isAtBottom) scrollBottom();
}

function appendUserMessageEl(msg, container) {
    const el = document.createElement('div');
    el.className = 'message message--user animate-in';
    el.innerHTML =
        '<div class="message__header"><span>You</span><div class="message__avatar message__avatar--user">U</div></div>' +
        '<div class="message__bubble">' + escapeHtml(msg) + '</div>';
    container.insertBefore(el, document.getElementById('typing-area'));
}

function appendAiMessageEl(msg, container) {
    const el = document.createElement('div');
    el.className = 'message message--ai animate-in';
    const bubbleId = 'bubble_' + Date.now() + '_' + Math.random().toString(36).slice(2, 6);
    el.innerHTML =
        '<div class="message__header">' +
        '<div class="message__avatar message__avatar--ai">AI</div>' +
        '<span>Assistant</span>' +
        '<div class="message__actions">' +
        '<button class="msg-action-btn" onclick="copyMessageContent(this)" title="复制">📋</button>' +
        '<button class="msg-action-btn" onclick="shareMessage(this)" title="分享">📤</button>' +
        '<button class="msg-action-btn" onclick="retryMessage(this)" title="重新生成">🔄</button>' +
        '</div></div>' +
        '<div class="message__bubble" id="' + bubbleId + '">' + renderMarkdown(msg) + '</div>';
    container.insertBefore(el, document.getElementById('typing-area'));
}

function copyMessageContent(btn) {
    const bubble = btn.closest('.message').querySelector('.message__bubble');
    const text = bubble.textContent;
    navigator.clipboard.writeText(text).catch(function() {
        const ta = document.createElement('textarea');
        ta.value = text;
        document.body.appendChild(ta);
        ta.select();
        document.execCommand('copy');
        document.body.removeChild(ta);
    });
    const orig = btn.textContent;
    btn.textContent = '✅';
    setTimeout(function() { btn.textContent = orig; }, 1500);
}

function retryMessage(btn) {
    const msgEl = btn.closest('.message');
    const msgs = getCurrentMessages();
    if (msgs.length < 2) return;
    msgs.pop();
    saveSessions();
    msgEl.remove();
    renderSessionList();
    const lastUserMsg = msgs[msgs.length - 1];
    if (lastUserMsg && lastUserMsg.role === 'user') {
        const input = document.getElementById('user-input');
        input.value = lastUserMsg.content;
        input.dispatchEvent(new Event('input'));
        sendMessage();
    }
}

/* ---- Share / QR Code ---- */
function shareMessage(btn) {
    const msgEl = btn.closest('.message');
    const bubbles = Array.from(document.querySelectorAll('.message--ai'));
    const idx = bubbles.indexOf(msgEl);
    const shareUrl = window.location.origin + '/share/' + encodeURIComponent(currentSessionId) + '?msg=' + idx;

    const existingOverlay = document.querySelector('.share-qr-overlay');
    if (existingOverlay) existingOverlay.remove();

    const overlay = document.createElement('div');
    overlay.className = 'share-qr-overlay';
    overlay.innerHTML =
        '<div class="share-qr-backdrop" onclick="this.parentElement.remove()"></div>' +
        '<div class="share-qr-panel">' +
        '<div class="share-qr-header">扫描二维码在手机上查看</div>' +
        '<div class="share-qr-code" id="qrcode"></div>' +
        '<div class="share-qr-url">' + escapeHtml(shareUrl) + '</div>' +
        '<button class="share-qr-close" onclick="this.closest(\'.share-qr-overlay\').remove()">关闭</button>' +
        '</div>';
    document.body.appendChild(overlay);

    if (typeof QRCode !== 'undefined') {
        new QRCode(document.getElementById('qrcode'), {
            text: shareUrl,
            width: 180,
            height: 180,
            colorDark: '#32f08c',
            colorLight: '#1a1b1d',
            correctLevel: QRCode.CorrectLevel.H,
        });
    } else {
        document.getElementById('qrcode').textContent = '请扫描上方链接';
    }
}

/* ---- Session List ---- */
function renderSessionList() {
    const list = document.getElementById('session-list');
    list.innerHTML = '';
    for (const [id, msgs] of Object.entries(sessions)) {
        const item = document.createElement('div');
        item.className = 'session-item' + (id === currentSessionId ? ' session-item--active' : '');
        const displayName = getSessionDisplayName(id, msgs);
        const nameSpan = document.createElement('span');
        nameSpan.className = 'session-item__preview';
        nameSpan.textContent = displayName;
        nameSpan.ondblclick = function(e) {
            e.stopPropagation();
            startRenameSession(id, this);
        };
        const delBtn = document.createElement('button');
        delBtn.className = 'session-item__del';
        delBtn.textContent = '×';
        delBtn.onclick = function(e) { deleteSession(id, e); };
        item.appendChild(nameSpan);
        item.appendChild(delBtn);
        item.onclick = () => switchSession(id);
        list.appendChild(item);
    }
}

function renderHistory() {
    const msgs = getCurrentMessages();
    if (msgs.length === 0) return;
    const container = document.getElementById('messages');
    const welcome = container.querySelector('.message--ai');
    if (welcome && !welcome.id) welcome.remove();
    for (const msg of msgs) {
        if (msg.role === 'user') {
            appendUserMessageEl(msg.content, container);
        } else if (msg.role === 'assistant') {
            appendAiMessageEl(msg.content, container);
        }
    }
}

/* ---- Model Selector ---- */
function getSelectedModel() {
    const sel = document.getElementById('model-select');
    return sel ? sel.value : 'minimax-m2.5-free';
}

async function loadModels() {
    const sel = document.getElementById('model-select');
    if (!sel) return;
    const saved = localStorage.getItem('selected_model');
    try {
        const resp = await fetch('/models');
        const data = await resp.json();
        if (data.ok && data.models.length > 0) {
            sel.innerHTML = '';
            for (const m of data.models) {
                const id = m.id || m.model_id || m;
                const name = m.name || m.id || m.model_id || m;
                const opt = document.createElement('option');
                opt.value = id;
                opt.textContent = name;
                sel.appendChild(opt);
            }
        }
    } catch {}
    if (saved && sel.querySelector(`option[value="${saved}"]`)) {
        sel.value = saved;
    }
}

function onModelChange() {
    const val = document.getElementById('model-select').value;
    try { localStorage.setItem('selected_model', val); } catch {}
}

/* ---- Markdown Rendering ---- */
const CODE_BLOCK_RE = /```(\S*)\n([\s\S]*?)```/g;
const FILE_WRITE_RE = /^文件写操作:\s*(.+)$/m;

function escapeHtml(str) {
    var d = document.createElement('div');
    d.textContent = str;
    return d.innerHTML;
}

function applyInline(str) {
    return str
        .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
        .replace(/\*(.+?)\*/g, '<em>$1</em>')
        .replace(/`([^`]+)`/g, '<code>$1</code>')
        .replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
}

function renderBlockContent(str) {
    if (!str) return '';
    var lines = str.split('\n');
    var html = '';
    var inList = false;
    var listType = '';

    function closeList() {
        if (inList) {
            html += (listType === 'ul' ? '</ul>' : '</ol>');
            inList = false;
        }
    }

    var inTable = false;
    var tableRows = [];

    function closeTable() {
        if (!inTable) return;
        inTable = false;
        if (tableRows.length < 2) {
            for (var t = 0; t < tableRows.length; t++) {
                html += '<p>' + applyInline(escapeHtml(tableRows[t])) + '</p>';
            }
            tableRows = [];
            return;
        }
        html += '<table><thead><tr>';
        var headerCells = tableRows[0].split('|').filter(function(c) { return c.trim() !== ''; });
        for (var i = 0; i < headerCells.length; i++) {
            html += '<th>' + applyInline(escapeHtml(headerCells[i].trim())) + '</th>';
        }
        html += '</tr></thead><tbody>';
        for (var r = 2; r < tableRows.length; r++) {
            var cells = tableRows[r].split('|').filter(function(c) { return c.trim() !== ''; });
            html += '<tr>';
            for (var c = 0; c < cells.length; c++) {
                html += '<td>' + applyInline(escapeHtml(cells[c].trim())) + '</td>';
            }
            html += '</tr>';
        }
        html += '</tbody></table>';
        tableRows = [];
    }

    for (var i = 0; i < lines.length; i++) {
        var line = lines[i];

        if (line.trim().startsWith('|') && line.trim().endsWith('|')) {
            closeList();
            inTable = true;
            tableRows.push(line.trim());
            continue;
        }

        closeTable();

        var h = line.match(/^(#{1,6})\s+(.+)$/);
        if (h) { html += '<h' + h[1].length + '>' + applyInline(escapeHtml(h[2])) + '</h' + h[1].length + '>'; continue; }

        if (/^-{3,}$/.test(line)) { html += '<hr>'; continue; }

        var bq = line.match(/^>\s?(.*)$/);
        if (bq) { html += '<blockquote>' + applyInline(escapeHtml(bq[1] || '')) + '</blockquote>'; continue; }

        var ul = line.match(/^[-*+]\s+(.+)$/);
        if (ul) {
            if (!inList || listType !== 'ul') { closeList(); html += '<ul>'; inList = true; listType = 'ul'; }
            html += '<li>' + applyInline(escapeHtml(ul[1])) + '</li>';
            continue;
        }

        var ol = line.match(/^(\d+)\.\s+(.+)$/);
        if (ol) {
            if (!inList || listType !== 'ol') { closeList(); html += '<ul>'; inList = true; listType = 'ol'; }
            html += '<li>' + applyInline(escapeHtml(ol[2])) + '</li>';
            continue;
        }

        closeList();
        if (line.trim()) {
            html += '<p>' + applyInline(escapeHtml(line)) + '</p>';
        }
    }
    closeList();
    closeTable();

    return html;
}
    }

    for (var i = 0; i < lines.length; i++) {
        var line = lines[i];

        var h = line.match(/^(#{1,6})\s+(.+)$/);
        if (h) { closeList(); html += '<h' + h[1].length + '>' + applyInline(escapeHtml(h[2])) + '</h' + h[1].length + '>'; continue; }

        if (/^-{3,}$/.test(line)) { closeList(); html += '<hr>'; continue; }

        var bq = line.match(/^>\s?(.*)$/);
        if (bq) { closeList(); html += '<blockquote>' + applyInline(escapeHtml(bq[1] || '')) + '</blockquote>'; continue; }

        var ul = line.match(/^[-*+]\s+(.+)$/);
        if (ul) {
            if (!inList || listType !== 'ul') { closeList(); html += '<ul>'; inList = true; listType = 'ul'; }
            html += '<li>' + applyInline(escapeHtml(ul[1])) + '</li>';
            continue;
        }

        var ol = line.match(/^(\d+)\.\s+(.+)$/);
        if (ol) {
            if (!inList || listType !== 'ol') { closeList(); html += '<ol>'; inList = true; listType = 'ol'; }
            html += '<li>' + applyInline(escapeHtml(ol[2])) + '</li>';
            continue;
        }

        closeList();
        if (line.trim()) {
            html += '<p>' + applyInline(escapeHtml(line)) + '</p>';
        }
    }
    closeList();

    // Render tables: detect consecutive rows with |
    html = html.replace(/((?:<p>\|.*?\|<\/p>\n?)+)/g, function(tableBlock) {
        var rows = tableBlock.match(/\|(.+?)\|/g);
        if (!rows || rows.length < 2) return tableBlock;
        var out = '<table><thead><tr>';
        var headers = rows[0].slice(1, -1).split('|');
        for (var i = 0; i < headers.length; i++) {
            out += '<th>' + applyInline(escapeHtml(headers[i].trim())) + '</th>';
        }
        out += '</tr></thead><tbody>';
        for (var r = 2; r < rows.length; r++) {
            var cells = rows[r].slice(1, -1).split('|');
            out += '<tr>';
            for (var c = 0; c < cells.length; c++) {
                out += '<td>' + applyInline(escapeHtml(cells[c].trim())) + '</td>';
            }
            out += '</tr>';
        }
        out += '</tbody></table>';
        return out;
    });

    return html;
}

function renderMarkdown(text) {
    var html = '';
    var lastIndex = 0;
    var match;
    var re = new RegExp(CODE_BLOCK_RE.source, 'g');
    while ((match = re.exec(text)) !== null) {
        var before = text.slice(lastIndex, match.index);
        if (before) html += renderBlockContent(before);

        var lang = match[1] || '';
        var code = match[2];
        var fwMatch = lang.match(FILE_WRITE_RE);
        if (fwMatch) {
            var filePath = fwMatch[1].trim();
            html += '<div class="file-write-block">' +
                '<div class="file-write-header">' +
                '<span class="file-write-icon">📝</span>' +
                '<span class="file-write-path">' + escapeHtml(filePath) + '</span>' +
                '<button class="file-write-apply" data-path="' + escapeHtml(filePath) + '" onclick="applyFileWrite(this)">应用</button>' +
                '</div>' +
                '<pre><code class="hljs">' + escapeHtml(code) + '</code></pre></div>';
        } else {
            var highlighted;
            if (lang && hljs.getLanguage(lang)) {
                highlighted = hljs.highlight(code, { language: lang }).value;
            } else {
                highlighted = escapeHtml(code);
            }
            var previewLangs = ['html', 'htm', 'svg', 'xml'];
            var showPreview = lang && previewLangs.includes(lang.toLowerCase());
            html += '<pre style="position:relative">' +
                (showPreview ? '<button class="code-preview-btn" onclick="event.stopPropagation()">▶ 预览</button>' : '') +
                '<code class="hljs' + (lang ? ' language-' + lang : '') + '">' + highlighted + '</code></pre>';
        }
        lastIndex = match.index + match[0].length;
    }
    var remaining = text.slice(lastIndex);
    if (remaining) html += renderBlockContent(remaining);
    return html;
}

/* ---- File Write / Diff ---- */
async function applyFileWrite(btn) {
    const path = btn.getAttribute('data-path');
    const codeEl = btn.closest('.file-write-block').querySelector('pre code');
    const newContent = codeEl.textContent;
    let oldContent = '';
    try {
        const resp = await fetch('/fs/read', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({ path, encoding: 'utf-8' })
        });
        const data = await resp.json();
        if (data.ok) oldContent = data.content;
    } catch {}
    showDiffOverlay(path, oldContent, newContent);
}

function showDiffOverlay(path, oldContent, newContent) {
    const overlay = document.getElementById('diff-overlay');
    const pathEl = document.getElementById('diff-path');
    const contentEl = document.getElementById('diff-content');
    pathEl.textContent = path;
    const oldLines = (oldContent || '').split('\n');
    const newLines = newContent.split('\n');
    const maxLen = Math.max(oldLines.length, newLines.length);
    let html = '<table class="diff-table"><thead><tr><th class="diff-old">旧版本</th><th class="diff-new">新版本</th></tr></thead><tbody>';
    for (let i = 0; i < maxLen; i++) {
        const o = oldLines[i] !== undefined ? oldLines[i] : '';
        const n = newLines[i] !== undefined ? newLines[i] : '';
        const same = o === n;
        const clsOld = same ? '' : ' diff-line--removed';
        const clsNew = same ? '' : ' diff-line--added animated-bg-pulse';
        html += '<tr>' +
            '<td class="diff-line' + clsOld + '"><span class="diff-ln">' + (i + 1) + '</span>' + escapeHtml(o) + '</td>' +
            '<td class="diff-line' + clsNew + '"><span class="diff-ln">' + (i + 1) + '</span>' + escapeHtml(n) + '</td>' +
            '</tr>';
    }
    html += '</tbody></table>';
    contentEl.innerHTML = html;
    overlay.classList.add('diff-overlay--visible');
    overlay.dataset.path = path;
    overlay.dataset.content = newContent;
}

function closeDiffOverlay() {
    document.getElementById('diff-overlay').classList.remove('diff-overlay--visible');
}

async function confirmDiffApply() {
    const overlay = document.getElementById('diff-overlay');
    const path = overlay.dataset.path;
    const content = overlay.dataset.content;
    const btn = document.querySelector('.file-write-apply[data-path="' + path.replace(/"/g, '&quot;') + '"]');
    if (btn) { btn.disabled = true; btn.textContent = '写入中...'; }
    try {
        const resp = await fetch('/fs/write', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({ path, content })
        });
        const data = await resp.json();
        if (btn) {
            if (data.ok) {
                btn.textContent = '✅ 已应用';
                btn.style.background = 'var(--bg-brand)';
                btn.style.color = '#0c0c0d';
            } else {
                btn.textContent = '❌ 失败: ' + data.error;
            }
        }
    } catch (e) {
        if (btn) btn.textContent = '❌ 网络错误';
    }
    closeDiffOverlay();
    if (btn) setTimeout(() => { btn.disabled = false; btn.textContent = '应用'; btn.style = ''; }, 3000);
}

/* ---- Folder Mounting ---- */
async function checkMountStatus() {
    try {
        const resp = await fetch('/fs/status');
        const data = await resp.json();
        if (data.ok && data.mounted) {
            setMountedUI(data.path, data.rag);
        }
    } catch {}
}

async function pickFolder() {
    try {
        const input = document.createElement('input');
        input.type = 'file';
        input.webkitdirectory = true;
        input.onchange = async function() {
            if (input.files && input.files[0]) {
                const f = input.files[0];
                const relPath = f.webkitRelativePath;
                const folderPath = f.path.substring(0, f.path.length - relPath.length).replace(/[\\/]$/, '');
                doMount(folderPath);
            }
        };
        input.click();
    } catch (e) {
        if (e.name !== 'AbortError' && e.name !== 'SecurityError') {
            alert('选择文件夹失败: ' + e.message);
        }
    }
}

async function doMount(path) {
    document.getElementById('pick-folder-btn').disabled = true;
    document.getElementById('pick-folder-btn').textContent = '⏳ 索引中...';
    try {
        const resp = await fetch('/fs/mount', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({ path })
        });
        const data = await resp.json();
        if (data.ok) {
            setMountedUI(data.path, { files: data.indexed_files, chunks: data.total_chunks });
            updateContextStats();
            triggerFolderAnalysis(data.path, data.indexed_files, data.total_chunks);
        } else {
            alert('挂载失败: ' + data.error);
            document.getElementById('pick-folder-btn').disabled = false;
            document.getElementById('pick-folder-btn').textContent = '📂 选择文件夹';
        }
    } catch (e) {
        alert('网络错误: ' + e.message);
        document.getElementById('pick-folder-btn').disabled = false;
        document.getElementById('pick-folder-btn').textContent = '📂 选择文件夹';
    }
}

function setMountedUI(path, ragStats) {
    document.getElementById('pick-folder-btn').textContent = '📂 已挂载';
    document.getElementById('mount-status').textContent = path;
    document.getElementById('reindex-btn').style.display = '';
    if (ragStats) {
        const rs = document.getElementById('rag-status');
        rs.textContent = '📚 ' + ragStats.files + ' 文件 / ' + ragStats.chunks + ' 片段';
        rs.style.display = '';
    }
}

function triggerFolderAnalysis(path, fileCount, chunkCount) {
    const ta = document.getElementById('user-input');
    const msg = '请分析挂载的文件夹 "' + path + '"，共索引了 ' + fileCount + ' 个文件，' + chunkCount + ' 个片段。请总结文件夹的项目结构、功能和技术栈。';
    ta.value = msg;
    ta.dispatchEvent(new Event('input'));
    sendMessage();
}

async function reindexFolder() {
    const rs = document.getElementById('rag-status');
    rs.textContent = '📚 重新索引中...';
    try {
        const resp = await fetch('/fs/reindex', { method: 'POST' });
        const data = await resp.json();
        if (data.ok) {
            rs.textContent = '📚 ' + data.indexed_files + ' 文件 / ' + data.total_chunks + ' 片段';
            updateContextStats();
        } else {
            rs.textContent = '❌ 索引失败';
        }
    } catch {
        rs.textContent = '❌ 网络错误';
    }
}

/* ---- Panel Toggles ---- */
function toggleLeftSidebar() {
    const sidebar = document.getElementById('sidebar-left');
    const toggle = document.getElementById('toggle-left');
    const collapsed = sidebar.classList.toggle('sidebar--collapsed');
    toggle.style.display = collapsed ? '' : 'none';
    try { localStorage.setItem('sidebar_left_collapsed', collapsed ? '1' : '0'); } catch {}
}

function toggleRightPanel() {
    const panel = document.getElementById('sidebar-right');
    const toggle = document.getElementById('toggle-right');
    panel.classList.toggle('sidebar--collapsed');
    try { localStorage.setItem('sidebar_right_collapsed', panel.classList.contains('sidebar--collapsed') ? '1' : '0'); } catch {}
}

function restorePanelStates() {
    try {
        if (localStorage.getItem('sidebar_left_collapsed') === '1') {
            document.getElementById('sidebar-left').classList.add('sidebar--collapsed');
            document.getElementById('toggle-left').style.display = '';
        }
        if (localStorage.getItem('sidebar_right_collapsed') === '1') {
            document.getElementById('sidebar-right').classList.add('sidebar--collapsed');
        }
    } catch {}
}

/* ---- Context Stats ---- */
async function updateContextStats() {
    try {
        const resp = await fetch('/context/stats?session_id=' + encodeURIComponent(currentSessionId));
        const data = await resp.json();
        if (!data.ok) return;
        document.getElementById('rag-stat-files').textContent = data.rag_files + ' 个文件';
        document.getElementById('rag-stat-chunks').textContent = data.rag_chunks + ' 个片段';
        document.getElementById('ctx-stat-chars').textContent = (data.context_chars || 0).toLocaleString() + ' 字符';
        document.getElementById('ctx-stat-tokens').textContent = (data.context_tokens || 0).toLocaleString() + ' tokens';
        document.getElementById('panel-mount-path').textContent = data.mount_path || '未挂载';
        document.getElementById('session-input-tokens').textContent = (data.session_input_tokens || 0).toLocaleString();
        document.getElementById('session-output-tokens').textContent = (data.session_output_tokens || 0).toLocaleString();
    } catch {}
}

/* ---- Input Handling ---- */
document.addEventListener('DOMContentLoaded', function() {
    const inputEl = document.getElementById('user-input');
    inputEl.addEventListener('input', function() {
        this.style.height = 'auto';
        this.style.height = Math.min(this.scrollHeight, 200) + 'px';
    });
    inputEl.addEventListener('keydown', function(e) {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            sendMessage();
        }
    });
});

/* ---- Drag-and-Drop Files ---- */
(function() {
    const dropZone = document.getElementById('main-area');
    let dragCounter = 0;

    dropZone.addEventListener('dragenter', function(e) {
        e.preventDefault();
        dragCounter++;
        dropZone.classList.add('drag-over');
    });
    dropZone.addEventListener('dragleave', function(e) {
        e.preventDefault();
        dragCounter--;
        if (dragCounter <= 0) { dragCounter = 0; dropZone.classList.remove('drag-over'); }
    });
    dropZone.addEventListener('dragover', function(e) {
        e.preventDefault();
    });
    dropZone.addEventListener('drop', async function(e) {
        e.preventDefault();
        dragCounter = 0;
        dropZone.classList.remove('drag-over');
        const items = e.dataTransfer.items;
        const files = e.dataTransfer.files;
        let filePath = '';
        if (items && items.length > 0) {
            const entry = items[0].webkitGetAsEntry ? items[0].webkitGetAsEntry() : null;
            if (entry && entry.isFile) {
                try {
                    const file = await new Promise((res, rej) => { entry.file(res, rej); });
                    filePath = file.path || file.name;
                } catch {}
            }
        }
        if (!filePath && files && files.length > 0) {
            filePath = files[0].path || files[0].name;
        }
        if (filePath) {
            const ta = document.getElementById('user-input');
            ta.value = (ta.value ? ta.value + '\n' : '') + '📄 ' + filePath;
            ta.dispatchEvent(new Event('input'));
            const history = getCurrentMessages().map(m => ({ role: m.role, content: m.content }));
            lastPayload = { message: ta.value, history: history, model: getSelectedModel() };
            streamClient.reset();
            showTypingUI();
            streamClient.connect(lastPayload);
        }
    });
})();

/* ---- Live Code Preview ---- */
document.addEventListener('click', function(e) {
    const btn = e.target.closest('.code-preview-btn');
    if (!btn) return;
    const code = btn.parentElement.nextElementSibling.textContent;
    const overlay = document.createElement('div');
    overlay.className = 'preview-overlay';
    overlay.innerHTML = '<div class="preview-header"><span>预览</span><button class="toolbar-btn" onclick="this.closest(\'.preview-overlay\').remove()">✕</button></div><iframe class="preview-iframe" sandbox="allow-scripts"></iframe>';
    document.body.appendChild(overlay);
    const iframe = overlay.querySelector('iframe');
    iframe.contentDocument.open();
    iframe.contentDocument.write(code);
    iframe.contentDocument.close();
});

/* ---- Voice Input (Backend Transcription) ---- */
let mediaRecorder = null;
let audioChunks = [];
let isRecording = false;

function toggleVoiceInput() {
    if (isRecording) {
        stopVoiceInput();
        return;
    }

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        alert('当前浏览器不支持录音');
        return;
    }

    const btn = document.getElementById('voice-btn');
    audioChunks = [];

    navigator.mediaDevices.getUserMedia({ audio: true }).then(function(stream) {
        mediaRecorder = new MediaRecorder(stream, { mimeType: 'audio/webm' });
        mediaRecorder.ondataavailable = function(e) {
            if (e.data.size > 0) audioChunks.push(e.data);
        };
        mediaRecorder.onstop = function() {
            stream.getTracks().forEach(function(t) { t.stop(); });
            const blob = new Blob(audioChunks, { type: 'audio/webm' });
            sendAudioForTranscription(blob);
        };
        mediaRecorder.start();
        isRecording = true;
        btn.classList.add('toolbar-btn--recording');
    }).catch(function() {
        alert('无法访问麦克风');
    });
}

function stopVoiceInput() {
    if (mediaRecorder && mediaRecorder.state !== 'inactive') {
        mediaRecorder.stop();
    }
    isRecording = false;
    document.getElementById('voice-btn').classList.remove('toolbar-btn--recording');
}

async function sendAudioForTranscription(blob) {
    const btn = document.getElementById('voice-btn');
    btn.textContent = '⏳';
    try {
        const formData = new FormData();
        formData.append('file', blob, 'recording.webm');
        const resp = await fetch('/voice/transcribe', { method: 'POST', body: formData });
        const data = await resp.json();
        if (data.ok && data.text) {
            const input = document.getElementById('user-input');
            input.value = (input.value ? input.value + ' ' : '') + data.text;
            input.dispatchEvent(new Event('input'));
        } else {
            alert('语音识别失败: ' + (data.error || '未知错误'));
        }
    } catch (e) {
        alert('语音识别请求失败: ' + e.message);
    }
    btn.innerHTML = '<svg id="voice-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" y1="19" x2="12" y2="22"/></svg>';
}

/* ---- Virtual Scrolling ---- */
const VIRTUAL_THRESHOLD = 50;
let _virtualObserver = null;

function initVirtualScroll() {
    if (_virtualObserver) _virtualObserver.disconnect();
    const container = document.getElementById('messages');
    _virtualObserver = new IntersectionObserver(function(entries) {
        for (const entry of entries) {
            const msg = entry.target;
            if (!msg.classList.contains('message')) continue;
            if (!entry.isIntersecting) {
                if (container.childElementCount > VIRTUAL_THRESHOLD) {
                    msg.style.display = 'none';
                }
            } else {
                msg.style.display = '';
            }
        }
    }, { root: container, rootMargin: '200px 0px 200px 0px' });
}

function observeMessages() {
    if (!_virtualObserver) initVirtualScroll();
    document.querySelectorAll('#messages > .message').forEach(function(el) {
        if (_virtualObserver) _virtualObserver.observe(el);
    });
}

const _origRenderHistory = renderHistory;
renderHistory = function() {
    _origRenderHistory();
    observeMessages();
};

const _origRender = renderSessionList;
renderSessionList = function() {
    _origRender();
    observeMessages();
};

/* ---- PWA ---- */
if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('/sw.js').catch(function() {});
}

/* ---- Init ---- */
checkMountStatus();
renderSessionList();
renderHistory();
loadModels();
restorePanelStates();
updateContextStats();
initVirtualScroll();
setInterval(updateContextStats, 5000);
setInterval(loadModels, 300000);
