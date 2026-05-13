/* ===== DISRUPT — Game Engine ===== */

let gameSession = null;
let sceneStartTime = Date.now();
let typeInterval = null;
let currentChapter = 1;
let currentDialogueIndex = 0;
let currentDialogues = [];
let isTyping = false;
let pendingCallback = null;

// Character data
const CHARACTERS = {
    engineer:   { name: 'Инженер Кира', initials: '⚙️', color: 'engineer', portrait: '/game-short/static/img/characters/kira.png' },
    scout:      { name: 'Разведчик Марк', initials: '🧭', color: 'scout', portrait: '/game-short/static/img/characters/mark.png' },
    elder:      { name: 'Старейшина Лев', initials: '👴', color: 'elder', portrait: '/game-short/static/img/characters/lev.png' },
    medic:      { name: 'Медик Аня', initials: '🩺', color: 'medic', portrait: '/game-short/static/img/characters/anya.png' },
    trader:     { name: 'Торговец Рустам', initials: '📦', color: 'trader', portrait: '/game-short/static/img/characters/rustam.png' },
    narrator:   { name: 'Рассказчик', initials: '✦', color: 'narrator', portrait: '/game-short/static/img/characters/narrator.jpg' },
    guard:      { name: 'Стражник', initials: '🛡️', color: 'guard', portrait: null },
    commander:  { name: 'Командир', initials: '⚔️', color: 'commander', portrait: null },
    scientist:  { name: 'Учёный', initials: '🔬', color: 'scientist', portrait: null },
    farmer:     { name: 'Фермер', initials: '🌾', color: 'farmer', portrait: null },
    activist:   { name: 'Активист', initials: '✊', color: 'activist', portrait: null },
    mentor:     { name: 'Ментор', initials: '🎓', color: 'mentor', portrait: null },
    npc_technician:     { name: 'Техник Григорий', initials: '🔧', color: 'scientist', portrait: '/game-short/static/img/characters/grigoriy.png' },
    npc_rebel:          { name: 'Виктор', initials: '🔥', color: 'activist', portrait: '/game-short/static/img/characters/viktor.jpg' },
    npc_commander:      { name: 'Командир Зара', initials: '⚔️', color: 'commander', portrait: '/game-short/static/img/characters/zara.png' },
    npc_fortress_guard: { name: 'Стражник крепости', initials: '🛡️', color: 'guard', portrait: '/game-short/static/img/characters/fortress_guard.jpg' },
    npc_caravan_leader: { name: 'Фарида', initials: '🧣', color: 'trader', portrait: '/game-short/static/img/characters/farida.jpg' }
};

function getChar(id) {
    return CHARACTERS[id] || { name: id, initials: id.slice(0, 2).toUpperCase(), color: 'narrator' };
}

// --- Start Game ---
async function startGame() {
    const bg = document.getElementById('scene-bg');
    const chars = document.getElementById('scene-characters');
    const dp = document.getElementById('dialogue-panel');
    const ch = document.getElementById('game-choices');
    if (bg) bg.style.opacity = '0';
    if (chars) chars.style.opacity = '0';
    if (dp) dp.style.opacity = '0';
    if (ch) ch.style.opacity = '0';

    showPage('game');
    try {
        const data = await api('/api/game/start', { method: 'POST' });
        gameSession = data.session_id;
        currentChapter = data.chapter || 1;
        if (!data.resumed) _maxProgress = 0;
        updateHUD(data.game_state);
        updateChapterBadge(data.chapter_title || `\u0413\u043b\u0430\u0432\u0430 ${currentChapter}`);
        initProgressDots();

        if (!data.resumed) {
            await showChapterTransition(currentChapter, data.chapter_title || `\u0413\u043b\u0430\u0432\u0430 ${currentChapter}`);
        }

        renderScene(data.scene);
    } catch (e) {
        console.error('Game start error:', e);
    } finally {
        if (bg) bg.style.opacity = '1';
        if (chars) chars.style.opacity = '1';
        if (dp) dp.style.opacity = '1';
        if (ch) ch.style.opacity = '1';
    }
}

// --- HUD ---
function updateHUD(state) {
    if (!state) return;
    const day = state.day ?? 90;
    const energy = state.energy ?? 60;
    const water = state.water ?? 70;
    const morale = state.morale ?? 50;

    animateNumber('hud-day', day);
    animateNumber('hud-energy', energy);
    animateNumber('hud-water', water);
    animateNumber('hud-morale', morale);

    // Animate bars
    setBar('bar-energy', energy);
    setBar('bar-water', water);
    setBar('bar-morale', morale);

    // Danger styling on day counter
    const dayEl = document.getElementById('hud-day');
    if (dayEl) {
        dayEl.style.color = day <= 15 ? '#e74c3c' : day <= 30 ? '#fdcb6e' : '#fdcb6e';
    }
}

function animateNumber(elId, target) {
    const el = document.getElementById(elId);
    if (!el) return;
    const current = parseInt(el.textContent) || 0;
    if (current === target) { el.textContent = target; return; }
    const diff = target - current;
    const steps = Math.min(Math.abs(diff), 15);
    const stepVal = diff / steps;
    let i = 0;
    const iv = setInterval(() => {
        i++;
        el.textContent = Math.round(current + stepVal * i);
        if (i >= steps) { el.textContent = target; clearInterval(iv); }
    }, 30);
}

function setBar(elId, value) {
    const el = document.getElementById(elId);
    if (el) el.style.width = Math.max(0, Math.min(100, value)) + '%';
}

function updateChapterBadge(title) {
    const el = document.getElementById('game-chapter');
    if (el) el.textContent = title;
}

// --- Progress ---
function initProgressDots() {
    const container = document.getElementById('progress-chapters');
    if (!container) return;
    container.innerHTML = '';
    for (let i = 1; i <= 5; i++) {
        const dot = document.createElement('div');
        dot.className = 'ch-dot' + (i < currentChapter ? ' done' : i === currentChapter ? ' current' : '');
        dot.title = `\u0413\u043b\u0430\u0432\u0430 ${i}`;
        container.appendChild(dot);
    }
}

let _maxProgress = 0;
function updateProgress(chapter, sceneIndex, totalScenes) {
    const dots = document.querySelectorAll('.ch-dot');
    dots.forEach((d, i) => {
        d.className = 'ch-dot' + (i + 1 < chapter ? ' done' : i + 1 === chapter ? ' current' : '');
    });
    const chapterProgress = ((chapter - 1) / 5);
    const sceneProgress = totalScenes > 0 ? (sceneIndex / totalScenes) / 5 : 0;
    const pct = Math.min(100, (chapterProgress + sceneProgress) * 100);
    if (pct < _maxProgress) return;
    _maxProgress = pct;
    const fill = document.getElementById('progress-fill');
    if (fill) fill.style.width = pct + '%';
}

// --- Chapter Transition ---
function showChapterTransition(chapterNum, title) {
    return new Promise(resolve => {
        const el = document.getElementById('chapter-transition');
        const numEl = document.getElementById('transition-chapter-num');
        const nameEl = document.getElementById('transition-chapter-name');
        if (!el) { resolve(); return; }

        numEl.textContent = `\u0413\u043b\u0430\u0432\u0430 ${chapterNum}`;
        nameEl.textContent = title;
        el.classList.remove('hidden');
        requestAnimationFrame(() => el.classList.add('show'));

        setTimeout(() => {
            el.classList.remove('show');
            setTimeout(() => { el.classList.add('hidden'); resolve(); }, 500);
        }, 1700);
    });
}

// --- Scene Rendering ---
function renderScene(scene) {
    if (!scene) return;
    sceneStartTime = Date.now();
    currentDialogueIndex = 0;
    currentDialogues = scene.dialogues || [];

    // Background
    const bgEl = document.getElementById('scene-bg');
    if (bgEl) {
        bgEl.style.opacity = '0';
        setTimeout(() => {
            bgEl.className = 'scene-bg ' + (scene.background || 'settlement_overview');
            bgEl.style.opacity = '1';
        }, 100);
    }

    // Characters
    const charsEl = document.getElementById('scene-characters');
    if (charsEl) {
        charsEl.innerHTML = (scene.characters || []).map(c => {
            const ch = getChar(c);
            if (ch.portrait) {
                return `<div class="char-portrait" data-name="${ch.name}"><img src="${ch.portrait}" alt="${ch.name}"><span class="char-portrait-name">${ch.name}</span></div>`;
            }
            return `<div class="char-avatar ${ch.color}" data-name="${ch.name}">${ch.initials}</div>`;
        }).join('');
    }

    // Clear choices & consequence
    clearChoices();
    hideConsequence();

    // Start dialogue sequence
    if (currentDialogues.length > 0) {
        showDialogue(currentDialogues[0]);
    }
}

// --- Dialogue System ---
function showDialogue(dlg) {
    if (!dlg) return;
    const speaker = dlg.speaker || 'narrator';
    const ch = getChar(speaker);

    // Update speaker info with large portrait layout
    const dialogueInner = document.querySelector('.dialogue-inner');
    const avatarEl = document.getElementById('speaker-avatar');
    if (avatarEl && dialogueInner) {
        if (ch.portrait) {
            avatarEl.className = 'speaker-avatar speaker-portrait';
            avatarEl.innerHTML = '<img src="' + ch.portrait + '" alt="' + ch.name + '">';
            avatarEl.style.display = 'block';
            dialogueInner.classList.add('dialogue-inner-with-portrait');
        } else {
            avatarEl.className = 'speaker-avatar char-avatar ' + ch.color;
            avatarEl.innerHTML = ch.initials;
            avatarEl.style.display = 'flex';
            dialogueInner.classList.remove('dialogue-inner-with-portrait');
        }
    }
    const nameEl = document.getElementById('speaker-name');
    if (nameEl) nameEl.textContent = ch.name;

    // Hide continue hint & choices during typing
    const continueEl = document.getElementById('dialogue-continue');
    if (continueEl) continueEl.classList.add('hidden');
    clearChoices();

    // Typewriter text
    const textEl = document.getElementById('dialogue-text');
    typeWriter(textEl, dlg.text || '', () => {
        // After typing done
        if (dlg.choices && dlg.choices.length > 0) {
            renderChoices(dlg.choices);
        } else {
            // No choices — show "click to continue" if more dialogues
            if (currentDialogueIndex < currentDialogues.length - 1) {
                showContinueHint(() => {
                    currentDialogueIndex++;
                    showDialogue(currentDialogues[currentDialogueIndex]);
                });
            } else {
                // Last dialogue, no choices — show "Next" button to advance
                showNextButton();
            }
        }
    });
}

function showContinueHint(callback) {
    const el = document.getElementById('dialogue-continue');
    const panel = document.getElementById('dialogue-panel');
    if (!el || !panel) return;
    el.classList.remove('hidden');
    pendingCallback = callback;

    const advance = (e) => {
        if (e && e.stopPropagation) e.stopPropagation();
        el.removeEventListener('click', advance);
        panel.removeEventListener('click', advance);
        el.classList.add('hidden');
        if (pendingCallback) {
            const cb = pendingCallback;
            pendingCallback = null;
            cb();
        }
    };
    el.addEventListener('click', advance);
    panel.addEventListener('click', advance);
}

let _lastSkipHandler = null;

// --- Typewriter Effect ---
function typeWriter(el, text, cb) {
    if (typeInterval) { clearInterval(typeInterval); typeInterval = null; }
    if (_lastSkipHandler && el) {
        el.removeEventListener('click', _lastSkipHandler);
        _lastSkipHandler = null;
    }
    if (!el || !text) { if (cb) cb(); return; }

    el.innerHTML = '<span class="cursor"></span>';
    isTyping = true;
    let i = 0;
    const speed = Math.max(12, Math.min(35, 2500 / text.length));

    typeInterval = setInterval(() => {
        // Insert char before cursor
        const cursor = el.querySelector('.cursor');
        if (cursor) {
            cursor.insertAdjacentText('beforebegin', text[i]);
        } else {
            el.textContent += text[i];
        }
        i++;
        if (i >= text.length) {
            clearInterval(typeInterval);
            typeInterval = null;
            isTyping = false;
            // Remove cursor
            const c = el.querySelector('.cursor');
            if (c) c.remove();
            if (cb) cb();
        }
    }, speed);

    // Click to skip
    const skipHandler = () => {
        if (typeInterval) {
            clearInterval(typeInterval);
            typeInterval = null;
            isTyping = false;
            el.textContent = text;
            el.removeEventListener('click', skipHandler);
            if (_lastSkipHandler === skipHandler) _lastSkipHandler = null;
            if (cb) cb();
        }
    };
    _lastSkipHandler = skipHandler;
    el.addEventListener('click', skipHandler);
}

// --- Choices ---
function renderChoices(choices) {
    const container = document.getElementById('game-choices');
    if (!container) return;
    container.innerHTML = '';

    choices.forEach((ch, i) => {
        const btn = document.createElement('button');
        btn.className = 'choice-btn choice-enter';
        btn.style.animationDelay = (i * 0.08) + 's';
        btn.textContent = ch.text;
        btn.addEventListener('click', () => makeChoice(ch.id, btn));
        container.appendChild(btn);
    });
}

function clearChoices() {
    const container = document.getElementById('game-choices');
    if (container) container.innerHTML = '';
}

async function makeChoice(choiceId, btnEl) {
    // Prevent double-click / multiple choices
    if (window._choiceLocked) return;
    window._choiceLocked = true;
    // Immediately hide all choice buttons to prevent stale clicks
    document.querySelectorAll('.choice-btn').forEach(b => { b.disabled = true; b.style.pointerEvents = 'none'; });
    // Visual feedback
    if (btnEl) {
        btnEl.classList.add('selected');
        document.querySelectorAll('.choice-btn').forEach(b => b.classList.add('disabled'));
    }

    const timeSinceEvent = (Date.now() - sceneStartTime) / 1000;

    try {
        const data = await api('/api/game/choice', {
            method: 'POST',
            body: JSON.stringify({ choice_id: choiceId, time_since_event_sec: timeSinceEvent })
        });

        // Show consequence
        if (data.consequence) {
            showConsequence(data.consequence);
        }

        // Update HUD
        updateHUD(data.game_state);

        // Handle result type
        if (data.type === 'game_complete') {
            updateProgress(6, 0, 1);
            window._choiceLocked = false;
            showPage('report');
            if (typeof loadReport === 'function') loadReport(data.session_id);
            return;
        }

        const newChapter = data.chapter || currentChapter;
        const isNewChapter = newChapter !== currentChapter;

        // Update chapter badge
        if (data.chapter_title) updateChapterBadge(data.chapter_title);
        if (isNewChapter) currentChapter = newChapter;

        // Progress update
        updateProgress(currentChapter, 0, 5);

        // Scene transition - wait for player to click 'Next'
        if (data.consequence) {
            showConsequenceWithNext(data, newChapter, isNewChapter);
        } else {
            proceedToNextScene(data, newChapter, isNewChapter);
        }

    } catch (e) {
        console.error('Choice error:', e);
        window._choiceLocked = false;
        // Re-enable buttons
        document.querySelectorAll('.choice-btn').forEach(b => {
            b.classList.remove('disabled', 'selected');
        });
    }
}

// --- Consequence Toast ---
function showConsequence(text) {
    const el = document.getElementById('game-consequence');
    if (!el) return;
    el.textContent = text;
    el.classList.remove('hidden');
    // Restart animation
    // no animation
}


// --- Consequence with Next Button ---
function showConsequenceWithNext(data, newChapter, isNewChapter) {
    const el = document.getElementById('game-consequence');
    if (!el) return proceedToNextScene(data, newChapter, isNewChapter);
    
    // Remove old next button if exists
    const oldBtn = el.querySelector('.consequence-next-btn');
    if (oldBtn) oldBtn.remove();
    
    // Add "Next" button
    const btn = document.createElement('button');
    btn.className = 'consequence-next-btn';
    btn.textContent = 'Далее ▶';
    btn.onclick = () => {
        if (btn.disabled) return;
        btn.disabled = true;
        hideConsequence();
        proceedToNextScene(data, newChapter, isNewChapter);
    };
    el.appendChild(btn);
}

async function proceedToNextScene(data, newChapter, isNewChapter) {
    hideConsequence();
    if (isNewChapter) {
        initProgressDots();
        await showChapterTransition(newChapter, data.chapter_title || 'Глава ' + newChapter);
    }
    if (data.scene) renderScene(data.scene);
    window._choiceLocked = false;
}

function hideConsequence() {
    const el = document.getElementById('game-consequence');
    if (el) el.classList.add('hidden');
}


// --- Next Scene/Chapter Button ---
function showNextButton() {
    const container = document.getElementById('game-choices');
    if (!container) return;
    container.innerHTML = '';

    const btn = document.createElement('button');
    btn.className = 'choice-btn choice-enter next-chapter-btn';
    btn.innerHTML = '<span style="font-size:1.2em">▶</span> Продолжить';
    btn.addEventListener('click', async () => {
        if (btn.disabled) return;
        btn.disabled = true;
        btn.classList.add('disabled');
        btn.textContent = '...';
        try {
            const data = await api('/api/game/next', { method: 'POST' });
            
            if (data.type === 'game_complete') {
                updateProgress(6, 0, 1);
                showPage('report');
                if (typeof loadReport === 'function') loadReport(data.session_id);
                return;
            }

            const newChapter = data.chapter || currentChapter;
            const isNewChapter = newChapter !== currentChapter;
            if (data.chapter_title) updateChapterBadge(data.chapter_title);
            if (isNewChapter) currentChapter = newChapter;
            updateProgress(currentChapter, 0, 5);
            updateHUD(data.game_state);

            if (isNewChapter) {
                initProgressDots();
                await showChapterTransition(newChapter, data.chapter_title || 'Глава ' + newChapter);
            }
            if (data.scene) renderScene(data.scene);
        } catch (e) {
            console.error('Next error:', e);
            btn.classList.remove('disabled');
            btn.textContent = '▶ Продолжить';
        }
    });
    container.appendChild(btn);
}
