/* ===== DISRUPT — Main App Controller ===== */

const API = '/game-short';
let token = localStorage.getItem('disrupt_short_token');
let currentUser = null;

function onboardingKey(username) {
    return 'disrupt_short_onboarding_done:' + username;
}

localStorage.removeItem('disrupt_short_onboarding_done');

// --- API Helper ---
async function api(path, opts = {}) {
    const headers = { 'Content-Type': 'application/json' };
    if (token) headers['Authorization'] = `Bearer ${token}`;
    try {
        const res = await fetch(API + path, { ...opts, headers });
        if (res.status === 401) { logout(); throw new Error('\u0421\u0435\u0441\u0441\u0438\u044f \u0438\u0441\u0442\u0435\u043a\u043b\u0430. \u0412\u043e\u0439\u0434\u0438\u0442\u0435 \u0441\u043d\u043e\u0432\u0430.'); }
        if (!res.ok) {
            const err = await res.json().catch(() => ({}));
            throw new Error(err.detail || `\u041e\u0448\u0438\u0431\u043a\u0430 ${res.status}`);
        }
        return res.json();
    } catch (e) {
        if (e.name === 'TypeError' && e.message.includes('fetch')) {
            throw new Error('\u041d\u0435\u0442 \u0441\u0432\u044f\u0437\u0438 \u0441 \u0441\u0435\u0440\u0432\u0435\u0440\u043e\u043c');
        }
        throw e;
    }
}

// --- Routing ---
function showPage(id) {
    document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
    const page = document.getElementById('page-' + id);
    if (page) page.classList.add('active');
}

// --- Auth ---
function setupAuth() {
    const form = document.getElementById('auth-form');
    const btnLogin = document.getElementById('btn-login');
    const btnRegister = document.getElementById('btn-register');
    const fullnameGroup = document.getElementById('fullname-group');
    let registerMode = false;

    btnRegister.addEventListener('click', () => {
        registerMode = !registerMode;
        fullnameGroup.style.display = registerMode ? 'block' : 'none';
        btnLogin.textContent = registerMode ? '\u0421\u043e\u0437\u0434\u0430\u0442\u044c \u0430\u043a\u043a\u0430\u0443\u043d\u0442' : '\u0412\u043e\u0439\u0442\u0438';
        btnRegister.textContent = registerMode ? '\u0423\u0436\u0435 \u0435\u0441\u0442\u044c \u0430\u043a\u043a\u0430\u0443\u043d\u0442? \u0412\u043e\u0439\u0442\u0438' : '\u0420\u0435\u0433\u0438\u0441\u0442\u0440\u0430\u0446\u0438\u044f';
        clearAuthError();
    });

    form.addEventListener('submit', async (e) => {
        e.preventDefault();
        clearAuthError();
        const username = document.getElementById('auth-username').value.trim();
        const password = document.getElementById('auth-password').value;
        if (!username || !password) return showAuthError('\u0412\u0432\u0435\u0434\u0438\u0442\u0435 \u043b\u043e\u0433\u0438\u043d \u0438 \u043f\u0430\u0440\u043e\u043b\u044c');

        btnLogin.disabled = true;
        try {
            if (registerMode) {
                const full_name = document.getElementById('auth-fullname').value.trim() || username;
                const data = await api('/api/auth/register', {
                    method: 'POST',
                    body: JSON.stringify({ username, password, full_name })
                });
                setToken(data.token, data.user);
            } else {
                const data = await api('/api/auth/login', {
                    method: 'POST',
                    body: JSON.stringify({ username, password })
                });
                setToken(data.token, data.user);
            }
            afterAuth();
        } catch (e) {
            showAuthError(e.message);
        } finally {
            btnLogin.disabled = false;
        }
    });
}

function setToken(t, user) {
    token = t;
    currentUser = user;
    localStorage.setItem('disrupt_short_token', t);
}

function logout() {
    token = null;
    currentUser = null;
    localStorage.removeItem('disrupt_short_token');
    showPage('auth');
}

function showAuthError(msg) {
    document.getElementById('auth-error').textContent = msg;
}
function clearAuthError() {
    document.getElementById('auth-error').textContent = '';
}

async function afterAuth() {
    try {
        currentUser = await api('/api/auth/me');
        if (currentUser.role === 'admin') {
            showPage('admin');
            if (typeof loadAdmin === 'function') loadAdmin();
        } else {
            // Check for completed sessions to show report
            if (currentUser.completed_sessions && currentUser.completed_sessions.length > 0 && !currentUser.active_session) {
                const last = currentUser.completed_sessions[currentUser.completed_sessions.length - 1];
                showPage('report');
                if (typeof loadReport === 'function') loadReport(last.id);
            } else {
                if (!localStorage.getItem(onboardingKey(currentUser.username))) {
                    showOnboarding();
                } else {
                    showPage('game');
                    if (typeof startGame === 'function') startGame();
                }
            }
        }
    } catch (e) {
        logout();
    }
}

// --- Loading screen ---
function hideLoading() {
    const el = document.getElementById('loading-screen');
    if (el) {
        el.classList.add('fade-out');
        setTimeout(() => el.remove(), 500);
    }
}

// --- Init ---
function initApp() {
    setupAuth();

    // Wire logout buttons
    const btnBackMenu = document.getElementById('btn-back-menu');
    if (btnBackMenu) btnBackMenu.addEventListener('click', logout);
    const btnAdminLogout = document.getElementById('btn-admin-logout');
    if (btnAdminLogout) btnAdminLogout.addEventListener('click', logout);
    const btnGameLogout = document.getElementById('btn-game-logout');
    if (btnGameLogout) btnGameLogout.addEventListener('click', logout);

    hideLoading();

    if (token) {
        afterAuth();
    } else {
        showPage('auth');
    }
}

window.logout = logout;

// Start when DOM ready
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initApp);
} else {
    initApp();
}


// Onboarding
function showOnboarding() {
    const overlay = document.getElementById('onboarding-overlay');
    if (overlay) {
        overlay.style.display = 'flex';
        // Start animations only now (overlay was hidden before)
        if (typeof startOnboarding === 'function') startOnboarding();
    }
}

window.addEventListener('message', function(e) {
    if (e.data === 'onboarding_complete') {
        if (currentUser && currentUser.username) {
            localStorage.setItem(onboardingKey(currentUser.username), '1');
        }
        const overlay = document.getElementById('onboarding-overlay');
        if (overlay) overlay.style.display = 'none';
        showPage('game');
        if (typeof startGame === 'function') startGame();
    }
});
