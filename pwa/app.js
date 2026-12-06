// AI-TAMADA — PWA Application Logic (Этап 15)

const API_BASE = 'http://localhost:3000';  // Open WebUI
const N8N_WEBHOOK = 'http://localhost:5678/webhook/tamada';
const AUTH_TOKEN = localStorage.getItem('tamada_token') || '';

// --- Навигация ---
function switchView(viewName) {
    document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
    document.getElementById(`view-${viewName}`).classList.add('active');
    document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
    document.querySelector(`[data-view="${viewName}"]`).classList.add('active');
}

// --- Чат ---
async function sendMessage() {
    const input = document.getElementById('chat-input');
    const text = input.value.trim();
    if (!text) return;

    addMessage('user', text);
    input.value = '';

    try {
        const resp = await fetch(N8N_WEBHOOK, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                message: text,
                user: 'tsar_batyushka',
                role: 'creator',
            }),
        });
        const data = await resp.json();
        addMessage('assistant', data.response || '...');
    } catch (e) {
        addMessage('assistant', 'Ошибка: ' + e.message);
    }
}

function addMessage(role, text) {
    const container = document.getElementById('chat-messages');
    const msg = document.createElement('div');
    msg.style.cssText = `padding: 8px 12px; margin: 4px 0; border-radius: 8px; ${
        role === 'user' ? 'background: #e94560; text-align: right;' : 'background: #0f3460;'
    }`;
    msg.textContent = text;
    container.appendChild(msg);
    container.scrollTop = container.scrollHeight;
}

// --- Голосовой ввод (через Web Speech API) ---
function startVoiceInput() {
    const recognition = new (window.SpeechRecognition || window.webkitSpeechRecognition)();
    recognition.lang = 'ru-RU';
    recognition.interimResults = false;

    recognition.onresult = (event) => {
        const text = event.results[0][0].transcript;
        document.getElementById('chat-input').value = text;
    };

    recognition.onerror = (event) => {
        alert('Ошибка распознавания: ' + event.error);
    };

    recognition.start();
}

// --- Устройства ---
async function toggleDevice(device) {
    if (!confirm(`Управлять устройством ${device}?`)) return;

    try {
        const resp = await fetch(`${N8N_WEBHOOK}`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                message: `Переключи ${device}`,
                user: 'tsar_batyushka',
                role: 'creator',
            }),
        });
        const data = await resp.json();
        alert(data.response || 'Готово');
    } catch (e) {
        alert('Ошибка: ' + e.message);
    }
}

async function runScenario(scenario) {
    if (!confirm(`Запустить сценарий ${scenario}?`)) return;

    try {
        const resp = await fetch(`${N8N_WEBHOOK}`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                message: `Запусти скил ${scenario}`,
                user: 'tsar_batyushka',
                role: 'creator',
            }),
        });
        const data = await resp.json();
        alert(data.response || 'Сценарий запущен');
    } catch (e) {
        alert('Ошибка: ' + e.message);
    }
}

// --- Запись голоса (Этап 16) ---
let mediaRecorder = null;
let audioChunks = [];
let recordTimer = null;
let recordSeconds = 0;
let isRecording = false;

async function toggleRecording() {
    if (isRecording) {
        stopRecording();
    } else {
        await startRecording();
    }
}

async function startRecording() {
    try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        mediaRecorder = new MediaRecorder(stream);
        audioChunks = [];

        mediaRecorder.ondataavailable = (event) => {
            audioChunks.push(event.data);
        };

        mediaRecorder.onstop = uploadVoiceSample;

        mediaRecorder.start();
        isRecording = true;
        recordSeconds = 0;

        document.getElementById('record-btn').classList.add('recording');
        document.getElementById('record-btn').textContent = '⏹';
        document.getElementById('record-status').textContent = 'Запись...';

        recordTimer = setInterval(() => {
            recordSeconds++;
            const mins = String(Math.floor(recordSeconds / 60)).padStart(2, '0');
            const secs = String(recordSeconds % 60).padStart(2, '0');
            document.getElementById('record-timer').textContent = `${mins}:${secs}`;

            // Авто-стоп через 30 секунд
            if (recordSeconds >= 30) {
                stopRecording();
            }
        }, 1000);

    } catch (e) {
        alert('Ошибка доступа к микрофону: ' + e.message);
    }
}

function stopRecording() {
    if (mediaRecorder && mediaRecorder.state !== 'inactive') {
        mediaRecorder.stop();
    }
    if (recordTimer) {
        clearInterval(recordTimer);
    }
    isRecording = false;

    document.getElementById('record-btn').classList.remove('recording');
    document.getElementById('record-btn').textContent = '🎤';
    document.getElementById('record-status').textContent = 'Обработка...';
}

async function uploadVoiceSample() {
    const audioBlob = new Blob(audioChunks, { type: 'audio/webm' });
    const formData = new FormData();
    formData.append('voice_sample', audioBlob, 'voice_sample.webm');
    formData.append('username', 'tsar_batyushka');
    formData.append('duration', recordSeconds);

    try {
        const resp = await fetch(`${API_BASE}/api/voice/upload`, {
            method: 'POST',
            body: formData,
        });
        const data = await resp.json();
        document.getElementById('record-status').textContent =
            `Голос загружен! Обучение RVC: ${data.training_id || 'в процессе'}`;
    } catch (e) {
        document.getElementById('record-status').textContent = 'Ошибка: ' + e.message;
    }
}

// --- Service Worker регистрация ---
if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('/sw.js')
        .then(() => console.log('SW зарегистрирован'))
        .catch(e => console.error('SW ошибка:', e));
}

// --- Загрузка профиля ---
function loadProfile() {
    const username = localStorage.getItem('tamada_username') || 'Царь Батюшка';
    const role = localStorage.getItem('tamada_role') || 'Создатель';
    document.getElementById('profile-name').textContent = username;
    document.getElementById('profile-role').textContent = role;
    document.getElementById('user-info').textContent = username;
}

loadProfile();
