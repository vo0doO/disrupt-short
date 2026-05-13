/* ===== DISRUPT — Report Viewer (5-block) ===== */

const COMP_NAMES = {
    cognitive_disruption: 'Когнитивная дизрупция',
    tech_vision: 'Технологическое визионерство',
    discovery: 'Discovery-навыки',
    transformational_leadership: 'Трансформационное лидерство',
    exec_power: 'Исполнительная мощность',
    adaptive_resilience: 'Адаптивная резильентность',
    ecosystem_intelligence: 'Экосистемный интеллект',
    self_renewal: 'Самообновление'
};

const COMP_SHORT = {
    cognitive_disruption: 'Когнит.',
    tech_vision: 'Визион.',
    discovery: 'Discovery',
    transformational_leadership: 'Лидерство',
    exec_power: 'Исполн.',
    adaptive_resilience: 'Резильент.',
    ecosystem_intelligence: 'Экосист.',
    self_renewal: 'Самообн.'
};

const LEVEL_COLORS = { 5: '#00b894', 4: '#00cec9', 3: '#fdcb6e', 2: '#e17055', 1: '#e74c3c' };
const LEVEL_NAMES = { 5: 'Эксперт', 4: 'Уверенный', 3: 'Ограниченный', 2: 'Не владеет', 1: 'Требует развития' };

async function loadReport(sessionId) {
    showPage('report');
    const container = document.getElementById('report-content');
    if (!container) return;

    // Show spinner
    container.innerHTML = `
        <div class="report-spinner">
            <div class="spinner-circle"></div>
            <p>Генерация отчёта...</p>
            <p style="font-size:0.8em;opacity:0.6">LLM анализирует ваши решения. Это может занять 15-30 секунд.</p>
        </div>`;

    let data = null;
    try {
        data = await api('/api/report/' + sessionId);
    } catch (e) {
        try {
            data = await api('/api/report/' + sessionId + '/generate', { method: 'POST' });
        } catch (e2) {
            container.innerHTML = '<div class="report-error">Ошибка генерации отчёта. Попробуйте позже.</div>';
            return;
        }
    }

    if (!data) { container.innerHTML = '<div class="report-error">Нет данных.</div>'; return; }

    const profile = data.block1_profile || {};
    const matrix = data.block2_competency_matrix || {};
    const decisions = data.block3_decision_analysis || {};
    const forecast = data.block4_business_forecast || {};
    const devplan = data.block5_development_plan || {};
    const scores = data.scores || {};
    const justifications = data.justifications || {};

    // Build full report HTML
    container.innerHTML = `
        <!-- BLOCK 1: PROFILE -->
        <section class="report-section">
            <div class="report-header-card">
                <div class="report-meta">
                    <span class="report-date">${data.date ? new Date(data.date).toLocaleDateString('ru-RU', { year: 'numeric', month: 'long', day: 'numeric' }) : ''}</span>
                    <span class="report-badge">DISRUPT SIMULATION</span>
                </div>
                <div class="archetype-badge">${profile.archetype_role || data.archetype || '—'}</div>
                <div class="integral-score">Интегральная оценка: <strong>${profile.integral_score || '—'}</strong>/5</div>
                ${profile.key_insight ? `<div class="key-insight">«${profile.key_insight}»</div>` : ''}
                ${(profile.summary || data.summary) ? `<div class="profile-summary">${profile.summary || data.summary}</div>` : ''}
            </div>
            <div class="radar-section">
                <canvas id="radar-chart" width="500" height="500"></canvas>
            </div>
        </section>

        <!-- BLOCK 2: COMPETENCY MATRIX -->
        <section class="report-section">
            <h2 class="section-title">📊 Матрица компетенций</h2>
            <div id="competency-matrix"></div>
        </section>

        <!-- BLOCK 3: DECISION ANALYSIS -->
        <section class="report-section">
            <h2 class="section-title">⚡ Анализ процесса принятия решений</h2>
            <div class="analysis-grid">
                ${decisions.adaptation_speed ? `<div class="analysis-card">
                    <h4>🔄 Скорость адаптации</h4>
                    <p>${decisions.adaptation_speed}</p>
                </div>` : ''}
                ${decisions.uncertainty_handling ? `<div class="analysis-card">
                    <h4>🎯 Работа с неопределённостью</h4>
                    <p>${decisions.uncertainty_handling}</p>
                </div>` : ''}
                ${decisions.risk_assessment ? `<div class="analysis-card">
                    <h4>⚠️ Цена ошибки</h4>
                    <p>${decisions.risk_assessment}</p>
                </div>` : ''}
            </div>
        </section>

        <!-- BLOCK 4: BUSINESS FORECAST -->
        <section class="report-section">
            <h2 class="section-title">🔮 Бизнес-прогноз (12-18 месяцев)</h2>
            <div class="forecast-grid">
                ${forecast.company_risks ? `<div class="forecast-card risk">
                    <h4>⚠️ Риски для компании</h4>
                    <p>${forecast.company_risks}</p>
                </div>` : ''}
                ${forecast.value_potential ? `<div class="forecast-card opportunity">
                    <h4>💎 Потенциал создания ценности</h4>
                    <p>${forecast.value_potential}</p>
                </div>` : ''}
            </div>
        </section>

        <!-- BLOCK 5: DEVELOPMENT PLAN -->
        <section class="report-section">
            <h2 class="section-title">📈 Индивидуальный план развития</h2>
            <div class="dev-plan-grid">
                ${devplan.recommended_experience ? `<div class="dev-card">
                    <h4>🎯 Рекомендованный опыт</h4>
                    <p>${devplan.recommended_experience}</p>
                </div>` : ''}
                ${devplan.intellectual_diet ? `<div class="dev-card">
                    <h4>📚 Интеллектуальная диета</h4>
                    <p>${devplan.intellectual_diet}</p>
                </div>` : ''}
                ${devplan.mentorship ? `<div class="dev-card">
                    <h4>🧭 Менторство</h4>
                    <p>${devplan.mentorship}</p>
                </div>` : ''}
            </div>
        </section>

        <!-- ACTIONS -->
        <section class="report-section report-actions">
            <button class="btn-primary" onclick="window.open(API+'/api/report/${sessionId}/pdf','_blank')">📄 Скачать PDF</button>
            <button class="btn-secondary" onclick="resetAndNewGame()">🔄 Новая игра</button>
        </section>
    `;

    // Draw radar chart
    drawRadarChart(scores);

    // Render competency matrix
    renderMatrix(matrix, scores, justifications);
}


function renderMatrix(matrix, scores, justifications) {
    const container = document.getElementById('competency-matrix');
    if (!container) return;

    const keys = Object.keys(COMP_NAMES);
    container.innerHTML = keys.map(key => {
        const s = scores[key] || {};
        const m = matrix[key] || {};
        const level = s.level || 1;
        const pct = s.percentage || 0;
        const color = LEVEL_COLORS[level];
        const levelName = LEVEL_NAMES[level];
        const name = COMP_NAMES[key];

        return `<div class="matrix-card">
            <div class="matrix-header">
                <h3>${name}</h3>
                <div class="matrix-score" style="color:${color}">
                    <span class="score-num">${level}</span><span class="score-max">/5</span>
                    <span class="score-label">${levelName}</span>
                </div>
            </div>
            <div class="matrix-bar"><div class="matrix-bar-fill" style="width:${pct}%;background:${color}"></div></div>
            ${m.behavioral_indicators ? `<div class="matrix-detail">
                <strong>Поведенческие индикаторы:</strong> ${m.behavioral_indicators}
            </div>` : ''}
            ${m.strengths ? `<div class="matrix-detail strengths">
                <strong>Сильные стороны:</strong> ${m.strengths}
            </div>` : ''}
            ${m.barriers ? `<div class="matrix-detail barriers">
                <strong>Барьеры:</strong> ${m.barriers}
            </div>` : ''}
        </div>`;
    }).join('');
}


// --- Radar Chart ---
function drawRadarChart(scores) {
    const canvas = document.getElementById('radar-chart');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    const dpr = window.devicePixelRatio || 1;
    const size = 500;
    canvas.width = size * dpr;
    canvas.height = size * dpr;
    canvas.style.width = size + 'px';
    canvas.style.height = size + 'px';
    ctx.scale(dpr, dpr);

    const cx = size / 2, cy = size / 2, r = 180;
    const keys = Object.keys(scores);
    const n = keys.length || 8;
    const step = (2 * Math.PI) / n;

    ctx.clearRect(0, 0, size, size);

    // Grid rings
    for (let f = 0.2; f <= 1.01; f += 0.2) {
        ctx.strokeStyle = 'rgba(255,255,255,0.06)';
        ctx.lineWidth = 1;
        ctx.beginPath();
        for (let i = 0; i <= n; i++) {
            const a = -Math.PI / 2 + i * step;
            const x = cx + r * f * Math.cos(a);
            const y = cy + r * f * Math.sin(a);
            i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
        }
        ctx.stroke();
    }

    // Axis lines
    ctx.strokeStyle = 'rgba(255,255,255,0.04)';
    keys.forEach((_, i) => {
        const a = -Math.PI / 2 + i * step;
        ctx.beginPath();
        ctx.moveTo(cx, cy);
        ctx.lineTo(cx + r * Math.cos(a), cy + r * Math.sin(a));
        ctx.stroke();
    });

    // Data polygon
    ctx.fillStyle = 'rgba(225, 112, 85, 0.15)';
    ctx.strokeStyle = '#E17055';
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    keys.forEach((key, i) => {
        const s = scores[key];
        const val = (s.level || s.percentage / 20 || 1) / 5;
        const a = -Math.PI / 2 + i * step;
        const x = cx + r * val * Math.cos(a);
        const y = cy + r * val * Math.sin(a);
        i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
    });
    ctx.closePath();
    ctx.fill();
    ctx.stroke();

    // Data points
    keys.forEach((key, i) => {
        const s = scores[key];
        const val = (s.level || s.percentage / 20 || 1) / 5;
        const a = -Math.PI / 2 + i * step;
        const x = cx + r * val * Math.cos(a);
        const y = cy + r * val * Math.sin(a);
        ctx.fillStyle = '#E17055';
        ctx.beginPath();
        ctx.arc(x, y, 4, 0, Math.PI * 2);
        ctx.fill();
    });

    // Labels
    ctx.fillStyle = '#DFE6E9';
    ctx.font = '12px "Segoe UI", system-ui, sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    keys.forEach((key, i) => {
        const a = -Math.PI / 2 + i * step;
        const labelR = r + 30;
        const x = cx + labelR * Math.cos(a);
        const y = cy + labelR * Math.sin(a);
        const name = COMP_SHORT[key] || key;
        const level = scores[key]?.level || 0;
        ctx.fillStyle = '#DFE6E9';
        ctx.fillText(name, x, y - 7);
        ctx.fillStyle = LEVEL_COLORS[level] || '#636e72';
        ctx.font = 'bold 14px "Segoe UI", system-ui, sans-serif';
        ctx.fillText(level + '/5', x, y + 10);
        ctx.font = '12px "Segoe UI", system-ui, sans-serif';
    });
}

// New game reset
async function resetAndNewGame() {
    if (!confirm('Начать новую игру? Текущий прогресс будет потерян.')) return;
    if (currentUser && currentUser.username) {
        localStorage.removeItem(onboardingKey(currentUser.username));
    }
    try {
        await api('/api/game/reset', { method: 'POST' });
    } catch (e) { /* ignore if no reset endpoint */ }
    if (typeof showOnboarding === 'function') {
        showOnboarding();
    } else {
        showPage('game');
        if (typeof startGame === 'function') startGame();
    }
}
window.resetAndNewGame = resetAndNewGame;
