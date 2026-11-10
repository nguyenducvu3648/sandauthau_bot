// API Base URL
const API_URL = 'http://localhost:8000';

// Session ID
let SESSION_ID = newSessionId();
document.getElementById('sessionId').textContent = SESSION_ID;

const queryInput = document.getElementById('queryInput');
const chatPanel = document.getElementById('chatPanel');
const sendBtn = document.getElementById('sendBtn');

queryInput.addEventListener('keypress', (e) => {
    if (e.key === 'Enter' && !sending) sendMessage();
});

let sending = false;
let turnCount = 0;

function newSessionId() {
    return 'session_' + Math.random().toString(36).slice(2, 11);
}

// Gửi 1 lượt chat. Backend tự quyết cách search dựa trên câu hỏi.
async function sendMessage() {
    const query = queryInput.value.trim();
    if (!query || sending) return;

    sending = true;
    sendBtn.disabled = true;
    queryInput.value = '';

    appendUserTurn(query);
    const turn = appendAssistantTurn();
    setChatStatus('<span class="loading"><span class="spinner"></span> Đang tìm...</span>');
    showDocsLoading();

    let answerText = '';

    try {
        const response = await fetch(`${API_URL}/search/v4/answer`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ query, top_k: 10, session_id: SESSION_ID })
        });

        if (!response.ok) throw new Error(`HTTP ${response.status}`);

        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = '';

        while (true) {
            const { done, value } = await reader.read();
            if (done) break;

            buffer += decoder.decode(value, { stream: true });
            const lines = buffer.split('\n');
            buffer = lines.pop();

            for (const line of lines) {
                if (!line.startsWith('data: ')) continue;

                let data;
                try {
                    data = JSON.parse(line.slice(6));
                } catch {
                    continue;  // chunk SSE chưa trọn vẹn
                }

                if (data.type === 'metadata') {
                    renderDocs(data);
                    setTurnMeta(turn, data);
                    setChatStatus('<span class="loading"><span class="spinner"></span> Đang trả lời...</span>');
                } else if (data.type === 'chunk') {
                    answerText += data.content;
                    renderBubble(turn, answerText, false);
                } else if (data.type === 'citations') {
                    answerText += '\n' + data.content;
                    renderBubble(turn, answerText, true);
                } else if (data.type === 'error') {
                    answerText += `\n\n⚠️ ${data.content}`;
                    renderBubble(turn, answerText, true);
                } else if (data.type === 'done') {
                    renderBubble(turn, answerText, true);
                }
            }
        }

        if (!answerText) renderBubble(turn, '(không có câu trả lời)', true);
        setChatStatus('');
    } catch (error) {
        console.error('Chat error:', error);
        renderBubble(turn, `⚠️ Lỗi: ${error.message}`, true);
        setChatStatus('<span style="color: #e74c3c;">✗ Lỗi</span>');
        showDocsError(error.message);
    } finally {
        sending = false;
        sendBtn.disabled = false;
        queryInput.focus();
    }
}

// ---- Chat rendering ----

function clearChatEmptyState() {
    const empty = chatPanel.querySelector('.empty-state');
    if (empty) chatPanel.innerHTML = '';
}

function appendUserTurn(text) {
    clearChatEmptyState();
    const div = document.createElement('div');
    div.className = 'turn turn-user';
    div.innerHTML = `<div class="bubble bubble-user">${escapeHtml(text)}</div>`;
    chatPanel.appendChild(div);
    scrollChatToBottom();
}

function appendAssistantTurn() {
    clearChatEmptyState();
    turnCount += 1;

    const div = document.createElement('div');
    div.className = 'turn turn-assistant';
    div.innerHTML = `
        <div class="bubble bubble-assistant" id="bubble-${turnCount}"><span class="cursor"></span></div>
        <div class="turn-meta" id="meta-${turnCount}"></div>
    `;
    chatPanel.appendChild(div);
    scrollChatToBottom();

    return turnCount;
}

function renderBubble(turn, text, isDone) {
    const bubble = document.getElementById(`bubble-${turn}`);
    if (!bubble) return;

    const formatted = formatAnswer(text);
    bubble.innerHTML = isDone ? formatted : `${formatted}<span class="cursor"></span>`;
    scrollChatToBottom();
}

function setTurnMeta(turn, metadata) {
    const meta = document.getElementById(`meta-${turn}`);
    if (!meta) return;

    const method = metadata.method || 'unknown';
    const color = methodColor(method);
    const parts = [`<span class="badge" style="background:${color};color:white;">${method}</span>`];

    if (method !== 'casual') {
        parts.push(`${metadata.total_docs} gói khớp`);
    }
    parts.push(`${metadata.took_ms.toFixed(0)}ms`);

    meta.innerHTML = parts.join(' · ');
}

function methodColor(method) {
    const colors = {
        hybrid: '#9b59b6',
        filter_only: '#f39c12',
        fastpath: '#3498db',
        pagination: '#27ae60',
        casual: '#16a085'
    };
    return colors[method] || '#7f8c8d';
}

function formatAnswer(text) {
    return escapeHtml(text)
        .replace(/\[(\d+)\]/g, '<span class="citation">[$1]</span>')
        .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
        .replace(/\n/g, '<br>');
}

function setChatStatus(html) {
    document.getElementById('chatStatus').innerHTML = html;
}

function scrollChatToBottom() {
    chatPanel.scrollTop = chatPanel.scrollHeight;
}

// ---- Docs panel (lượt hiện tại) ----

function renderDocs(metadata) {
    const panel = document.getElementById('docsPanel');
    const count = document.getElementById('docsCount');
    const docs = metadata.docs || [];

    if (docs.length === 0) {
        const msg = metadata.method === 'casual'
            ? 'Câu hỏi này không cần tra dữ liệu gói thầu'
            : 'Không tìm thấy gói thầu phù hợp';
        panel.innerHTML = `
            <div class="empty-state">
                <div class="empty-state-icon">${metadata.method === 'casual' ? '💬' : '🔍'}</div>
                <p>${msg}</p>
            </div>
        `;
        count.textContent = '0 results';
        return;
    }

    let html = '<div class="metadata">';
    html += `<div class="metadata-row"><span class="metadata-label">Total matched:</span><span class="metadata-value">${metadata.total_docs}</span></div>`;
    html += `<div class="metadata-row"><span class="metadata-label">Latency:</span><span class="metadata-value">${metadata.took_ms.toFixed(0)}ms</span></div>`;
    html += `<div class="metadata-row"><span class="metadata-label">Method:</span><span class="badge" style="background:${methodColor(metadata.method)};color:white;">${metadata.method}</span></div>`;
    html += '</div>';

    docs.forEach((doc, idx) => {
        html += renderDocItem(doc, idx + 1);
    });

    panel.innerHTML = html;
    count.textContent = `${docs.length} / ${metadata.total_docs} results`;
}

function renderDocItem(doc, rank) {
    const price = doc.bid_price ? formatPrice(doc.bid_price) : 'Chưa có thông tin';
    const location = formatLocation(doc.locations);
    const score = doc.score ? doc.score.toFixed(3) : 'N/A';

    return `
        <div class="doc-item">
            <div class="doc-header">
                <div class="doc-title">[${rank}] ${escapeHtml(doc.bid_name)}</div>
                <div class="doc-score">${score}</div>
            </div>
            <div class="doc-field"><strong>Mã số:</strong> ${escapeHtml(doc.bid_no || 'N/A')}</div>
            <div class="doc-field"><strong>Đơn vị:</strong> ${escapeHtml(doc.procuring_entity || 'N/A')}</div>
            <div class="doc-field"><strong>Giá trị:</strong> ${price}</div>
            <div class="doc-field"><strong>Địa điểm:</strong> ${location}</div>
            <div class="doc-field"><strong>Ngày mở thầu:</strong> ${formatDate(doc.bidOpenDate)}</div>
            <div class="doc-field"><strong>Ngày đóng thầu:</strong> ${formatDate(doc.bidCloseDate)}</div>
        </div>
    `;
}

function showDocsLoading() {
    document.getElementById('docsPanel').innerHTML = `
        <div class="empty-state">
            <div class="loading"><span class="spinner"></span> Đang tìm kiếm...</div>
        </div>
    `;
    document.getElementById('docsCount').textContent = 'Loading...';
}

function showDocsError(message) {
    document.getElementById('docsPanel').innerHTML = `
        <div class="empty-state">
            <div class="empty-state-icon">⚠️</div>
            <p style="color: #e74c3c;">Lỗi: ${escapeHtml(message)}</p>
        </div>
    `;
    document.getElementById('docsCount').textContent = 'Error';
}

// ---- Reset ----

async function resetChat() {
    const old = SESSION_ID;
    SESSION_ID = newSessionId();
    document.getElementById('sessionId').textContent = SESSION_ID;
    turnCount = 0;

    chatPanel.innerHTML = `
        <div class="empty-state">
            <div class="empty-state-icon">💭</div>
            <p>Hỏi tôi về gói thầu, hoặc bất cứ điều gì</p>
        </div>
    `;
    document.getElementById('docsPanel').innerHTML = `
        <div class="empty-state">
            <div class="empty-state-icon">📭</div>
            <p>Chưa có kết quả tìm kiếm</p>
        </div>
    `;
    document.getElementById('docsCount').textContent = '0 results';
    setChatStatus('');
    queryInput.value = '';
    queryInput.focus();

    // Xoá session cũ ở backend (không chặn UI nếu lỗi)
    try {
        await fetch(`${API_URL}/search/cache/clear/${old}`, { method: 'POST' });
    } catch (e) {
        console.warn('Clear session failed:', e);
    }
}

// ---- Utilities ----

function formatPrice(price) {
    if (price >= 1_000_000_000) return `${(price / 1_000_000_000).toFixed(1)} tỷ VNĐ`;
    if (price >= 1_000_000) return `${(price / 1_000_000).toFixed(0)} triệu VNĐ`;
    return `${price.toLocaleString('vi-VN')} VNĐ`;
}

function formatLocation(locations) {
    if (!locations || locations.length === 0) return 'N/A';

    const names = locations.slice(0, 3).map(loc => {
        if (typeof loc === 'string') return loc;
        return loc.districtName || loc.wardName || loc.provName || 'N/A';
    });

    return names.join(', ');
}

function formatDate(dateStr) {
    if (!dateStr) return 'N/A';
    try {
        return new Date(dateStr).toLocaleDateString('vi-VN');
    } catch {
        return dateStr;
    }
}

function escapeHtml(text) {
    if (!text) return '';
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}
