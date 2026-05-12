/* ===== DISRUPT — Admin Panel ===== */

let allParticipants = [];

async function loadAdmin() {
    await Promise.all([loadAdminStats(), loadAdminParticipants()]);
    setupAdminSearch();
}

async function loadAdminStats() {
    try {
        const stats = await api('/api/admin/stats');
        const container = document.getElementById('admin-stats');
        if (!container) return;

        container.innerHTML = `
            <div class="stat-card">
                <div class="num">${stats.total_participants || 0}</div>
                <div class="label">\u0423\u0447\u0430\u0441\u0442\u043d\u0438\u043a\u043e\u0432</div>
            </div>
            <div class="stat-card">
                <div class="num">${stats.completed || 0}</div>
                <div class="label">\u0417\u0430\u0432\u0435\u0440\u0448\u0438\u043b\u0438</div>
            </div>
            <div class="stat-card">
                <div class="num">${stats.active || 0}</div>
                <div class="label">\u0412 \u043f\u0440\u043e\u0446\u0435\u0441\u0441\u0435</div>
            </div>
            <div class="stat-card">
                <div class="num">${stats.total_sessions || 0}</div>
                <div class="label">\u0412\u0441\u0435\u0433\u043e \u0441\u0435\u0441\u0441\u0438\u0439</div>
            </div>
        `;

        // Average scores
        const avgContainer = document.getElementById('admin-avg-scores');
        if (avgContainer && stats.avg_scores) {
            const entries = Object.entries(stats.avg_scores);
            if (entries.some(([_, v]) => v > 0)) {
                avgContainer.innerHTML = `
                    <h3>\u0421\u0440\u0435\u0434\u043d\u0438\u0435 \u043e\u0446\u0435\u043d\u043a\u0438 \u043f\u043e \u043a\u043e\u043c\u043f\u0435\u0442\u0435\u043d\u0446\u0438\u044f\u043c</h3>
                    <div class="avg-bars">
                        ${entries.map(([key, val]) => `
                            <div class="avg-bar-item">
                                <span class="name">${COMP_NAMES[key] || key}</span>
                                <div class="bar"><div class="bar-fill" style="width:${val}%"></div></div>
                                <span class="val">${val}%</span>
                            </div>
                        `).join('')}
                    </div>
                `;
            } else {
                avgContainer.innerHTML = '<h3>\u0421\u0440\u0435\u0434\u043d\u0438\u0435 \u043e\u0446\u0435\u043d\u043a\u0438</h3><p style="color:var(--text-dim);font-size:.85rem;">\u041f\u043e\u043a\u0430 \u043d\u0435\u0442 \u0434\u0430\u043d\u043d\u044b\u0445</p>';
            }
        }
    } catch (e) {
        console.error('Admin stats error:', e);
    }
}

async function loadAdminParticipants() {
    try {
        allParticipants = await api('/api/admin/participants');
        renderParticipants(allParticipants);
    } catch (e) {
        console.error('Admin participants error:', e);
    }
}

function renderParticipants(list) {
    const container = document.getElementById('admin-participants');
    if (!container) return;

    if (!list || list.length === 0) {
        container.innerHTML = '<p style="color:var(--text-dim);padding:20px;">\u041f\u043e\u043a\u0430 \u043d\u0435\u0442 \u0437\u0430\u0432\u0435\u0440\u0448\u0451\u043d\u043d\u044b\u0445 \u0441\u0435\u0441\u0441\u0438\u0439</p>';
        return;
    }

    container.innerHTML = list.map(p => {
        const date = p.finished_at ? new Date(p.finished_at).toLocaleDateString('ru-RU') : '';
        const scores = p.scores || {};
        const scoreKeys = Object.keys(scores);
        const pips = scoreKeys.map(k => {
            const level = scores[k]?.level || 0;
            const color = LEVEL_COLORS[level] || 'var(--border)';
            return `<div class="p-score-pip" style="background:${color}" title="${COMP_NAMES[k] || k}: ${level}/5"></div>`;
        }).join('');

        return `<div class="p-row" onclick="showParticipantDetail('${p.session_id}')">
            <div>
                <div class="p-name">${escHtml(p.full_name || p.username)}</div>
                <div class="p-arch">${escHtml(p.archetype || '')}</div>
            </div>
            <div class="p-scores">${pips}</div>
            <div class="p-date">${date}</div>
        </div>`;
    }).join('');
}

function setupAdminSearch() {
    const input = document.getElementById('admin-search');
    if (!input) return;
    input.addEventListener('input', () => {
        const q = input.value.toLowerCase().trim();
        if (!q) { renderParticipants(allParticipants); return; }
        const filtered = allParticipants.filter(p => {
            const name = (p.full_name || p.username || '').toLowerCase();
            const arch = (p.archetype || '').toLowerCase();
            return name.includes(q) || arch.includes(q);
        });
        renderParticipants(filtered);
    });
}

// --- Participant Detail Modal ---
async function showParticipantDetail(sessionId) {
    const overlay = document.getElementById('modal-overlay');
    const body = document.getElementById('modal-body');
    if (!overlay || !body) return;

    body.innerHTML = '<p style="text-align:center;padding:40px;">\u0417\u0430\u0433\u0440\u0443\u0437\u043a\u0430...</p>';
    overlay.classList.remove('hidden');

    try {
        const [detail, logs] = await Promise.all([
            api(`/api/admin/participant/${sessionId}`),
            api(`/api/admin/participant/${sessionId}/logs`)
        ]);

        const report = detail.report || {};
        const scores = report.scores || {};
        const justs = report.justifications || {};

        body.innerHTML = `
            <h3>${escHtml(detail.full_name || detail.username)}</h3>
            <p style="color:var(--text-dim);margin-bottom:16px;">
                ${detail.started_at ? '\u041d\u0430\u0447\u0430\u043b\u043e: ' + new Date(detail.started_at).toLocaleString('ru-RU') : ''}
                ${detail.finished_at ? ' \u2014 \u041e\u043a\u043e\u043d\u0447\u0430\u043d\u0438\u0435: ' + new Date(detail.finished_at).toLocaleString('ru-RU') : ''}
            </p>

            <div class="tab-row">
                <button class="tab-btn active" onclick="showDetailTab(this, 'tab-scores')">\u041e\u0446\u0435\u043d\u043a\u0438</button>
                <button class="tab-btn" onclick="showDetailTab(this, 'tab-justifications')">\u041e\u0431\u043e\u0441\u043d\u043e\u0432\u0430\u043d\u0438\u044f</button>
                <button class="tab-btn" onclick="showDetailTab(this, 'tab-logs')">\u041b\u043e\u0433\u0438 \u0434\u0435\u0439\u0441\u0442\u0432\u0438\u0439</button>
            </div>

            <div id="tab-scores" class="detail-section">
                <p style="margin-bottom:8px;"><strong>\u0410\u0440\u0445\u0435\u0442\u0438\u043f:</strong> <span style="color:var(--primary)">${escHtml(report.archetype || 'N/A')}</span></p>
                ${Object.entries(scores).map(([k, v]) => `
                    <div class="score-row">
                        <span class="s-name">${COMP_NAMES[k] || k}</span>
                        <div class="s-bar"><div class="s-bar-fill" style="width:${v.percentage || 0}%;background:${LEVEL_COLORS[v.level] || 'var(--secondary)'}"></div></div>
                        <span class="s-val" style="color:${LEVEL_COLORS[v.level] || 'var(--text)'}">${v.level}/5</span>
                    </div>
                `).join('')}
            </div>

            <div id="tab-justifications" class="detail-section" style="display:none;">
                ${Object.keys(justs).length > 0 ? Object.entries(justs).map(([k, v]) => `
                    <div class="justification">
                        <div class="j-label">${COMP_NAMES[k] || k}</div>
                        ${escHtml(v)}
                    </div>
                `).join('') : '<p style="color:var(--text-dim);">\u041e\u0431\u043e\u0441\u043d\u043e\u0432\u0430\u043d\u0438\u044f \u043d\u0435 \u0441\u0433\u0435\u043d\u0435\u0440\u0438\u0440\u043e\u0432\u0430\u043d\u044b</p>'}
            </div>

            <div id="tab-logs" class="detail-section" style="display:none;">
                ${logs.length > 0 ? `
                    <table class="log-table">
                        <thead><tr><th>\u0413\u043b\u0430\u0432\u0430</th><th>\u0421\u0446\u0435\u043d\u0430</th><th>\u0412\u044b\u0431\u043e\u0440</th><th>\u0422\u0438\u043f</th><th>\u0412\u0440\u0435\u043c\u044f (\u0441)</th></tr></thead>
                        <tbody>${logs.map(l => `
                            <tr>
                                <td>${l.chapter}</td>
                                <td>${escHtml(l.scene_id)}</td>
                                <td>${escHtml(l.choice_id)}</td>
                                <td class="type-${l.choice_type}">${escHtml(l.choice_type)}</td>
                                <td>${l.time_since_event_sec != null ? Math.round(l.time_since_event_sec) : '-'}</td>
                            </tr>
                        `).join('')}</tbody>
                    </table>
                ` : '<p style="color:var(--text-dim);">\u041d\u0435\u0442 \u043b\u043e\u0433\u043e\u0432</p>'}
            </div>
        `;
    } catch (e) {
        body.innerHTML = `<p style="color:var(--danger);">${escHtml(e.message)}</p>`;
    }

    // Close handlers
    document.getElementById('modal-close').onclick = closeModal;
    overlay.onclick = (e) => { if (e.target === overlay) closeModal(); };
}

function showDetailTab(btn, tabId) {
    // Toggle tab buttons
    btn.parentElement.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    // Toggle tab content
    const modal = btn.closest('#modal-body');
    modal.querySelectorAll('.detail-section').forEach(s => s.style.display = 'none');
    const tab = document.getElementById(tabId);
    if (tab) tab.style.display = 'block';
}

function closeModal() {
    const overlay = document.getElementById('modal-overlay');
    if (overlay) overlay.classList.add('hidden');
}

function escHtml(str) {
    if (!str) return '';
    const el = document.createElement('span');
    el.textContent = str;
    return el.innerHTML;
}
