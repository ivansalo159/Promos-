// ============================================================
// Verificador de Promociones — Frontend con autenticación
// ============================================================

// ---- Elementos DOM ----
const loginContainer = document.getElementById('loginContainer');
const appContainer = document.getElementById('appContainer');
const loginForm = document.getElementById('loginForm');
const loginUser = document.getElementById('loginUser');
const loginPass = document.getElementById('loginPass');
const loginError = document.getElementById('loginError');
const loginBtn = document.getElementById('loginBtn');
const logoutBtn = document.getElementById('logoutBtn');
const userDisplay = document.getElementById('userDisplay');
const searchInput = document.getElementById('searchInput');
const modal = document.getElementById('resultModal');
const resultsList = document.getElementById('resultsList');
const loading = document.getElementById('loading-overlay');

// ---- Variables globales ----
let barcodeMap = {};
let productosMap = {};
let promosData = [];
let promosCargadas = false;

// ---- Cámara ----
let stream = null;
let codeReader = null;
let scanning = false;
let flashEnabled = false;
let videoTrack = null;

// ============================================================
// AUTENTICACIÓN
// ============================================================

async function checkSession() {
    try {
        const resp = await fetch('/api/session', { credentials: 'same-origin' });
        const data = await resp.json();
        if (data.authenticated) {
            showApp(data.username);
        } else {
            showLogin();
        }
    } catch {
        showLogin();
    }
}

function showLogin() {
    loginContainer.style.display = '';
    appContainer.style.display = 'none';
    loginUser.focus();
}

function showApp(username) {
    loginContainer.style.display = 'none';
    appContainer.style.display = '';
    userDisplay.textContent = `👤 ${username}`;
    searchInput.focus();
    loadData();
}

loginForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    loginError.textContent = '';
    loginBtn.disabled = true;
    loginBtn.textContent = 'Ingresando...';

    const body = new URLSearchParams({
        username: loginUser.value.trim(),
        password: loginPass.value
    });

    try {
        const resp = await fetch('/api/login', {
            method: 'POST',
            headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
            body: body.toString(),
            credentials: 'same-origin'
        });

        const data = await resp.json();

        if (resp.ok && data.ok) {
            showApp(data.username);
        } else {
            loginError.textContent = data.error || 'Error al iniciar sesión.';
            loginPass.value = '';
            loginPass.focus();
        }
    } catch {
        loginError.textContent = 'Error de conexión con el servidor.';
    } finally {
        loginBtn.disabled = false;
        loginBtn.textContent = 'Ingresar';
    }
});

logoutBtn.addEventListener('click', async () => {
    try {
        await fetch('/api/logout', {
            method: 'POST',
            credentials: 'same-origin'
        });
    } catch {}
    promosData = [];
    promosCargadas = false;
    showLogin();
});

// ============================================================
// CARGA DE DATOS
// ============================================================

async function loadData() {
    try {
        const resp = await fetch('barcode_map.json');
        if (resp.ok) barcodeMap = await resp.json();
    } catch (e) {
        console.warn("No se pudo cargar barcode_map.json");
    }

    try {
        const resp = await fetch('REPORTE_DE_CODIGOS_DE_BARRAS.csv');
        if (resp.ok) {
            const csvText = await resp.text();
            productosMap = parseCSV(csvText);
        }
    } catch (e) {
        console.warn("No se pudo cargar el CSV");
    }

    try {
        const resp = await fetch('/api/promos', { credentials: 'same-origin' });
        if (resp.ok) {
            const data = await resp.json();
            if (data.promotions) {
                promosData = data.promotions;
                promosCargadas = true;
                document.getElementById('xmlFileName').textContent = data.file || 'Desconocido';
                if (data.modifiedAt) {
                    document.getElementById('xmlDate').textContent = `Modificado: ${data.modifiedAt}`;
                }
            }
            if (data.error) {
                document.getElementById('xmlFileName').textContent = '⚠️ ' + data.error;
                console.error(data.error);
            }
        } else if (resp.status === 401) {
            showLogin();
        }
    } catch (e) {
        console.error("Error al conectar con el servidor.");
        document.getElementById('xmlFileName').textContent = '❌ Sin conexión';
    }
}

function parseCSV(csvText) {
    const lines = csvText.trim().split(/\r?\n/);
    const map = {};
    for (let i = 1; i < lines.length; i++) {
        if (!lines[i].trim()) continue;
        const cols = lines[i].split(';');
        if (cols.length >= 5) {
            const code = cols[3].trim().toUpperCase();
            const name = cols[4].trim();
            if (code) map[code] = name || "Producto sin nombre";
        }
    }
    return map;
}

// ============================================================
// BÚSQUEDA
// ============================================================

searchInput.addEventListener('keypress', (e) => {
    if (e.key === 'Enter') buscar();
});

async function buscar(scannedCode = null) {
    let code = scannedCode || searchInput.value.trim().toUpperCase();
    if (!code) return;

    if (scannedCode) searchInput.value = scannedCode;

    if (barcodeMap[code]) {
        code = barcodeMap[code].toUpperCase();
    }

    buscarPorProducto(code);
}

function buscarPorProducto(code) {
    if (!promosCargadas || promosData.length === 0) {
        alert("No hay promociones cargadas. Verifique conexión.");
        return;
    }

    loading.style.display = 'block';
    resultsList.innerHTML = '';

    let activeMatches = [];
    let nearExpiredMatches = [];
    let expiredMatches = [];

    try {
        for (let promo of promosData) {
            let matchedSetNames = [];
            for (let [setName, values] of Object.entries(promo.sets)) {
                if (values.map(v => v.trim().toUpperCase()).includes(code)) {
                    matchedSetNames.push(setName);
                }
            }
            if (matchedSetNames.length === 0) continue;

            let matchItem = null;
            for (let benefit of promo.benefits) {
                if (benefit.appliedSets.some(s => matchedSetNames.includes(s))) {
                    matchItem = {
                        name: promo.name,
                        price: getPriceInfo(benefit),
                        validity: promo.dateFrom && promo.dateTo
                            ? `Desde ${promo.dateFrom} hasta ${promo.dateTo}`
                            : "Vigencia no especificada",
                        stores: promo.stores,
                        daysLeft: promo.daysLeft
                    };
                    break;
                }
            }

            if (!matchItem) continue;

            if (promo.daysLeft === null || promo.daysLeft > 3) {
                activeMatches.push(matchItem);
            } else if (promo.daysLeft >= 0 && promo.daysLeft <= 3) {
                nearExpiredMatches.push(matchItem);
            } else {
                expiredMatches.push(matchItem);
            }
        }

        renderizarHtmlProducto(code, activeMatches, nearExpiredMatches, expiredMatches);
        modal.showModal();

    } catch (error) {
        console.error("Error:", error);
        alert("Error al procesar la búsqueda.");
    } finally {
        loading.style.display = 'none';
    }
}

// ============================================================
// AUDITORÍA
// ============================================================

function mostrarPromosVencidas() {
    if (!promosCargadas || promosData.length === 0) {
        alert("No hay promociones cargadas.");
        return;
    }

    loading.style.display = 'block';
    resultsList.innerHTML = '';

    let nearExpiredMatches = [];
    let expiredMatches = [];

    try {
        for (let promo of promosData) {
            const daysLeft = promo.daysLeft;
            if (daysLeft === null) continue;

            if (daysLeft >= -1 && daysLeft <= 3) {
                const item = {
                    name: promo.name,
                    price: null,
                    validity: promo.dateFrom && promo.dateTo
                        ? `Desde ${promo.dateFrom} hasta ${promo.dateTo}`
                        : "Vigencia no especificada",
                    stores: promo.stores,
                    daysLeft: daysLeft
                };

                if (daysLeft < 0) {
                    expiredMatches.push(item);
                } else {
                    nearExpiredMatches.push(item);
                }
            }
        }

        renderizarHtmlAuditorisGlobal(nearExpiredMatches, expiredMatches);
        modal.showModal();

    } catch (error) {
        console.error("Error:", error);
        alert("Error al procesar auditoría.");
    } finally {
        loading.style.display = 'none';
    }
}

// ============================================================
// RENDER
// ============================================================

function renderizarHtmlProducto(code, activos, porVencer, vencidos = []) {
    let html = '';
    const nombreProducto = productosMap[code] || "Código sin descripción en CSV";

    html += `
        <div style="background: #f1f5f9; padding: 15px; border-radius: 8px; margin-bottom: 20px; border-left: 4px solid #475569;">
            <span style="font-size: 0.85rem; color: #64748b; text-transform: uppercase; font-weight: bold; display: block;">Producto Identificado</span>
            <strong style="font-size: 1.1rem; color: #1e293b;">${nombreProducto}</strong>
            <span style="font-size: 0.9rem; color: #64748b; display: block; margin-top: 2px;">SKU/Ref: ${code}</span>
        </div>
    `;

    if (vencidos.length > 0) {
        html += `<h3 style="color: #ef4444; margin-top: 20px; font-size: 1.1rem;">❌ Vencidas (${vencidos.length})</h3>`;
        vencidos.forEach(m => html += crearTarjetaPromoHtml(m, 'expired'));
    }

    if (porVencer.length > 0) {
        html += `<h3 style="color: #d97706; margin-top: 20px; font-size: 1.1rem;">⏰ Próximas a Vencer (${porVencer.length})</h3>`;
        porVencer.forEach(m => html += crearTarjetaPromoHtml(m, 'near'));
    }

    if (activos.length > 0) {
        html += `<h3 style="color: #16a34a; margin-top: 20px; font-size: 1.1rem;">✅ Vigentes (${activos.length})</h3>`;
        activos.forEach(m => html += crearTarjetaPromoHtml(m, 'active'));
    }

    if (activos.length === 0 && porVencer.length === 0 && vencidos.length === 0) {
        html += `<div style="text-align: center; padding: 40px 20px; color: #64748b;">
            <p style="font-size: 1.1rem; margin: 0;">No se encontraron promociones para este artículo.</p>
        </div>`;
    }

    resultsList.innerHTML = html;
}

function renderizarHtmlAuditorisGlobal(porVencer, vencidos) {
    let html = `
        <div style="background: #eff6ff; padding: 15px; border-radius: 8px; margin-bottom: 20px; border-left: 4px solid #2563eb;">
            <strong style="font-size: 1.1rem; color: #1e3a8a; display: block;">📋 Panel de Auditoría</strong>
            <span style="font-size: 0.85rem; color: #1e40af; display: block; margin-top: 2px;">Vencidas ayer y por vencer en 3 días.</span>
        </div>
    `;

    if (vencidos.length > 0) {
        html += `<h3 style="color: #ef4444; margin-top: 20px; font-size: 1.1rem;">❌ Vencidas ayer/hoy (${vencidos.length})</h3>`;
        vencidos.forEach(m => html += crearTarjetaPromoHtml(m, 'expired'));
    }

    if (porVencer.length > 0) {
        html += `<h3 style="color: #d97706; margin-top: 20px; font-size: 1.1rem;">⏰ Por Vencer en 3 días (${porVencer.length})</h3>`;
        porVencer.forEach(m => html += crearTarjetaPromoHtml(m, 'near'));
    }

    if (porVencer.length === 0 && vencidos.length === 0) {
        html += `<div style="text-align: center; padding: 40px 20px; color: #64748b;">
            <p style="font-size: 1.1rem; margin: 0;">No hay alertas críticas de vigencia.</p>
        </div>`;
    }

    resultsList.innerHTML = html;
}

function crearTarjetaPromoHtml(m, tipo) {
    let diasLeyenda = '';
    let estiloBorde = '';

    if (m.daysLeft !== null) {
        if (m.daysLeft > 0) {
            diasLeyenda = ` (Quedan ${m.daysLeft} días)`;
        } else if (m.daysLeft === 0) {
            diasLeyenda = ` (Vence HOY)`;
        } else {
            diasLeyenda = ` (Venció hace ${Math.abs(m.daysLeft)} días)`;
        }
    }

    if (tipo === 'near') {
        estiloBorde = 'border-left: 5px solid #f59e0b; background: #fffbeb;';
    } else if (tipo === 'expired') {
        estiloBorde = 'border-left: 5px solid #ef4444; background: #fef2f2; opacity: 0.85;';
    } else {
        estiloBorde = 'border-left: 5px solid #10b981; background: #ffffff;';
    }

    const precioHtml = m.price
        ? `<div class="price-tag">${m.price}</div>`
        : '';

    return `
        <div class="promo-card" style="${estiloBorde}">
            <div class="promo-title">${m.name}</div>
            ${precioHtml}
            <div class="detail-row">
                <span class="detail-label">Vigencia:</span>
                <span class="detail-value">${m.validity}<strong>${diasLeyenda}</strong></span>
            </div>
            <div class="detail-row">
                <span class="detail-label">Sucursales:</span>
                <span class="store-tags">
                    ${m.stores.map(s => `<span class="store-tag">${s}</span>`).join('')}
                </span>
            </div>
        </div>
    `;
}

// ============================================================
// HELPERS
// ============================================================

function getPriceInfo(benefit) {
    if (benefit.newprice) {
        return `$${parseFloat(benefit.newprice).toLocaleString('es-AR')}`;
    }
    if (benefit.percent) {
        return `${benefit.percent}% OFF`;
    }
    return "Ver en caja";
}

// ============================================================
// CÁMARA
// ============================================================

const cameraBtn = document.getElementById('cameraBtn');
const cameraContainer = document.getElementById('cameraContainer');
const flashBtn = document.getElementById('flashBtn');
const closeCameraBtn = document.getElementById('closeCameraBtn');

cameraBtn.addEventListener('click', toggleCamera);
closeCameraBtn.addEventListener('click', stopCamera);
flashBtn.addEventListener('click', toggleFlash);

async function toggleCamera() {
    if (scanning) stopCamera();
    else await startCamera();
}

async function startCamera() {
    try {
        codeReader = new ZXing.BrowserMultiFormatReader();
        scanning = true;
        cameraContainer.classList.add('active');
        cameraBtn.innerHTML = '⏹️';

        codeReader.decodeFromVideoDevice(undefined, 'video', async (result, err) => {
            if (result) {
                if (navigator.vibrate) navigator.vibrate(200);
                stopCamera();
                buscar(result.text);
                return;
            }

            if (!stream) {
                const videoElement = document.getElementById('video');
                if (videoElement && videoElement.srcObject) {
                    stream = videoElement.srcObject;
                    videoTrack = stream.getVideoTracks()[0];
                    try {
                        const caps = videoTrack.getCapabilities();
                        flashBtn.style.display = caps.torch ? 'block' : 'none';
                    } catch {
                        flashBtn.style.display = 'none';
                    }
                }
            }
        });

    } catch (err) {
        console.error('Error cámara:', err);
        alert('No se pudo acceder a la cámara.');
        stopCamera();
    }
}

function stopCamera() {
    scanning = false;
    flashEnabled = false;
    if (videoTrack) {
        try { videoTrack.applyConstraints({ advanced: [{ torch: false }] }); } catch {}
    }
    if (codeReader) codeReader.reset();
    if (stream) {
        stream.getTracks().forEach(t => t.stop());
        stream = null;
    }
    const ve = document.getElementById('video');
    if (ve) ve.srcObject = null;
    cameraContainer.classList.remove('active');
    cameraBtn.innerHTML = '📷';
    flashBtn.classList.remove('flash-active');
    videoTrack = null;
}

async function toggleFlash() {
    if (!videoTrack) return;
    try {
        flashEnabled = !flashEnabled;
        await videoTrack.applyConstraints({ advanced: [{ torch: flashEnabled }] });
        flashBtn.classList.toggle('flash-active', flashEnabled);
    } catch (err) {
        console.error('Error flash:', err);
    }
}

// ============================================================
// INICIO
// ============================================================

checkSession();
