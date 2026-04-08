console.log('Dashboard JavaScript loaded');

const logoutBtn = document.getElementById('logoutBtn');
const userInfo = document.getElementById('userInfo');
let storedToken = localStorage.getItem('hkrelhr_access_token') || sessionStorage.getItem('hkrelhr_access_token');
let currentUser = null;

if (!storedToken) {
    console.warn('No access token found. Dashboard stays open, but protected data may fail.');
}

// Navigation
const navButtons = document.querySelectorAll('.nav-btn');
const sections = document.querySelectorAll('.section');
const pageTitle = document.getElementById('pageTitle');
const pageSubtitle = document.getElementById('pageSubtitle');
const mobileMenuBtn = document.getElementById('mobileMenuBtn');
const mobileOverlay = document.getElementById('mobileOverlay');
const closeMobileMenu = document.getElementById('closeMobileMenu');
let manualLogoutRequested = false;
let sessionCheckTimer = null;
let refreshPromise = null;
let membershipExpired = false;
let membershipAlertShown = false;

const ITEMS_PER_PAGE = 10;
const PAGINATION_THRESHOLD = 20;
const paginationState = {
    clients: 1,
    salesHistory: 1,
    activeSessions: 1,
    securityLogs: 1,
};
let clientSearchTerm = '';
const superadminState = {
    users: { page: 1, pageSize: 10, q: '' },
    payments: { page: 1, pageSize: 10, q: '', status: '' },
    storeOrders: { page: 1, pageSize: 10, q: '', payoutStatus: '', orderStatus: '' },
};

function getPaginatedItems(items, key) {
    const totalItems = items.length;
    const totalPages = Math.max(1, Math.ceil(totalItems / ITEMS_PER_PAGE));
    const shouldPaginate = totalItems > PAGINATION_THRESHOLD;

    if (!shouldPaginate) {
        paginationState[key] = 1;
        return {
            visibleItems: items,
            paginationHtml: '',
        };
    }

    const currentPage = Math.min(Math.max(paginationState[key] || 1, 1), totalPages);
    paginationState[key] = currentPage;

    const start = (currentPage - 1) * ITEMS_PER_PAGE;
    const end = start + ITEMS_PER_PAGE;
    const visibleItems = items.slice(start, end);

    const paginationHtml = `
        <div class="mt-4 flex flex-col gap-3 rounded-xl border border-slate-700 bg-slate-800/70 p-3 sm:flex-row sm:items-center sm:justify-between">
            <p class="text-xs text-slate-400">Mostrando ${start + 1}-${Math.min(end, totalItems)} de ${totalItems}</p>
            <div class="flex items-center gap-2">
                <button type="button" class="rounded-lg border border-slate-600 px-3 py-1.5 text-xs font-semibold text-slate-200 transition hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-40"
                    data-page-target="${key}" data-page-action="prev" ${currentPage === 1 ? 'disabled' : ''}>
                    Anterior
                </button>
                <span class="text-xs text-slate-300">${currentPage}/${totalPages}</span>
                <button type="button" class="rounded-lg border border-slate-600 px-3 py-1.5 text-xs font-semibold text-slate-200 transition hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-40"
                    data-page-target="${key}" data-page-action="next" ${currentPage === totalPages ? 'disabled' : ''}>
                    Siguiente
                </button>
            </div>
        </div>
    `;

    return {
        visibleItems,
        paginationHtml,
    };
}

async function refreshPaginatedSection(sectionKey) {
    if (sectionKey === 'clients') {
        await fetchClientsList();
        return;
    }

    if (sectionKey === 'salesHistory') {
        await fetchSalesHistory();
        return;
    }

    if (sectionKey === 'activeSessions') {
        await fetchActiveSessions();
        return;
    }

    if (sectionKey === 'securityLogs') {
        await fetchSecurityLogs();
    }
}

function parseRequiredNumberInput(elementId, fieldLabel) {
    const element = document.getElementById(elementId);
    const raw = element?.value?.trim();
    if (!raw) {
        throw new Error(`${fieldLabel} es obligatorio`);
    }
    const value = Number(raw);
    if (!Number.isFinite(value)) {
        throw new Error(`${fieldLabel} no es valido`);
    }
    return value;
}

function clearStoredSession() {
    localStorage.removeItem('hkrelhr_access_token');
    localStorage.removeItem('hkrelhr_refresh_token');
    localStorage.removeItem('hkrelhr_user');
    sessionStorage.removeItem('hkrelhr_access_token');
    sessionStorage.removeItem('hkrelhr_refresh_token');
    sessionStorage.removeItem('hkrelhr_user');
    storedToken = null;
}

function redirectToLogin() {
    window.location.href = '/login';
}

async function forceSessionLogout(reason = 'Tu sesion fue cerrada.') {
    console.warn(reason);
    clearStoredSession();
    redirectToLogin();
}

async function refreshAccessToken() {
    const storedRefreshToken = localStorage.getItem('hkrelhr_refresh_token') || sessionStorage.getItem('hkrelhr_refresh_token');
    if (!storedRefreshToken) {
        return false;
    }

    if (refreshPromise) {
        return refreshPromise;
    }

    refreshPromise = (async () => {
        try {
            const response = await fetch('/api/v1/users/refresh', {
                method: 'POST',
                credentials: 'same-origin',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({ refresh_token: storedRefreshToken })
            });

            if (!response.ok) {
                return false;
            }

            const data = await response.json();
            localStorage.setItem('hkrelhr_access_token', data.access_token);
            localStorage.setItem('hkrelhr_refresh_token', data.refresh_token);
            localStorage.setItem('hkrelhr_user', JSON.stringify(data.user));
            sessionStorage.setItem('hkrelhr_access_token', data.access_token);
            sessionStorage.setItem('hkrelhr_refresh_token', data.refresh_token);
            sessionStorage.setItem('hkrelhr_user', JSON.stringify(data.user));
            storedToken = data.access_token;
            return true;
        } catch (err) {
            console.error('Error refreshing access token:', err);
            return false;
        } finally {
            refreshPromise = null;
        }
    })();

    return refreshPromise;
}

async function validateActiveSession() {
    if (!storedToken) {
        if (await refreshAccessToken()) {
            return true;
        }
        await forceSessionLogout('No hay sesion valida en el dashboard.');
        return false;
    }

    try {
        const response = await fetch('/api/v1/users/session-status', {
            headers: {
                Authorization: `Bearer ${storedToken}`
            }
        });

        const payload = await response.json().catch(() => ({}));

        if (response.status === 401) {
            if (await refreshAccessToken()) {
                return true;
            }
            await forceSessionLogout('La sesion fue revocada o expiro.');
            return false;
        }

        if (response.ok && payload && payload.valid === false && payload.membership_expired) {
            enforceMembershipExpiredMode(payload.detail, payload.payment_url || '/contratar');
            return true;
        }

        return response.ok;
    } catch (err) {
        console.error('Error validating active session:', err);
        return true;
    }
}

function enforceMembershipExpiredMode(detail = 'Tu membresia esta vencida.', paymentUrl = '/contratar') {
    membershipExpired = true;

    navButtons.forEach((btn) => {
        const section = btn.dataset.section;
        const blocked = section !== 'mi-perfil';
        btn.disabled = blocked;
        btn.classList.toggle('opacity-50', blocked);
        btn.classList.toggle('cursor-not-allowed', blocked);
    });

    if (!membershipAlertShown) {
        alert(`${detail} Debes pagar para reactivar tu cuenta.`);
        membershipAlertShown = true;
    }

    const currentProfileSection = document.getElementById('section-mi-perfil');
    if (currentProfileSection && currentProfileSection.classList.contains('hidden')) {
        sections.forEach((s) => s.classList.add('hidden'));
        currentProfileSection.classList.remove('hidden');
        updatePageTitle('mi-perfil');
        loadSectionData('mi-perfil');
    }

    const notice = document.getElementById('profileExpiredNotice');
    if (notice) {
        notice.classList.remove('hidden');
        const paymentLink = notice.querySelector('a');
        if (paymentLink) {
            paymentLink.href = paymentUrl;
        }
    }
}

function startSessionValidationLoop() {
    if (sessionCheckTimer) {
        clearInterval(sessionCheckTimer);
    }

    sessionCheckTimer = setInterval(() => {
        validateActiveSession();
    }, 3000);
}

// Mobile menu
mobileMenuBtn.addEventListener('click', () => {
    mobileOverlay.classList.remove('hidden');
});

closeMobileMenu.addEventListener('click', () => {
    mobileOverlay.classList.add('hidden');
});

// Navigation handler
navButtons.forEach(btn => {
    btn.addEventListener('click', () => {
        console.log('Navigation button clicked:', btn.dataset.section);
        const section = btn.dataset.section;

        if (membershipExpired && section !== 'mi-perfil') {
            alert('Tu membresia esta vencida. Solo puedes ver Mi Perfil hasta realizar el pago.');
            return;
        }

        // Update active button
        navButtons.forEach(b => b.classList.remove('active', 'bg-slate-800', 'text-white'));
        navButtons.forEach(b => b.classList.add('text-slate-300'));
        btn.classList.add('active', 'bg-slate-800', 'text-white');

        // Show selected section
        sections.forEach(s => s.classList.add('hidden'));
        document.getElementById(`section-${section}`).classList.remove('hidden');

        // Update page title
        updatePageTitle(section);

        // Close mobile menu
        mobileOverlay.classList.add('hidden');

        // Load section data
        loadSectionData(section);
    });
});

function updatePageTitle(section) {
    const titles = {
        'inicio': { title: 'Dashboard Financiero', subtitle: 'Resumen de ingresos, egresos y métricas clave.' },
        'cliente': { title: 'Nuevo Cliente', subtitle: 'Registrar un nuevo cliente en el sistema.' },
        'venta': { title: 'Nueva Venta', subtitle: 'Se usa el precio cliente del producto y se calcula la ganancia automaticamente.' },
        'historial-ventas': { title: 'Historial de Ventas', subtitle: 'Ver todas las ventas registradas en el sistema.' },
        'ver-clientes': { title: 'Lista de Clientes', subtitle: 'Ver todos los clientes registrados en el sistema.' },
        'top-ventas': { title: 'Top Ventas', subtitle: 'Análisis de las mejores ventas del período.' },
        'mi-perfil': { title: 'Mi Perfil', subtitle: 'Información de tu cuenta y datos personales.' },
        'referido': { title: 'Referido', subtitle: 'Gana 20% por cada compra validada con tu código.' },
        'superadmin': { title: 'Superadmin', subtitle: 'Control absoluto del sistema completo.' },
        'producto': { title: 'Productos', subtitle: 'Gestión de productos y servicios.' },
        'tienda': { title: 'Tienda', subtitle: 'Pedidos de tu tienda y liquidaciones pendientes o pagadas.' },
        'seguridad': { title: 'Seguridad', subtitle: 'Monitorea la actividad de seguridad y sesiones.' }
    };

    const titleData = titles[section] || titles.inicio;
    pageTitle.textContent = titleData.title;
    pageSubtitle.textContent = titleData.subtitle;
}

async function loadSectionData(section) {
    if (membershipExpired && section !== 'mi-perfil') {
        return;
    }

    switch(section) {
        case 'inicio':
            await Promise.all([fetchUser(), fetchFinance(), fetchClients()]);
            break;
        case 'cliente':
            // Initialize forms when client section is loaded
            setTimeout(initializeForms, 100);
            break;
        case 'venta':
            await Promise.all([loadClientsForSale(), loadProductsForSale()]);
            // Initialize forms when sale section is loaded
            setTimeout(initializeForms, 100);
            break;
        case 'historial-ventas':
            await fetchSalesHistory();
            break;
        case 'ver-clientes':
            await fetchClientsList();
            break;
        case 'top-ventas':
            await fetchTopSales();
            break;
        case 'mi-perfil':
            await fetchUser();
            displayProfile();
            break;
        case 'referido':
            await fetchReferralStats();
            break;
        case 'superadmin':
            await loadSuperadminData();
            break;
        case 'producto':
            await loadProducts();
            // Initialize forms when product section is loaded
            setTimeout(initializeForms, 100);
            break;
        case 'tienda':
            await fetchStoreDashboard();
            break;
        case 'seguridad':
            await Promise.all([fetchActiveSessions(), fetchSecurityLogs()]);
            break;
    }
}

async function fetchUser() {
    try {
        const response = await fetch('/api/v1/users/me', {
            headers: {
                Authorization: `Bearer ${storedToken}`
            }
        });

        if (!response.ok) {
            if (response.status === 401) {
                throw new Error('No autorizado');
            }
            throw new Error('Error al cargar usuario');
        }

        const user = await response.json();
        currentUser = user;
        toggleSuperadminVisibility(Boolean(user.is_super_admin));
        toggleStoreOwnerVisibility(Boolean(user.membership_level === 'suprema' || user.store_slug || user.store_enabled));

        // Update profile information
        const userName = document.getElementById('userName');
        const userEmail = document.getElementById('userEmail');
        const userRole = document.getElementById('userRole');
        const userUsername = document.getElementById('userUsername');
        const userInitials = document.getElementById('userInitials');
        const userCreated = document.getElementById('userCreated');
        const userLastLogin = document.getElementById('userLastLogin');

        if (userName) userName.textContent = `${user.nombre || ''} ${user.apellido || ''}`.trim() || user.username;
        if (userEmail) userEmail.textContent = user.email || '';
        if (userRole) userRole.textContent = user.is_super_admin ? 'Super Administrador' : 'Usuario';
        if (userUsername) userUsername.textContent = user.username;
        if (userInitials) {
            const initials = `${user.nombre?.[0] || ''}${user.apellido?.[0] || ''}`.toUpperCase() || user.username?.[0]?.toUpperCase() || 'U';
            userInitials.textContent = initials;
        }
        if (userCreated) userCreated.textContent = user.created_at ? new Date(user.created_at).toLocaleDateString() : 'N/A';
        if (userLastLogin) {
            const lastLoginAt = user.last_login_at ? new Date(user.last_login_at).toLocaleString() : null;
            userLastLogin.textContent = lastLoginAt
                ? `${lastLoginAt} - IP ${user.last_login_ip || 'N/A'}`
                : 'N/A';
        }

        // Keep old format for compatibility when the legacy element exists
        if (userInfo) {
            userInfo.textContent = JSON.stringify(user, null, 2);
        }
    } catch (err) {
        console.error(err);
        if (err instanceof Error && err.message === 'No autorizado') {
            await forceSessionLogout('La sesion fue revocada o expiro.');
        }
    }
}

function toggleStoreOwnerVisibility(isStoreOwner) {
    document.querySelectorAll('[data-store-owner-only]').forEach((el) => {
        if (isStoreOwner) {
            el.classList.remove('hidden');
        } else {
            el.classList.add('hidden');
        }
    });
}

function toggleSuperadminVisibility(isSuperadmin) {
    document.querySelectorAll('[data-superadmin-only]').forEach((el) => {
        if (isSuperadmin) {
            el.classList.remove('hidden');
        } else {
            el.classList.add('hidden');
        }
    });
}

function formatDateTime(value) {
    if (!value) return '-';
    return new Date(value).toLocaleString('es-ES');
}

function formatDateShort(value) {
    if (!value) return '-';
    return new Date(value).toLocaleDateString('es-ES');
}

async function fetchSuperadminOverview() {
    const response = await fetch('/api/v1/admin/overview', {
        headers: { Authorization: `Bearer ${storedToken}` }
    });
    if (!response.ok) {
        throw new Error('No se pudo cargar overview superadmin');
    }
    const data = await response.json();

    document.getElementById('saTotalIngresos').textContent = `$${Number(data.memberships?.total_ingresos || 0).toFixed(2)}`;
    document.getElementById('saTotalEgresos').textContent = `$${Number(data.memberships?.total_egresos || 0).toFixed(2)}`;
    document.getElementById('saTotalBalance').textContent = `$${Number(data.memberships?.total_balance || 0).toFixed(2)}`;
    document.getElementById('saTotalClients').textContent = String(data.memberships?.total_clientes || 0);
    document.getElementById('saTotalUsers').textContent = String(data.users?.total || 0);
    document.getElementById('saTotalPayments').textContent = String(data.payments?.total || 0);
    document.getElementById('saReferralCommission').textContent = `$${Number(data.payments?.total_referral_commission || 0).toFixed(2)}`;
    renderSuperadminMembershipPeriods(data.memberships?.periodos || {});
}

function setSuperadminPeriodRow(prefix, periodData) {
    const ingresosEl = document.getElementById(`${prefix}Ingresos`);
    const egresosEl = document.getElementById(`${prefix}Egresos`);
    const balanceEl = document.getElementById(`${prefix}Balance`);
    const clientesEl = document.getElementById(`${prefix}Clientes`);

    if (ingresosEl) ingresosEl.textContent = `$${Number(periodData?.ingresos || 0).toFixed(2)}`;
    if (egresosEl) egresosEl.textContent = `$${Number(periodData?.egresos || 0).toFixed(2)}`;
    if (balanceEl) balanceEl.textContent = `$${Number(periodData?.balance || 0).toFixed(2)}`;
    if (clientesEl) clientesEl.textContent = String(periodData?.clientes || 0);
}

function renderSuperadminMembershipPeriods(periodos) {
    setSuperadminPeriodRow('saPeriodoDia', periodos.dia_actual);
    setSuperadminPeriodRow('saPeriodoSemana1', periodos.semana_1);
    setSuperadminPeriodRow('saPeriodoSemana2', periodos.semana_2);
    setSuperadminPeriodRow('saPeriodoSemana3', periodos.semana_3);
    setSuperadminPeriodRow('saPeriodoMes', periodos.mes_actual);
    setSuperadminPeriodRow('saPeriodoAnio', periodos.anio_actual);
}

function renderSimplePagination(meta, targetPrefix) {
    const currentPage = meta?.page || 1;
    const totalPages = meta?.total_pages || 1;
    const total = meta?.total || 0;
    const disabledPrev = currentPage <= 1 ? 'disabled opacity-50' : '';
    const disabledNext = currentPage >= totalPages ? 'disabled opacity-50' : '';

    return `
        <p class="text-xs text-slate-400">Total: ${total}</p>
        <div class="flex items-center gap-2">
            <button data-admin-page-target="${targetPrefix}" data-admin-page-action="prev" class="rounded-lg border border-slate-700 px-3 py-1 text-xs text-slate-200 ${disabledPrev}">Anterior</button>
            <span class="text-xs text-slate-300">${currentPage}/${totalPages}</span>
            <button data-admin-page-target="${targetPrefix}" data-admin-page-action="next" class="rounded-lg border border-slate-700 px-3 py-1 text-xs text-slate-200 ${disabledNext}">Siguiente</button>
        </div>
    `;
}

async function fetchSuperadminUsers() {
    const { page, pageSize, q } = superadminState.users;
    const response = await fetch(`/api/v1/admin/users?page=${page}&page_size=${pageSize}&q=${encodeURIComponent(q)}`, {
        headers: { Authorization: `Bearer ${storedToken}` }
    });
    if (!response.ok) {
        throw new Error('No se pudo cargar usuarios superadmin');
    }

    const payload = await response.json();
    const users = payload.items || [];
    const container = document.getElementById('superadminUsers');
    const paginationContainer = document.getElementById('superadminUsersPagination');
    if (!container) return;

    container.innerHTML = `
        <table class="w-full text-sm">
            <thead>
                <tr class="text-left text-slate-300 border-b border-slate-700">
                    <th class="py-2 pr-2">ID</th>
                    <th class="py-2 pr-2">Usuario</th>
                    <th class="py-2 pr-2">Codigo referido</th>
                    <th class="py-2 pr-2">Link referido</th>
                    <th class="py-2 pr-2">Plan</th>
                    <th class="py-2 pr-2">Vence</th>
                    <th class="py-2 pr-2">Estado</th>
                    <th class="py-2 pr-2">Baneado</th>
                    <th class="py-2 pr-2">Superadmin</th>
                    <th class="py-2 pr-2">Acciones</th>
                </tr>
            </thead>
            <tbody>
                ${users.map((u) => `
                    ${(() => {
                        const referralCode = u.tlg_id ? String(u.tlg_id) : '';
                        const referralLink = referralCode
                            ? `${window.location.origin}/contratar?ally_id=${encodeURIComponent(referralCode)}`
                            : '';
                        return `
                    <tr class="border-b border-slate-800 text-slate-200">
                        <td class="py-2 pr-2">${u.id}</td>
                        <td class="py-2 pr-2">${u.username}</td>
                        <td class="py-2 pr-2">${u.tlg_id || '-'}</td>
                        <td class="py-2 pr-2">
                            ${referralLink
                                ? `<a href="${referralLink}" target="_blank" class="text-cyan-300 hover:underline">Abrir link</a>`
                                : '<span class="text-slate-500">Sin link</span>'}
                        </td>
                        <td class="py-2 pr-2">${u.membership_level || '-'}</td>
                        <td class="py-2 pr-2">${formatDateShort(u.membership_expires_at)}</td>
                        <td class="py-2 pr-2">${u.active ? 'Activo' : 'Inactivo'}</td>
                        <td class="py-2 pr-2">${u.banned ? 'Sí' : 'No'}</td>
                        <td class="py-2 pr-2">${u.is_super_admin ? 'Sí' : 'No'}</td>
                        <td class="py-2 pr-2">
                            <div class="flex flex-wrap gap-2">
                                <button data-admin-action="view-user" data-admin-userid="${u.id}" class="rounded-lg border border-slate-500/40 px-2 py-1 text-xs text-slate-200">Ver info</button>
                                <button data-admin-action="toggle-active" data-admin-userid="${u.id}" data-admin-active="${u.active}" class="rounded-lg border border-cyan-500/40 px-2 py-1 text-xs text-cyan-300">${u.active ? 'Desactivar' : 'Activar'}</button>
                                <button data-admin-action="toggle-banned" data-admin-userid="${u.id}" data-admin-banned="${u.banned}" class="rounded-lg border border-rose-500/40 px-2 py-1 text-xs text-rose-300">${u.banned ? 'Desbanear' : 'Banear'}</button>
                                <button data-admin-action="set-plan" data-admin-userid="${u.id}" class="rounded-lg border border-amber-500/40 px-2 py-1 text-xs text-amber-300">Cambiar plan</button>
                                <button data-admin-action="reset-password" data-admin-userid="${u.id}" class="rounded-lg border border-fuchsia-500/40 px-2 py-1 text-xs text-fuchsia-300">Cambiar pass</button>
                                <button data-admin-action="set-superadmin" data-admin-userid="${u.id}" data-admin-superadmin="${u.is_super_admin}" class="rounded-lg border border-violet-500/40 px-2 py-1 text-xs text-violet-300">${u.is_super_admin ? 'Quitar SA' : 'Dar SA'}</button>
                                <button data-admin-action="delete-user" data-admin-userid="${u.id}" data-admin-username="${u.username}" class="rounded-lg border border-red-500/40 px-2 py-1 text-xs text-red-300">Eliminar</button>
                            </div>
                        </td>
                    </tr>
                        `;
                    })()}
                `).join('')}
            </tbody>
        </table>
    `;

    if (paginationContainer) {
        paginationContainer.innerHTML = renderSimplePagination(payload.meta || {}, 'users');
    }
}

async function fetchSuperadminPayments() {
    const { page, pageSize, q, status } = superadminState.payments;
    const response = await fetch(`/api/v1/admin/payments?page=${page}&page_size=${pageSize}&q=${encodeURIComponent(q)}&status=${encodeURIComponent(status)}`, {
        headers: { Authorization: `Bearer ${storedToken}` }
    });
    if (!response.ok) {
        throw new Error('No se pudo cargar pagos superadmin');
    }

    const payload = await response.json();
    const payments = payload.items || [];
    const container = document.getElementById('superadminPayments');
    const paginationContainer = document.getElementById('superadminPaymentsPagination');
    if (!container) return;

    container.innerHTML = `
        <table class="w-full text-sm">
            <thead>
                <tr class="text-left text-slate-300 border-b border-slate-700">
                    <th class="py-2 pr-2">ID</th>
                    <th class="py-2 pr-2">Estado</th>
                    <th class="py-2 pr-2">Plan</th>
                    <th class="py-2 pr-2">Base</th>
                    <th class="py-2 pr-2">Exacto</th>
                    <th class="py-2 pr-2">Cliente</th>
                    <th class="py-2 pr-2">Referido</th>
                    <th class="py-2 pr-2">Comision</th>
                    <th class="py-2 pr-2">Creado</th>
                    <th class="py-2 pr-2">Acciones</th>
                </tr>
            </thead>
            <tbody>
                ${payments.map((p) => `
                    <tr class="border-b border-slate-800 text-slate-200">
                        <td class="py-2 pr-2">${p.id}</td>
                        <td class="py-2 pr-2">${p.status}</td>
                        <td class="py-2 pr-2">${p.plan_label}</td>
                        <td class="py-2 pr-2">$${Number(p.base_amount || 0).toFixed(2)}</td>
                        <td class="py-2 pr-2">$${Number(p.exact_amount || 0).toFixed(2)}</td>
                        <td class="py-2 pr-2">${p.user_username || p.full_name}</td>
                        <td class="py-2 pr-2">${p.referral_username || '-'}</td>
                        <td class="py-2 pr-2">$${Number(p.referral_commission_amount || 0).toFixed(2)}</td>
                        <td class="py-2 pr-2">${formatDateTime(p.created_at)}</td>
                        <td class="py-2 pr-2"><button data-admin-action="delete-payment" data-admin-paymentid="${p.id}" class="rounded-lg border border-red-500/40 px-2 py-1 text-xs text-red-300">Eliminar</button></td>
                    </tr>
                `).join('')}
            </tbody>
        </table>
    `;

    if (paginationContainer) {
        paginationContainer.innerHTML = renderSimplePagination(payload.meta || {}, 'payments');
    }
}

async function fetchSuperadminStoreOrders() {
    const { page, pageSize, q, payoutStatus, orderStatus } = superadminState.storeOrders;
    const response = await fetch(`/api/v1/admin/store-orders?page=${page}&page_size=${pageSize}&q=${encodeURIComponent(q)}&payout_status=${encodeURIComponent(payoutStatus)}&order_status=${encodeURIComponent(orderStatus)}`, {
        headers: { Authorization: `Bearer ${storedToken}` }
    });
    if (!response.ok) {
        throw new Error('No se pudieron cargar liquidaciones de tienda');
    }

    const payload = await response.json();
    const orders = payload.items || [];
    const container = document.getElementById('superadminStoreOrders');
    const paginationContainer = document.getElementById('superadminStoreOrdersPagination');
    if (!container) return;

    container.innerHTML = `
        <table class="w-full text-sm">
            <thead>
                <tr class="text-left text-slate-300 border-b border-slate-700">
                    <th class="py-2 pr-2">Pedido</th>
                    <th class="py-2 pr-2">Dueño</th>
                    <th class="py-2 pr-2">Producto</th>
                    <th class="py-2 pr-2">Cliente</th>
                    <th class="py-2 pr-2">Total</th>
                    <th class="py-2 pr-2">Pedido</th>
                    <th class="py-2 pr-2">Liquidación</th>
                    <th class="py-2 pr-2">Pagado al usuario</th>
                    <th class="py-2 pr-2">Acciones</th>
                </tr>
            </thead>
            <tbody>
                ${orders.map((order) => `
                    <tr class="border-b border-slate-800 text-slate-200">
                        <td class="py-2 pr-2">#${order.id}</td>
                        <td class="py-2 pr-2">${order.owner_username || '-'}</td>
                        <td class="py-2 pr-2">${order.product_name || '-'}</td>
                        <td class="py-2 pr-2">${order.customer_name}<br><span class="text-xs text-slate-400">${order.customer_contact || ''}</span></td>
                        <td class="py-2 pr-2">$${Number(order.total_amount || 0).toFixed(2)}</td>
                        <td class="py-2 pr-2">${order.order_status}</td>
                        <td class="py-2 pr-2">${order.payout_status}</td>
                        <td class="py-2 pr-2">${formatDateTime(order.payout_paid_at)}</td>
                        <td class="py-2 pr-2">
                            <div class="flex flex-wrap gap-2">
                                <button data-admin-action="mark-store-payout-paid" data-admin-storeorderid="${order.id}" class="rounded-lg border border-emerald-500/40 px-2 py-1 text-xs text-emerald-300">Marcar pagado</button>
                                <button data-admin-action="mark-store-payout-pending" data-admin-storeorderid="${order.id}" class="rounded-lg border border-amber-500/40 px-2 py-1 text-xs text-amber-300">Marcar pendiente</button>
                            </div>
                        </td>
                    </tr>
                `).join('')}
            </tbody>
        </table>
    `;

    if (paginationContainer) {
        paginationContainer.innerHTML = renderSimplePagination(payload.meta || {}, 'store-orders');
    }
}

async function loadSuperadminData() {
    try {
        await Promise.all([
            fetchSuperadminOverview(),
            fetchSuperadminUsers(),
            fetchSuperadminPayments(),
            fetchSuperadminStoreOrders(),
        ]);
    } catch (err) {
        console.error(err);
    }
}

async function adminMarkStorePayout(orderId, payoutStatus) {
    const response = await fetch(`/api/v1/admin/store-orders/${orderId}/mark-payout`, {
        method: 'POST',
        headers: {
            Authorization: `Bearer ${storedToken}`,
            'Content-Type': 'application/json',
        },
        body: JSON.stringify({ payout_status: payoutStatus }),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
        throw new Error(data.detail || 'No se pudo actualizar la liquidación');
    }
    return data;
}

async function fetchStoreDashboard() {
    try {
        const response = await fetch('/api/v1/store/owner/dashboard', {
            headers: { Authorization: `Bearer ${storedToken}` }
        });

        const data = await response.json().catch(() => ({}));
        if (!response.ok) {
            throw new Error(data.detail || 'No se pudo cargar la tienda del usuario');
        }

        document.getElementById('storeOwnerTotalOrders').textContent = String(data.summary?.total_orders || 0);
        document.getElementById('storeOwnerPaidOrders').textContent = String(data.summary?.paid_orders || 0);
        document.getElementById('storeOwnerPendingPayout').textContent = `$${Number(data.summary?.pending_payout || 0).toFixed(2)}`;
        document.getElementById('storeOwnerPaidOut').textContent = `$${Number(data.summary?.paid_out || 0).toFixed(2)}`;
        document.getElementById('storeOwnerStatus').textContent = data.store?.enabled ? 'Activa' : 'Desactivada';
        document.getElementById('storeOwnerSlug').textContent = data.store?.slug || '-';
        document.getElementById('storeOwnerSuspendedReason').textContent = data.store?.suspended_reason || '-';

        const publicLinkBtn = document.getElementById('storeOwnerPublicLink');
        if (publicLinkBtn) {
            if (data.store?.link) {
                publicLinkBtn.href = data.store.link;
                publicLinkBtn.classList.remove('hidden');
            } else {
                publicLinkBtn.classList.add('hidden');
            }
        }

        const container = document.getElementById('storeOwnerOrders');
        if (!container) return;

        const orders = data.orders || [];
        container.innerHTML = `
            <table class="w-full text-sm">
                <thead>
                    <tr class="text-left text-slate-300 border-b border-slate-700">
                        <th class="py-2 pr-2">Pedido</th>
                        <th class="py-2 pr-2">Producto</th>
                        <th class="py-2 pr-2">Cliente</th>
                        <th class="py-2 pr-2">Cantidad</th>
                        <th class="py-2 pr-2">Total</th>
                        <th class="py-2 pr-2">Pedido</th>
                        <th class="py-2 pr-2">Liquidación</th>
                        <th class="py-2 pr-2">Pagado por admin</th>
                    </tr>
                </thead>
                <tbody>
                    ${orders.length ? orders.map((order) => `
                        <tr class="border-b border-slate-800 text-slate-200">
                            <td class="py-2 pr-2">#${order.id}</td>
                            <td class="py-2 pr-2">${order.product_name || '-'}</td>
                            <td class="py-2 pr-2">${order.customer_name}<br><span class="text-xs text-slate-400">${order.customer_contact || ''}</span></td>
                            <td class="py-2 pr-2">${order.quantity}</td>
                            <td class="py-2 pr-2">$${Number(order.total_amount || 0).toFixed(2)}</td>
                            <td class="py-2 pr-2">${order.status}</td>
                            <td class="py-2 pr-2">${order.payout_status}</td>
                            <td class="py-2 pr-2">${formatDateTime(order.payout_paid_at)}</td>
                        </tr>
                    `).join('') : '<tr><td colspan="8" class="py-6 text-center text-slate-400">Sin pedidos de tienda todavía.</td></tr>'}
                </tbody>
            </table>
        `;
    } catch (err) {
        console.error('Error loading store dashboard:', err);
    }
}

async function adminUpdateUser(userId, patchData) {
    const response = await fetch(`/api/v1/admin/users/${userId}`, {
        method: 'PATCH',
        headers: {
            Authorization: `Bearer ${storedToken}`,
            'Content-Type': 'application/json',
        },
        body: JSON.stringify(patchData),
    });

    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
        throw new Error(data.detail || 'No se pudo actualizar usuario');
    }

    return data;
}

async function adminFetchUserDetail(userId) {
    const response = await fetch(`/api/v1/admin/users/${userId}`, {
        headers: { Authorization: `Bearer ${storedToken}` }
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
        throw new Error(data.detail || 'No se pudo obtener detalle');
    }
    return data;
}

async function adminResetPassword(userId, newPassword, reason) {
    const response = await fetch(`/api/v1/admin/users/${userId}/reset-password`, {
        method: 'POST',
        headers: {
            Authorization: `Bearer ${storedToken}`,
            'Content-Type': 'application/json',
        },
        body: JSON.stringify({ new_password: newPassword, reason }),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
        throw new Error(data.detail || 'No se pudo restablecer contraseña');
    }
    return data;
}

async function adminDeletePayment(paymentId) {
    const response = await fetch(`/api/v1/admin/payments/${paymentId}`, {
        method: 'DELETE',
        headers: { Authorization: `Bearer ${storedToken}` },
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
        throw new Error(data.detail || 'No se pudo eliminar pago');
    }
    return data;
}

async function adminMarkReferralPaid(userId) {
    const response = await fetch(`/api/v1/admin/users/${userId}/mark-referral-paid`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${storedToken}` },
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
        throw new Error(data.detail || 'No se pudo marcar pago de referidos');
    }
    return data;
}

async function adminScanMemberships() {
    const response = await fetch('/api/v1/admin/membership/scan-expirations', {
        method: 'POST',
        headers: { Authorization: `Bearer ${storedToken}` },
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
        throw new Error(data.detail || 'No se pudo ejecutar escaneo');
    }
    return data;
}

async function adminCreateMembership(payload) {
    const response = await fetch('/api/v1/admin/users/create-membership', {
        method: 'POST',
        headers: {
            Authorization: `Bearer ${storedToken}`,
            'Content-Type': 'application/json',
        },
        body: JSON.stringify(payload),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
        throw new Error(data.detail || 'No se pudo crear membresia');
    }
    return data;
}

async function adminSendNotification(payload) {
    const response = await fetch('/api/v1/admin/notifications/send', {
        method: 'POST',
        headers: {
            Authorization: `Bearer ${storedToken}`,
            'Content-Type': 'application/json',
        },
        body: JSON.stringify(payload),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
        throw new Error(data.detail || 'No se pudo enviar notificacion');
    }
    return data;
}

async function updateUserAsAdmin(userId, updateData) {
    const response = await fetch(`/api/v1/admin/users/${userId}`, {
        method: 'PATCH',
        headers: {
            Authorization: `Bearer ${storedToken}`,
            'Content-Type': 'application/json',
        },
        body: JSON.stringify(updateData),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
        throw new Error(data.detail || 'No se pudo actualizar usuario');
    }
    return data;
}

async function deleteUserAsAdmin(userId, username) {
    try {
        const response = await fetch(`/api/v1/admin/users/${userId}`, {
            method: 'DELETE',
            headers: {
                Authorization: `Bearer ${storedToken}`,
                'Content-Type': 'application/json',
            },
        });
        const data = await response.json().catch(() => ({}));
        if (!response.ok) {
            throw new Error(data.detail || 'No se pudo eliminar usuario');
        }
        alert(`✓ Usuario ${username} eliminado correctamente`);
        await fetchSuperadminUsers();  // Refresh users list
    } catch (error) {
        console.error('Error deleting user:', error);
        alert(`❌ Error: ${error.message}`);
    }
}

function changeSecurityLogsPage(direction) {
    const currentPage = superadminState.securityLogs?.page || 1;
    superadminState.securityLogs = superadminState.securityLogs || {};
    superadminState.securityLogs.page = currentPage + direction;
    fetchSecurityLogs();
}

function openUserEditForm(user) {
    const editSection = document.getElementById('superadminEditUserSection');
    if (!editSection) return;
    
    // Populate form fields
    document.getElementById('editUserUsername').value = user.username || '';
    document.getElementById('editUserTlgId').value = user.tlg_id || '';
    document.getElementById('editUserChatId').value = user.telegram_chat_id || '';
    document.getElementById('editUserMembership').value = user.membership_level || 'basic';
    document.getElementById('editUserAllyId').value = user.ally_id || '';
    document.getElementById('editUserPassword').value = '';
    document.getElementById('editUserStoreSlug').value = user.store_slug || '';
    document.getElementById('editUserStoreTitle').value = user.store_title || '';
    document.getElementById('editUserStoreEmail').value = user.store_contact_email || '';
    document.getElementById('editUserStoreAppPassword').value = user.store_app_password || '';
    document.getElementById('editUserStoreDescription').value = user.store_description || '';
    document.getElementById('editUserStoreSuspendedReason').value = user.store_suspended_reason || '';
    document.getElementById('editUserActive').checked = user.active || false;
    document.getElementById('editUserBanned').checked = user.banned || false;
    document.getElementById('editUserSuperadmin').checked = user.is_super_admin || false;
    document.getElementById('editUserStoreEnabled').checked = user.store_enabled || false;
    
    // Set expiration datetime
    if (user.membership_expires_at) {
        const date = new Date(user.membership_expires_at);
        const iso = date.toISOString().slice(0, 16);
        document.getElementById('editUserExpires').value = iso;
    } else {
        document.getElementById('editUserExpires').value = '';
    }
    
    document.getElementById('editUserStatus').textContent = '';
    
    // Show edit section
    editSection.classList.remove('hidden');
    
    // Scroll to edit section
    editSection.scrollIntoView({ behavior: 'smooth' });
    
    // Store user ID for later use
    editSection.dataset.userId = user.id;
}

function closeUserEditForm() {
    const editSection = document.getElementById('superadminEditUserSection');
    if (editSection) {
        editSection.classList.add('hidden');
        editSection.dataset.userId = '';
    }
}

function renderSuperadminUserDetail(user) {
    const detail = document.getElementById('superadminUserDetail');
    if (!detail) return;

    const referralCode = user.tlg_id ? String(user.tlg_id) : '';
    const referralLink = referralCode
        ? `${window.location.origin}/contratar?ally_id=${encodeURIComponent(referralCode)}`
        : '';
    const storeLink = user.store_slug
        ? `${window.location.origin}/tienda/${encodeURIComponent(user.store_slug)}`
        : '';
    detail.innerHTML = `
        <div class="grid gap-3 md:grid-cols-2">
            <div><span class="text-slate-400">ID:</span> ${user.id}</div>
            <div><span class="text-slate-400">Usuario:</span> ${user.username}</div>
            <div><span class="text-slate-400">Telegram ID:</span> ${user.tlg_id || '-'}</div>
            <div><span class="text-slate-400">Codigo referido:</span> ${user.tlg_id || 'Sin Telegram ID'}</div>
            <div class="md:col-span-2"><span class="text-slate-400">Link referido:</span> ${referralLink ? `<a href="${referralLink}" target="_blank" class="text-cyan-300 hover:underline">${referralLink}</a>` : 'Sin link de referido'}</div>
            <div><span class="text-slate-400">Chat ID:</span> ${user.telegram_chat_id || '-'}</div>
            <div><span class="text-slate-400">Plan:</span> ${user.membership_level || '-'}</div>
            <div><span class="text-slate-400">Tienda activa:</span> ${user.store_enabled ? 'Sí' : 'No'}</div>
            <div><span class="text-slate-400">Slug tienda:</span> ${user.store_slug || '-'}</div>
            <div class="md:col-span-2"><span class="text-slate-400">Link tienda:</span> ${storeLink ? `<a href="${storeLink}" target="_blank" class="text-cyan-300 hover:underline">${storeLink}</a>` : 'Sin tienda pública'}</div>
            <div><span class="text-slate-400">Titulo tienda:</span> ${user.store_title || '-'}</div>
            <div><span class="text-slate-400">Correo tienda:</span> ${user.store_contact_email || '-'}</div>
            <div class="md:col-span-2"><span class="text-slate-400">Descripcion tienda:</span> ${user.store_description || '-'}</div>
            <div class="md:col-span-2"><span class="text-slate-400">Suspension tienda:</span> ${user.store_suspended_reason || '-'}</div>
            <div><span class="text-slate-400">Vence:</span> ${formatDateTime(user.membership_expires_at)}</div>
            <div><span class="text-slate-400">Activo:</span> ${user.active ? 'Sí' : 'No'}</div>
            <div><span class="text-slate-400">Baneado:</span> ${user.banned ? 'Sí' : 'No'}</div>
            <div><span class="text-slate-400">Superadmin:</span> ${user.is_super_admin ? 'Sí' : 'No'}</div>
            <div><span class="text-slate-400">Ally ID:</span> ${user.ally_id || '-'}</div>
            <div><span class="text-slate-400">Creado:</span> ${formatDateTime(user.created_at)}</div>
            <div><span class="text-slate-400">Última actividad:</span> ${formatDateTime(user.last_activity)}</div>
        </div>
        <div class="mt-4 rounded-xl border border-slate-700 bg-slate-950/60 p-3 text-sm">
            <p class="text-slate-400 mb-2">Resumen de comisiones por referido</p>
            <div class="grid gap-2 md:grid-cols-2 lg:grid-cols-4 text-slate-200">
                <div>Total ganado: $${Number(user.referral_summary?.total_earned || 0).toFixed(2)}</div>
                <div>Total pagado: $${Number(user.referral_summary?.total_paid || 0).toFixed(2)}</div>
                <div>Pendiente por pagar: $${Number(user.referral_summary?.pending_payout || 0).toFixed(2)}</div>
                <div>Referidos pagados: ${Number(user.referral_summary?.paid_referrals || 0)}</div>
            </div>
        </div>
        <div class="mt-4">
            <button id="editUserDetailBtn" data-user-id="${user.id}" class="rounded-lg border border-blue-400/40 px-4 py-2 text-sm font-bold text-blue-300 hover:bg-blue-400/10">Editar usuario</button>
            <button id="deleteUserDetailBtn" data-user-id="${user.id}" class="ml-2 rounded-lg border border-red-400/40 px-4 py-2 text-sm font-bold text-red-300 hover:bg-red-400/10">Eliminar usuario</button>
            <button data-admin-action="mark-referral-paid" data-admin-userid="${user.id}" class="ml-2 rounded-lg border border-emerald-400/40 px-4 py-2 text-sm font-bold text-emerald-300 hover:bg-emerald-400/10">Marcar pago de referido</button>
        </div>
        <div class="mt-4">
            <p class="text-slate-400 mb-2">Pagos recientes</p>
            <ul class="space-y-1 text-xs text-slate-300">
                ${(user.payments || []).map((p) => `<li>#${p.id} ${p.plan_label} ${p.status} $${Number(p.exact_amount || 0).toFixed(2)} (${formatDateTime(p.created_at)})</li>`).join('') || '<li>Sin pagos</li>'}
            </ul>
        </div>
    `;
    
    // Add event listener for edit button
    const editBtn = document.getElementById('editUserDetailBtn');
    if (editBtn) {
        editBtn.addEventListener('click', () => {
            openUserEditForm(user);
        });
    }
    
    // Add event listener for delete button
    const deleteBtn = document.getElementById('deleteUserDetailBtn');
    if (deleteBtn) {
        deleteBtn.addEventListener('click', async () => {
            if (confirm(`¿Estás seguro de que deseas eliminar a ${user.username}? Esta acción es irreversible.`)) {
                await deleteUserAsAdmin(user.id, user.username);
            }
        });
    }
}

function displayProfile() {
    if (!currentUser) return;

    const user = currentUser;
    
    // Fill profile data
    document.getElementById('profileId').textContent = user.id || 'N/A';
    document.getElementById('profileName').textContent = `${user.nombre || ''} ${user.apellido || ''}`.trim() || user.username;
    document.getElementById('profileUsername').textContent = `@${user.username}`;
    
    // Show Telegram ID only if has value
    const telegramIdContainer = document.getElementById('profileTelegramIdContainer');
    if (user.tlg_id) {
        document.getElementById('profileTelegramId').textContent = user.tlg_id;
        telegramIdContainer.classList.remove('hidden');
    } else {
        telegramIdContainer.classList.add('hidden');
    }
    
    // Show Chat ID Telegram only if has value
    const chatIdContainer = document.getElementById('profileChatIdContainer');
    if (user.telegram_chat_id) {
        document.getElementById('profileChatId').textContent = user.telegram_chat_id;
        chatIdContainer.classList.remove('hidden');
    } else {
        chatIdContainer.classList.add('hidden');
    }
    
    // Membership level label
    const levelLabels = {
        'semanal': 'Plan Semanal',
        'quincenal': 'Plan Quincenal',
        'mensual': 'Plan Mensual',
        'suprema': 'Plan Suprema',
        'admin': 'Administrador',
        'basic': 'Plan Básico',
    };
    const levelLabel = levelLabels[user.membership_level] || (user.membership_level ? user.membership_level.charAt(0).toUpperCase() + user.membership_level.slice(1) : 'Básico');
    document.getElementById('profileMembership').textContent = levelLabel;

    // Membership expiry & days remaining
    const badge = document.getElementById('profileMembershipBadge');
    const expiryEl = document.getElementById('profileMembershipExpiry');
    const daysLeftEl = document.getElementById('profileDaysLeft');
    const daysLabelEl = document.getElementById('profileDaysLabel');

    if (user.membership_expires_at && !['admin'].includes(user.membership_level)) {
        const expiry = new Date(user.membership_expires_at);
        const now = new Date();
        const diffMs = expiry - now;
        const diffDays = Math.ceil(diffMs / (1000 * 60 * 60 * 24));
        const expiredNotice = document.getElementById('profileExpiredNotice');

        expiryEl.textContent = `Vence el ${expiry.toLocaleDateString('es-ES', { year: 'numeric', month: 'long', day: 'numeric' })}`;

        badge.classList.remove('hidden');
        daysLeftEl.textContent = diffDays > 0 ? diffDays : 0;
        daysLabelEl.textContent = diffDays === 1 ? 'día restante' : 'días restantes';

        if (diffDays > 7) {
            badge.className = badge.className.replace(/bg-\S+|text-\S+(?=\s|$)/g, '');
            badge.classList.add('bg-emerald-500/20', 'text-emerald-300');
            daysLeftEl.classList.add('text-emerald-300');
            daysLabelEl.classList.add('text-emerald-400');
        } else if (diffDays > 2) {
            badge.classList.add('bg-yellow-500/20', 'text-yellow-300');
            daysLeftEl.classList.add('text-yellow-300');
            daysLabelEl.classList.add('text-yellow-400');
        } else {
            badge.classList.add('bg-red-500/20', 'text-red-300');
            daysLeftEl.classList.add('text-red-300');
            daysLabelEl.classList.add('text-red-400');
        }

        if (diffDays <= 0) {
            membershipExpired = true;
            if (expiredNotice) {
                expiredNotice.classList.remove('hidden');
            }
        } else if (expiredNotice) {
            expiredNotice.classList.add('hidden');
        }
    } else if (['admin'].includes(user.membership_level)) {
        expiryEl.textContent = '';
        badge.classList.add('hidden');
        const expiredNotice = document.getElementById('profileExpiredNotice');
        if (expiredNotice) {
            expiredNotice.classList.add('hidden');
        }
    } else {
        expiryEl.textContent = 'Sin fecha de vencimiento configurada';
        badge.classList.add('hidden');
        const expiredNotice = document.getElementById('profileExpiredNotice');
        if (expiredNotice) {
            expiredNotice.classList.add('hidden');
        }
    }

    document.getElementById('profileAllyId').textContent = user.ally_id || '-';
    document.getElementById('profileCreated').textContent = user.created_at ? new Date(user.created_at).toLocaleDateString('es-ES', { year: 'numeric', month: 'long', day: 'numeric' }) : 'N/A';
    document.getElementById('profileLastActivity').textContent = user.last_activity ? new Date(user.last_activity).toLocaleString('es-ES') : 'Sin actividad aún';
    
    // Set initials
    const initials = `${user.nombre?.[0] || ''}${user.apellido?.[0] || ''}`.toUpperCase() || user.username?.[0]?.toUpperCase() || 'U';
    document.getElementById('profileInitials').textContent = initials;
    
    // Set status
    document.getElementById('profileStatus').textContent = user.active ? 'Activo' : 'Inactivo';
    document.getElementById('profileBanned').textContent = user.banned ? 'Sí' : 'No';
}

async function fetchReferralStats() {
    try {
        const response = await fetch('/api/v1/payments/referral-stats', {
            headers: {
                Authorization: `Bearer ${storedToken}`
            }
        });

        if (!response.ok) {
            throw new Error('No se pudo cargar estadísticas de referido');
        }

        const data = await response.json();
        const referralCodeEl = document.getElementById('referralCode');
        const referralEarnedEl = document.getElementById('referralEarned');
        const referralEarnedTodayEl = document.getElementById('referralEarnedToday');
        const referralPaidTotalEl = document.getElementById('referralPaidTotal');
        const referralPaidCountEl = document.getElementById('referralPaidCount');
        const referralPendingEl = document.getElementById('referralPending');
        const referralLinkEl = document.getElementById('referralLink');
        const copyReferralBtn = document.getElementById('copyReferralLinkBtn');
        const copyReferralStatusEl = document.getElementById('copyReferralStatus');

        const referralCode = data.referral_code || '';
        const referralLink = referralCode
            ? `${window.location.origin}/contratar?ally_id=${encodeURIComponent(referralCode)}`
            : '';

        if (referralCodeEl) referralCodeEl.textContent = referralCode || 'Sin Telegram ID';
        if (referralEarnedEl) referralEarnedEl.textContent = `$${Number(data.total_ganado || 0).toFixed(2)}`;
        if (referralEarnedTodayEl) referralEarnedTodayEl.textContent = `$${Number(data.total_ganado_hoy || 0).toFixed(2)}`;
        if (referralPaidTotalEl) referralPaidTotalEl.textContent = `$${Number(data.total_pagado || 0).toFixed(2)}`;
        if (referralPaidCountEl) referralPaidCountEl.textContent = String(data.total_referidos_pagados || 0);
        if (referralPendingEl) referralPendingEl.textContent = `Pendientes: ${data.pagos_pendientes || 0}`;
        if (referralLinkEl) referralLinkEl.value = referralLink || 'Agrega tu Telegram ID para generar link';

        if (copyReferralBtn) {
            copyReferralBtn.disabled = !referralLink;
            copyReferralBtn.classList.toggle('opacity-50', !referralLink);
            copyReferralBtn.onclick = async () => {
                if (!referralLink) return;
                try {
                    if (navigator.clipboard && window.isSecureContext) {
                        await navigator.clipboard.writeText(referralLink);
                    } else {
                        const temp = document.createElement('textarea');
                        temp.value = referralLink;
                        temp.setAttribute('readonly', '');
                        temp.style.position = 'fixed';
                        temp.style.left = '-9999px';
                        document.body.appendChild(temp);
                        temp.focus();
                        temp.select();
                        const copied = document.execCommand('copy');
                        document.body.removeChild(temp);
                        if (!copied) {
                            throw new Error('fallback copy failed');
                        }
                    }
                    if (copyReferralStatusEl) copyReferralStatusEl.textContent = 'Link copiado.';
                } catch (copyErr) {
                    if (copyReferralStatusEl) copyReferralStatusEl.textContent = 'No se pudo copiar automáticamente. Selecciona el link y copia manualmente.';
                    console.error(copyErr);
                }
            };
        }
    } catch (err) {
        console.error(err);
    }
}

async function fetchFinance() {
    try {
        const response = await fetch('/api/v1/dashboard/', {
            headers: {
                Authorization: `Bearer ${storedToken}`
            }
        });

        if (!response.ok) {
            console.log('No hay datos de finanzas disponibles');
            return;
        }

        const data = await response.json();

        // Update metrics
        document.getElementById('totalIngresos').textContent = `$${data.total_ingresos?.toFixed(2) || '0.00'}`;
        document.getElementById('totalEgresos').textContent = `$${data.total_egresos?.toFixed(2) || '0.00'}`;
        document.getElementById('balance').textContent = `$${(data.total_ingresos - data.total_egresos)?.toFixed(2) || '0.00'}`;

        renderPeriodSummary(data.periodos || {});
        renderBestPeriods(data.mejores || {});

    } catch (err) {
        console.error('Error fetching finance data:', err);
    }
}

function formatMoney(value) {
    const numeric = Number(value);
    if (!Number.isFinite(numeric)) {
        return '$0.00';
    }
    return `$${numeric.toFixed(2)}`;
}

function setPeriodRow(prefix, periodData) {
    const ingresosEl = document.getElementById(`${prefix}Ingresos`);
    const egresosEl = document.getElementById(`${prefix}Egresos`);
    const balanceEl = document.getElementById(`${prefix}Balance`);
    const mobileIngresosEls = document.querySelectorAll(`[data-period-prefix="${prefix}"][data-period-field="ingresos"]`);
    const mobileEgresosEls = document.querySelectorAll(`[data-period-prefix="${prefix}"][data-period-field="egresos"]`);
    const mobileBalanceEls = document.querySelectorAll(`[data-period-prefix="${prefix}"][data-period-field="balance"]`);

    const ingresosValue = formatMoney(periodData?.ingresos || 0);
    const egresosValue = formatMoney(periodData?.egresos || 0);
    const balanceValue = formatMoney(periodData?.balance || 0);

    if (ingresosEl && egresosEl && balanceEl) {
        ingresosEl.textContent = ingresosValue;
        egresosEl.textContent = egresosValue;
        balanceEl.textContent = balanceValue;
    }

    mobileIngresosEls.forEach((element) => {
        element.textContent = ingresosValue;
    });
    mobileEgresosEls.forEach((element) => {
        element.textContent = egresosValue;
    });
    mobileBalanceEls.forEach((element) => {
        element.textContent = balanceValue;
    });
}

function renderPeriodSummary(periodos) {
    setPeriodRow('periodoDia', periodos.dia_actual);
    setPeriodRow('periodoSemana1', periodos.semana_1);
    setPeriodRow('periodoSemana2', periodos.semana_2);
    setPeriodRow('periodoSemana3', periodos.semana_3);
    setPeriodRow('periodoMes', periodos.mes_actual);
    setPeriodRow('periodoAnio', periodos.anio_actual);
}

function setBestPeriod(labelId, balanceId, payload) {
    const labelEl = document.getElementById(labelId);
    const balanceEl = document.getElementById(balanceId);
    if (!labelEl || !balanceEl) {
        return;
    }

    labelEl.textContent = payload?.periodo || 'Sin datos';
    balanceEl.textContent = formatMoney(payload?.balance || 0);
}

function renderBestPeriods(mejores) {
    setBestPeriod('bestDayLabel', 'bestDayBalance', mejores.mejor_dia);
    setBestPeriod('bestWeekLabel', 'bestWeekBalance', mejores.mejor_semana);
    setBestPeriod('bestMonthLabel', 'bestMonthBalance', mejores.mejor_mes);
    setBestPeriod('bestYearLabel', 'bestYearBalance', mejores.mejor_anio);
}

async function fetchClients() {
    try {
        const response = await fetch('/api/v1/clients/', {
            headers: {
                Authorization: `Bearer ${storedToken}`
            }
        });

        if (!response.ok) {
            console.log('No hay datos de clientes disponibles');
            document.getElementById('totalClientes').textContent = '0';
            return;
        }

        const clients = await response.json();
        document.getElementById('totalClientes').textContent = clients.length || 0;

    } catch (err) {
        console.error('Error fetching clients:', err);
        document.getElementById('totalClientes').textContent = '0';
    }
}

// Actualizar información del producto seleccionado
function getSelectedClientPrice(selectedOption) {
    if (!selectedOption) return null;
    const raw = selectedOption.dataset?.precioPublico;
    if (raw === undefined || raw === null || raw === '') return null;
    const value = Number(raw);
    return Number.isFinite(value) ? value : null;
}

function updateProductInfo() {
    const select = document.getElementById('ventaProducto');
    const selectedOption = select.options[select.selectedIndex];
    
    if (!selectedOption || selectedOption.value === '') {
        document.getElementById('infoPrecioPublico').textContent = '-';
        document.getElementById('infoInversion').textContent = '-';
        document.getElementById('infoGananciaUnitaria').textContent = '-';
        document.getElementById('ventaCantidad').value = '1';
        updateSaleTotal();
        return;
    }

    const clientPrice = getSelectedClientPrice(selectedOption);
    const hasClientPrice = clientPrice !== null;
    const precioPublico = hasClientPrice ? clientPrice : 0;
    const inversion = parseFloat(selectedOption.dataset.inversion || selectedOption.dataset.precio || 0);
    const gananciaUnitaria = precioPublico - inversion;
    
    document.getElementById('infoPrecioPublico').textContent = hasClientPrice ? `$${precioPublico.toFixed(2)}` : 'No definido';
    document.getElementById('infoInversion').textContent = `$${inversion.toFixed(2)}`;
    document.getElementById('infoGananciaUnitaria').innerHTML = gananciaUnitaria >= 0 
        ? `$${gananciaUnitaria.toFixed(2)}` 
        : `<span class="text-red-400">-$${Math.abs(gananciaUnitaria).toFixed(2)}</span>`;
    
    // Actualizar totales
    updateSaleTotal();
}

// Actualizar totales de la venta
function updateSaleTotal() {
    const cantidad = parseInt(document.getElementById('ventaCantidad')?.value || 0);
    const select = document.getElementById('ventaProducto');
    const selectedOption = select.options[select.selectedIndex];
    const clientPrice = getSelectedClientPrice(selectedOption);
    const hasClientPrice = clientPrice !== null;
    const precioUnitario = selectedOption && selectedOption.value !== ''
        ? (hasClientPrice ? clientPrice : 0)
        : 0;
    
    const total = cantidad * precioUnitario;
    document.getElementById('ventaTotal').value = total.toFixed(2);
    
    // Actualizar resumen
    if (selectedOption && selectedOption.value !== '') {
        const inversion = parseFloat(selectedOption.dataset.inversion || selectedOption.dataset.precio || 0);
        const precioPublico = hasClientPrice ? clientPrice : 0;
        
        const inversionTotal = inversion * cantidad;
        const ingresosTotal = precioPublico * cantidad;
        const gananciaTotal = ingresosTotal - inversionTotal;
        
        document.getElementById('resumenInversionTotal').textContent = `$${inversionTotal.toFixed(2)}`;
        document.getElementById('resumenIngresosTotal').textContent = `$${ingresosTotal.toFixed(2)}`;
        document.getElementById('resumenGananciaTotal').innerHTML = gananciaTotal >= 0
            ? `$${gananciaTotal.toFixed(2)}`
            : `<span class="text-red-400">-$${Math.abs(gananciaTotal).toFixed(2)}</span>`;
    } else {
        document.getElementById('resumenInversionTotal').textContent = '$0.00';
        document.getElementById('resumenIngresosTotal').textContent = '$0.00';
        document.getElementById('resumenGananciaTotal').textContent = '$0.00';
    }
}

async function loadClientsForSale() {
    try {
        const response = await fetch('/api/v1/clients/', {
            headers: {
                Authorization: `Bearer ${storedToken}`
            }
        });

        if (!response.ok) {
            console.log('No hay clientes disponibles');
            return;
        }

        const clients = await response.json();
        const select = document.getElementById('ventaCliente');
        select.innerHTML = '<option value="">Seleccionar cliente...</option>';

        clients.forEach(client => {
            const option = document.createElement('option');
            option.value = client.id;
            option.textContent = `${client.nombre} ${client.apellido}`;
            select.appendChild(option);
        });

    } catch (err) {
        console.error('Error loading clients:', err);
    }
}

async function loadProductsForSale() {
    try {
        const response = await fetch('/api/v1/products/?activo=true', {
            headers: {
                Authorization: `Bearer ${storedToken}`
            }
        });

        if (!response.ok) {
            console.log('No hay productos disponibles');
            return;
        }

        const products = await response.json();
        const select = document.getElementById('ventaProducto');
        select.innerHTML = '<option value="">Seleccionar producto/servicio...</option>';

        products.forEach(product => {
            const option = document.createElement('option');
            option.value = product.nombre;
            option.dataset.productId = product.id;
            option.dataset.hasClientPrice = product.precio_publico !== null && product.precio_publico !== undefined ? 'true' : 'false';
            option.dataset.precioPublico = product.precio_publico !== null && product.precio_publico !== undefined
                ? String(product.precio_publico)
                : '';
            option.dataset.inversion = product.inversion ?? product.precio ?? 0;
            option.dataset.precio = product.precio;
            const tipo = product.tipo === 'producto' ? 'Producto' : 'Servicio';
            const precioClienteText = product.precio_publico != null
                ? `$${product.precio_publico.toFixed(2)}`
                : 'Sin precio cliente';
            option.textContent = `${product.nombre} - ${precioClienteText} (${tipo})`;
            option.disabled = !(product.precio_publico !== null && product.precio_publico !== undefined);
            select.appendChild(option);
        });

        // Actualizar paneles si ya habia un producto seleccionado
        updateProductInfo();

    } catch (err) {
        console.error('Error loading products:', err);
    }
}

async function fetchTopSales() {
    try {
        const response = await fetch('/api/v1/dashboard/top-sales?period=month', {
            headers: {
                Authorization: `Bearer ${storedToken}`
            }
        });

        if (!response.ok) {
            console.log('No hay datos de top ventas disponibles');
            const content = document.getElementById('topVentasContent');
            content.innerHTML = `
                <div class="text-center text-slate-400 py-8">
                    <svg class="w-12 h-12 mx-auto mb-4 opacity-50" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z"></path>
                    </svg>
                    <p>No hay datos de ventas disponibles</p>
                </div>
            `;
            return;
        }

        const data = await response.json();
        const content = document.getElementById('topVentasContent');

        // Crear HTML para las diferentes secciones de top ventas
        let html = '';
        
        // Mostrar métrica destacada del producto más vendido del mes
        if (data.top_productos && data.top_productos.length > 0) {
            const topProduct = data.top_productos[0];
            html += `
                <div class="mb-8 rounded-xl border-2 border-gradient-to-r from-amber-500 to-orange-500 bg-gradient-to-br from-amber-950/40 to-orange-950/40 p-6">
                    <div class="text-center">
                        <p class="text-sm text-amber-300 font-semibold mb-2">⭐ PRODUCTO MÁS VENDIDO DEL MES</p>
                        <h3 class="text-3xl font-bold text-white mb-3">${topProduct.producto}</h3>
                        <div class="grid grid-cols-3 gap-4 mt-4">
                            <div class="bg-slate-900/60 rounded-lg p-3">
                                <p class="text-amber-300 text-lg font-bold">${topProduct.total_cantidad}</p>
                                <p class="text-slate-400 text-xs">Unidades vendidas</p>
                            </div>
                            <div class="bg-slate-900/60 rounded-lg p-3">
                                <p class="text-amber-300 text-lg font-bold">${topProduct.num_ventas}</p>
                                <p class="text-slate-400 text-xs">Transacciones</p>
                            </div>
                            <div class="bg-slate-900/60 rounded-lg p-3">
                                <p class="text-emerald-400 text-lg font-bold">$${topProduct.total_ingresos.toFixed(2)}</p>
                                <p class="text-slate-400 text-xs">Ingresos totales</p>
                            </div>
                        </div>
                    </div>
                </div>
            `;
        }

        // Top ventas por monto
        if (data.top_ventas_monto && data.top_ventas_monto.length > 0) {
            html += `
                <div class="mb-8">
                    <h3 class="text-lg font-semibold text-white mb-4">🏆 Top Ventas por Monto</h3>
                    <div class="space-y-3">
                        ${data.top_ventas_monto.map((venta, index) => `
                            <div class="bg-slate-800/50 rounded-xl p-4 border border-slate-700">
                                <div class="flex justify-between items-center">
                                    <div class="flex items-center gap-3">
                                        <div class="w-8 h-8 bg-gradient-to-br from-yellow-500 to-orange-600 rounded-full flex items-center justify-center text-white font-bold text-sm">
                                            ${index + 1}
                                        </div>
                                        <div>
                                            <h4 class="text-white font-medium">${venta.producto}</h4>
                                            <p class="text-sm text-slate-400">${venta.cliente}</p>
                                        </div>
                                    </div>
                                    <div class="text-right">
                                        <p class="text-xl font-bold text-emerald-400">$${venta.total.toFixed(2)}</p>
                                        <p class="text-xs text-slate-500">${venta.cantidad} unidades</p>
                                    </div>
                                </div>
                            </div>
                        `).join('')}
                    </div>
                </div>
            `;
        }

        // Top productos más vendidos
        if (data.top_productos && data.top_productos.length > 0) {
            html += `
                <div class="mb-8">
                    <h3 class="text-lg font-semibold text-white mb-4">📦 Productos Más Vendidos</h3>
                    <div class="space-y-3">
                        ${data.top_productos.map((producto, index) => `
                            <div class="bg-slate-800/50 rounded-xl p-4 border border-slate-700">
                                <div class="flex justify-between items-center">
                                    <div class="flex items-center gap-3">
                                        <div class="w-8 h-8 bg-gradient-to-br from-blue-500 to-purple-600 rounded-full flex items-center justify-center text-white font-bold text-sm">
                                            ${index + 1}
                                        </div>
                                        <div>
                                            <h4 class="text-white font-medium">${producto.producto}</h4>
                                            <p class="text-sm text-slate-400">${producto.num_ventas} ventas</p>
                                        </div>
                                    </div>
                                    <div class="text-right">
                                        <p class="text-xl font-bold text-blue-400">$${producto.total_ingresos.toFixed(2)}</p>
                                        <p class="text-xs text-slate-500">${producto.total_cantidad} unidades</p>
                                    </div>
                                </div>
                            </div>
                        `).join('')}
                    </div>
                </div>
            `;
        }

        // Top clientes
        if (data.top_clientes && data.top_clientes.length > 0) {
            html += `
                <div class="mb-8">
                    <h3 class="text-lg font-semibold text-white mb-4">👥 Mejores Clientes</h3>
                    <div class="space-y-3">
                        ${data.top_clientes.map((cliente, index) => `
                            <div class="bg-slate-800/50 rounded-xl p-4 border border-slate-700">
                                <div class="flex justify-between items-center">
                                    <div class="flex items-center gap-3">
                                        <div class="w-8 h-8 bg-gradient-to-br from-purple-500 to-pink-600 rounded-full flex items-center justify-center text-white font-bold text-sm">
                                            ${index + 1}
                                        </div>
                                        <div>
                                            <h4 class="text-white font-medium">${cliente.cliente}</h4>
                                            <p class="text-sm text-slate-400">${cliente.num_compras} compras</p>
                                        </div>
                                    </div>
                                    <div class="text-right">
                                        <p class="text-xl font-bold text-purple-400">$${cliente.total_gastado.toFixed(2)}</p>
                                    </div>
                                </div>
                            </div>
                        `).join('')}
                    </div>
                </div>
            `;
        }

        if (html === '') {
            html = `
                <div class="text-center text-slate-400 py-8">
                    <svg class="w-12 h-12 mx-auto mb-4 opacity-50" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z"></path>
                    </svg>
                    <p>No hay datos de ventas disponibles</p>
                </div>
            `;
        }

        content.innerHTML = html;

    } catch (err) {
        console.error('Error fetching top sales:', err);
        const content = document.getElementById('topVentasContent');
        content.innerHTML = `
            <div class="text-center text-red-400 py-8">
                <svg class="w-12 h-12 mx-auto mb-4 opacity-50" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"></path>
                </svg>
                <p>Error al cargar top ventas</p>
            </div>
        `;
    }
}

async function fetchSalesHistory() {
    try {
        const response = await fetch('/api/v1/sales/', {
            headers: {
                Authorization: `Bearer ${storedToken}`
            }
        });

        if (!response.ok) {
            console.log('No hay datos de ventas disponibles');
            const content = document.getElementById('historialVentasContent');
            content.innerHTML = `
                <div class="text-center text-slate-400 py-8">
                    <svg class="w-12 h-12 mx-auto mb-4 opacity-50" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5H7a2 2 0 00-2 2v10a2 2 0 002 2h8a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2"></path>
                    </svg>
                    <p>No hay ventas registradas aún</p>
                </div>
            `;
            return;
        }

        const sales = await response.json();
        const content = document.getElementById('historialVentasContent');

        if (sales.length === 0) {
            content.innerHTML = `
                <div class="text-center text-slate-400 py-8">
                    <svg class="w-12 h-12 mx-auto mb-4 opacity-50" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5H7a2 2 0 00-2 2v10a2 2 0 002 2h8a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2"></path>
                    </svg>
                    <p>No hay ventas registradas aún</p>
                </div>
            `;
            return;
        }

        // Sort sales by date (most recent first)
        sales.sort((a, b) => new Date(b.created_at || 0) - new Date(a.created_at || 0));

        const { visibleItems, paginationHtml } = getPaginatedItems(sales, 'salesHistory');

        content.innerHTML = visibleItems.map(sale => `
            <div class="bg-slate-800/50 rounded-xl p-4 border border-slate-700">
                <div class="flex justify-between items-start mb-3">
                    <div>
                        <h3 class="text-lg font-semibold text-white">${sale.producto}</h3>
                        <p class="text-sm text-slate-400">Cliente: ${sale.cliente ? `${sale.cliente.nombre} ${sale.cliente.apellido}` : 'Cliente no encontrado'}</p>
                    </div>
                    <div class="text-right">
                        <p class="text-xl font-bold text-emerald-400">$${sale.total?.toFixed(2) || '0.00'}</p>
                        <p class="text-xs text-slate-500">${new Date(sale.created_at || Date.now()).toLocaleDateString()}</p>
                    </div>
                </div>
                <div class="grid grid-cols-2 gap-4 text-sm">
                    <div>
                        <span class="text-slate-400">Cantidad:</span>
                        <span class="text-white ml-2">${sale.cantidad}</span>
                    </div>
                    <div>
                        <span class="text-slate-400">Precio unitario:</span>
                        <span class="text-white ml-2">$${sale.precio_unitario?.toFixed(2) || '0.00'}</span>
                    </div>
                </div>
                ${sale.notas ? `<div class="mt-3 pt-3 border-t border-slate-700">
                    <p class="text-sm text-slate-400">Notas: ${sale.notas}</p>
                </div>` : ''}
            </div>
        `).join('') + paginationHtml;

    } catch (err) {
        console.error('Error fetching sales history:', err);
        const content = document.getElementById('historialVentasContent');
        content.innerHTML = `
            <div class="text-center text-red-400 py-8">
                <svg class="w-12 h-12 mx-auto mb-4 opacity-50" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"></path>
                </svg>
                <p>Error al cargar el historial de ventas</p>
            </div>
        `;
    }
}

async function fetchClientsList() {
    try {
        const response = await fetch('/api/v1/clients/', {
            headers: {
                Authorization: `Bearer ${storedToken}`
            }
        });

        if (!response.ok) {
            console.log('No hay datos de clientes disponibles');
            const content = document.getElementById('verClientesContent');
            content.innerHTML = `
                <div class="text-center text-slate-400 py-8">
                    <svg class="w-12 h-12 mx-auto mb-4 opacity-50" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0zm6 3a2 2 0 11-4 0 2 2 0 014 0zM7 10a2 2 0 11-4 0 2 2 0 014 0z"></path>
                    </svg>
                    <p>No hay clientes registrados aún</p>
                </div>
            `;
            return;
        }

        const clients = await response.json();
        const content = document.getElementById('verClientesContent');

        if (clients.length === 0) {
            content.innerHTML = `
                <div class="text-center text-slate-400 py-8">
                    <svg class="w-12 h-12 mx-auto mb-4 opacity-50" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0zm6 3a2 2 0 11-4 0 2 2 0 014 0zM7 10a2 2 0 11-4 0 2 2 0 014 0z"></path>
                    </svg>
                    <p>No hay clientes registrados aún</p>
                </div>
            `;
            return;
        }

        // Sort clients by name
        clients.sort((a, b) => `${a.nombre} ${a.apellido}`.localeCompare(`${b.nombre} ${b.apellido}`));
        
        // Filter by search term
        let filteredClients = clients;
        if (clientSearchTerm) {
            const search = clientSearchTerm.toLowerCase();
            filteredClients = clients.filter(client => 
                `${client.nombre} ${client.apellido}`.toLowerCase().includes(search) ||
                client.email.toLowerCase().includes(search) ||
                (client.telefono && client.telefono.includes(search))
            );
        }
        
        // Reset to page 1 when search changes
        paginationState.clients = 1;
        
        const { visibleItems, paginationHtml } = getPaginatedItems(filteredClients, 'clients');
        
        const searchBox = `
            <div class="mb-4">
                <div class="relative">
                    <input type="text" id="clientSearchInput" placeholder="Buscar por nombre, email o teléfono..." 
                           class="w-full px-4 py-3 rounded-xl border border-slate-700 bg-slate-800 text-white placeholder-slate-500 focus:border-blue-500 focus:outline-none transition"
                           value="${clientSearchTerm}">
                    <svg class="w-5 h-5 absolute right-3 top-3.5 text-slate-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z"></path>
                    </svg>
                </div>
                ${filteredClients.length !== clients.length ? `
                    <p class="text-sm text-slate-400 mt-2">Mostrando ${filteredClients.length} de ${clients.length} clientes</p>
                ` : ''}
            </div>
        `;

        content.innerHTML = searchBox + (filteredClients.length === 0 && clientSearchTerm ? `
            <div class="text-center text-slate-400 py-8">
                <svg class="w-12 h-12 mx-auto mb-4 opacity-50" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"></path>
                </svg>
                <p>No se encontraron clientes que coincidan con tu búsqueda</p>
            </div>
        ` : visibleItems.map(client => `
            <div class="bg-slate-800/50 rounded-xl p-4 border border-slate-700">
                <div class="flex justify-between items-start mb-3">
                    <div>
                        <h3 class="text-lg font-semibold text-white">${client.nombre} ${client.apellido}</h3>
                        <p class="text-sm text-slate-400">${client.email}</p>
                    </div>
                    <div class="text-right">
                        <p class="text-xs text-slate-500">ID: ${client.id}</p>
                    </div>
                </div>
                <div class="grid grid-cols-1 gap-2 text-sm">
                    ${client.telefono ? `<div>
                        <span class="text-slate-400">Teléfono:</span>
                        <span class="text-white ml-2">${client.telefono}</span>
                    </div>` : ''}
                </div>
                <div class="mt-3 pt-3 border-t border-slate-700 flex justify-between items-center">
                    <p class="text-xs text-slate-500">Registrado: ${new Date(client.created_at || Date.now()).toLocaleDateString()}</p>
                    <button onclick="confirmDeleteClient(${client.id})" class="px-3 py-1 bg-red-600/30 hover:bg-red-600/50 text-red-400 text-xs rounded-lg transition border border-red-500/50">
                        Eliminar
                    </button>
                </div>
            </div>
        `).join('') + paginationHtml);
        
        // Add search event listener
        const searchInput = document.getElementById('clientSearchInput');
        if (searchInput) {
            searchInput.addEventListener('input', (e) => {
                clientSearchTerm = e.target.value;
                fetchClientsList();
            });
        }

    } catch (err) {
        console.error('Error fetching clients list:', err);
        const content = document.getElementById('verClientesContent');
        content.innerHTML = `
            <div class="text-center text-red-400 py-8">
                <svg class="w-12 h-12 mx-auto mb-4 opacity-50" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"></path>
                </svg>
                <p>Error al cargar la lista de clientes</p>
            </div>
        `;
    }
}

// Función para cargar productos
async function loadProducts(tipo = null, activo = null) {
    try {
        let url = '/api/v1/products/';
        const params = new URLSearchParams();

        if (tipo) params.append('tipo', tipo);
        if (activo !== null) params.append('activo', activo.toString());

        if (params.toString()) {
            url += '?' + params.toString();
        }

        const response = await fetch(url, {
            headers: {
                Authorization: `Bearer ${storedToken}`
            }
        });

        if (!response.ok) {
            console.log('No hay productos disponibles');
            const content = document.getElementById('productosContent');
            content.innerHTML = `
                <div class="text-center text-slate-400 py-8">
                    <svg class="w-12 h-12 mx-auto mb-4 opacity-50" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M20 7l-8-4-8 4m16 0l-8 4m8-4v10l-8 4m0-10L4 7m8 4v10M4 7v10l8 4"></path>
                    </svg>
                    <p>No hay productos registrados aún</p>
                </div>
            `;
            return;
        }

        const products = await response.json();
        const content = document.getElementById('productosContent');

        if (products.length === 0) {
            content.innerHTML = `
                <div class="text-center text-slate-400 py-8">
                    <svg class="w-12 h-12 mx-auto mb-4 opacity-50" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M20 7l-8-4-8 4m16 0l-8 4m8-4v10l-8 4m0-10L4 7m8 4v10M4 7v10l8 4"></path>
                    </svg>
                    <p>No hay productos registrados aún</p>
                </div>
            `;
            return;
        }

        // Ordenar productos por nombre
        products.sort((a, b) => a.nombre.localeCompare(b.nombre));

        content.innerHTML = products.map(product => `
            <div class="bg-slate-800/50 rounded-xl p-4 border border-slate-700">
                <div class="flex justify-between items-start mb-3">
                    <div class="flex-1">
                        <div class="flex items-center gap-2 mb-1">
                            <h3 class="text-lg font-semibold text-white">${product.nombre}</h3>
                            <span class="px-2 py-1 text-xs rounded-full ${
                                product.tipo === 'producto'
                                    ? 'bg-blue-500/20 text-blue-400'
                                    : 'bg-purple-500/20 text-purple-400'
                            }">
                                ${product.tipo === 'producto' ? 'Producto' : 'Servicio'}
                            </span>
                            <span class="px-2 py-1 text-xs rounded-full ${
                                product.activo
                                    ? 'bg-emerald-500/20 text-emerald-400'
                                    : 'bg-red-500/20 text-red-400'
                            }">
                                ${product.activo ? 'Activo' : 'Inactivo'}
                            </span>
                        </div>
                        ${product.descripcion ? `<p class="text-sm text-slate-400 mb-2">${product.descripcion}</p>` : ''}
                    </div>
                    <div class="text-right ml-4">
                        <div class="space-y-1">
                            <p class="text-sm text-slate-400">Inversion: <span class="text-white font-medium">$${(product.inversion ?? product.precio ?? 0).toFixed(2)}</span></p>
                            <p class="text-sm text-slate-400">Precio cliente: <span class="text-emerald-400 font-medium">${product.precio_publico != null ? `$${product.precio_publico.toFixed(2)}` : 'No definido'}</span></p>
                        </div>
                        <div class="flex gap-2 mt-2">
                            <button onclick="editProduct(${product.id})"
                                    class="px-3 py-1 bg-blue-600 hover:bg-blue-500 text-white text-xs rounded-lg transition">
                                Editar
                            </button>
                            <button onclick="toggleProductStatus(${product.id}, ${!product.activo})"
                                    class="px-3 py-1 ${product.activo ? 'bg-red-600 hover:bg-red-500' : 'bg-emerald-600 hover:bg-emerald-500'} text-white text-xs rounded-lg transition">
                                ${product.activo ? 'Desactivar' : 'Activar'}
                            </button>
                            <button onclick="confirmDeleteProduct(${product.id})"
                                    class="px-3 py-1 bg-red-600 hover:bg-red-500 text-white text-xs rounded-lg transition">
                                Eliminar
                            </button>
                        </div>
                    </div>
                </div>
                <div class="text-xs text-slate-500">
                    ID: ${product.id} • Creado: ${new Date(product.created_at).toLocaleDateString()}
                </div>
            </div>
        `).join('');

    } catch (err) {
        console.error('Error loading products:', err);
        const content = document.getElementById('productosContent');
        content.innerHTML = `
            <div class="text-center text-red-400 py-8">
                <svg class="w-12 h-12 mx-auto mb-4 opacity-50" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"></path>
                </svg>
                <p>Error al cargar productos</p>
            </div>
        `;
    }
}

// Función para editar producto
async function editProduct(productId) {
    try {
        const response = await fetch(`/api/v1/products/${productId}`, {
            headers: {
                Authorization: `Bearer ${storedToken}`
            }
        });

        if (!response.ok) {
            throw new Error('Producto no encontrado');
        }

        const product = await response.json();

        // Llenar el formulario con los datos del producto
        document.getElementById('productoNombre').value = product.nombre;
        document.getElementById('productoTipo').value = product.tipo;
        document.getElementById('productoInversion').value = product.inversion ?? product.precio ?? '';
        document.getElementById('productoPrecioPublico').value = product.precio_publico || '';
        document.getElementById('productoDescripcion').value = product.descripcion || '';

        // Cambiar el botón de submit
        const submitBtn = document.getElementById('productoSubmitBtn');
        submitBtn.textContent = 'Actualizar Producto';
        submitBtn.dataset.editingId = productId;
        submitBtn.dataset.currentActive = String(product.activo);

        // Scroll al formulario
        document.getElementById('productoForm').scrollIntoView({ behavior: 'smooth' });

    } catch (err) {
        console.error('Error loading product for edit:', err);
        alert('Error al cargar el producto para editar');
    }
}

// Función para cambiar estado del producto
async function toggleProductStatus(productId, newStatus) {
    try {
        // Primero obtener el producto actual
        const response = await fetch(`/api/v1/products/${productId}`, {
            headers: {
                Authorization: `Bearer ${storedToken}`
            }
        });

        if (!response.ok) {
            throw new Error('Producto no encontrado');
        }

        const product = await response.json();

        // Actualizar el producto con el nuevo estado
        const updateData = {
            nombre: product.nombre,
            descripcion: product.descripcion,
            precio: product.precio,
            precio_publico: product.precio_publico,
            inversion: product.inversion,
            tipo: product.tipo,
            activo: newStatus
        };

        const updateResponse = await fetch(`/api/v1/products/${productId}`, {
            method: 'PUT',
            headers: {
                'Content-Type': 'application/json',
                Authorization: `Bearer ${storedToken}`
            },
            body: JSON.stringify(updateData)
        });

        if (updateResponse.ok) {
            // Recargar la lista de productos
            await loadProducts();
            alert(`Producto ${newStatus ? 'activado' : 'desactivado'} exitosamente`);
        } else {
            throw new Error('Error al actualizar el estado del producto');
        }

    } catch (err) {
        console.error('Error toggling product status:', err);
        alert('Error al cambiar el estado del producto');
    }
}

async function confirmDeleteProduct(productId) {
    const confirmed = confirm('¿Estás seguro de que quieres eliminar este producto? Esta acción no se puede deshacer.');
    if (!confirmed) {
        return;
    }

    try {
        const response = await fetch(`/api/v1/products/${productId}`, {
            method: 'DELETE',
            headers: {
                Authorization: `Bearer ${storedToken}`
            }
        });

        if (!response.ok) {
            const errorData = await response.json().catch(() => null);
            throw new Error(errorData?.detail || 'Error al eliminar producto');
        }

        alert('Producto eliminado exitosamente');
        await loadProducts();
    } catch (err) {
        console.error('Error deleting product:', err);
        alert(err.message || 'No se pudo eliminar el producto');
    }
}

// Form handlers
let clienteForm, ventaForm;

function initializeForms() {
    // Remover listeners previos clonando los elementos
    clienteForm = document.getElementById('clienteForm');
    ventaForm = document.getElementById('ventaForm');
    productoForm = document.getElementById('productoForm');

    if (clienteForm) {
        // Remover listeners antiguos
        const newClienteForm = clienteForm.cloneNode(true);
        clienteForm.parentNode.replaceChild(newClienteForm, clienteForm);
        clienteForm = newClienteForm;

        clienteForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            console.log('Cliente form submitted');

            const submitBtn = document.getElementById('clienteSubmitBtn');
            const messageDiv = document.getElementById('clienteMessage');

            if (!submitBtn || !messageDiv) {
                console.error('Missing form elements');
                return;
            }

            submitBtn.disabled = true;
            submitBtn.textContent = 'Registrando...';
            messageDiv.textContent = '';

            const formData = {
                nombre: document.getElementById('clienteNombre')?.value,
                apellido: document.getElementById('clienteApellido')?.value,
                email: document.getElementById('clienteEmail')?.value,
                telefono: document.getElementById('clienteTelefono')?.value
            };

            console.log('Sending client data:', formData);

            try {
                const response = await fetch('/api/v1/clients/', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        Authorization: `Bearer ${storedToken}`
                    },
                    body: JSON.stringify(formData)
                });

                console.log('Client response:', response.status);

                if (response.ok) {
                    messageDiv.className = 'text-sm text-emerald-400';
                    messageDiv.textContent = 'Cliente registrado exitosamente';
                    clienteForm.reset();
                    // Reload clients count
                    fetchClients();
                } else {
                    const error = await response.json();
                    console.error('Client error:', error);
                    messageDiv.className = 'text-sm text-red-400';
                    messageDiv.textContent = error.detail || 'Error al registrar cliente';
                }
            } catch (err) {
                console.error('Client fetch error:', err);
                messageDiv.className = 'text-sm text-red-400';
                messageDiv.textContent = 'Error de conexión';
            } finally {
                submitBtn.disabled = false;
                submitBtn.textContent = 'Registrar Cliente';
            }
        });
    }

    if (ventaForm) {
        // Remover listeners antiguos
        const newVentaForm = ventaForm.cloneNode(true);
        ventaForm.parentNode.replaceChild(newVentaForm, ventaForm);
        ventaForm = newVentaForm;

        // Agregar listeners para actualizar totales
        const cantidadInput = document.getElementById('ventaCantidad');
        const productoSelect = document.getElementById('ventaProducto');

        if (productoSelect) productoSelect.addEventListener('change', updateProductInfo);
        if (cantidadInput) cantidadInput.addEventListener('change', updateSaleTotal);
        if (cantidadInput) cantidadInput.addEventListener('input', updateSaleTotal);

        // Estado inicial de paneles
        updateProductInfo();

        ventaForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            console.log('Venta form submitted');

            const submitBtn = document.getElementById('ventaSubmitBtn');
            const messageDiv = document.getElementById('ventaMessage');
            const resultDiv = document.getElementById('ventaResultado');

            if (!submitBtn || !messageDiv || !resultDiv) {
                console.error('Missing sale form elements');
                return;
            }

            submitBtn.disabled = true;
            submitBtn.textContent = 'Registrando...';
            messageDiv.textContent = '';
            resultDiv.classList.add('hidden');

            // Obtener producto_id del select
            const select = document.getElementById('ventaProducto');
            const selectedOption = select.options[select.selectedIndex];
            const producto_id = selectedOption?.dataset.productId ? parseInt(selectedOption.dataset.productId) : null;

            const formData = {
                cliente_id: parseInt(document.getElementById('ventaCliente')?.value),
                producto_id: producto_id,
                producto: document.getElementById('ventaProducto')?.value,
                cantidad: parseInt(document.getElementById('ventaCantidad')?.value),
                precio_unitario: selectedOption?.dataset.precioPublico ? parseFloat(selectedOption.dataset.precioPublico) : 0,
                total: parseFloat(document.getElementById('ventaTotal')?.value),
                notas: document.getElementById('ventaNotas')?.value
            };

            const clientPrice = getSelectedClientPrice(selectedOption);
            if (clientPrice === null) {
                messageDiv.className = 'text-sm text-red-400';
                messageDiv.textContent = 'Este producto no tiene precio al cliente. Editalo antes de vender.';
                submitBtn.disabled = false;
                submitBtn.textContent = 'Registrar Venta';
                return;
            }

            formData.precio_unitario = clientPrice;
            formData.total = (formData.cantidad * clientPrice);

            console.log('Sending sale data:', formData);

            try {
                const response = await fetch('/api/v1/sales/', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        Authorization: `Bearer ${storedToken}`
                    },
                    body: JSON.stringify(formData)
                });

                console.log('Sale response:', response.status);

                if (response.ok) {
                    const saleData = await response.json();
                    messageDiv.className = 'text-sm text-emerald-400';
                    messageDiv.textContent = 'Venta registrada exitosamente';
                    
                    // Mostrar link de WhatsApp si está disponible
                    if (saleData.whatsapp_link) {
                        document.getElementById('ventaWhatsAppLink').href = saleData.whatsapp_link;
                        resultDiv.classList.remove('hidden');
                    }
                    
                    ventaForm.reset();
                    document.getElementById('ventaTotal').value = '';
                    updateProductInfo(); // Resetear información
                    
                    // Reload finance data
                    fetchFinance();
                } else {
                    const error = await response.json();
                    console.error('Sale error:', error);
                    messageDiv.className = 'text-sm text-red-400';
                    messageDiv.textContent = error.detail || 'Error al registrar venta';
                }
            } catch (err) {
                console.error('Sale fetch error:', err);
                messageDiv.className = 'text-sm text-red-400';
                messageDiv.textContent = 'Error de conexión';
            } finally {
                submitBtn.disabled = false;
                submitBtn.textContent = 'Registrar Venta';
            }
        });
    }

    if (productoForm) {
        // Remover listeners antiguos
        const newProductoForm = productoForm.cloneNode(true);
        productoForm.parentNode.replaceChild(newProductoForm, productoForm);
        productoForm = newProductoForm;

        productoForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            console.log('Producto form submitted');

            const submitBtn = document.getElementById('productoSubmitBtn');
            const messageDiv = document.getElementById('productoMessage');
            const isEditing = submitBtn.dataset.editingId;

            if (!submitBtn || !messageDiv) {
                console.error('Missing product form elements');
                return;
            }

            submitBtn.disabled = true;
            submitBtn.textContent = isEditing ? 'Actualizando...' : 'Registrando...';
            messageDiv.textContent = '';

            let formData;
            try {
                const inversionValue = parseRequiredNumberInput('productoInversion', 'Inversion');
                const precioClienteValue = parseRequiredNumberInput('productoPrecioPublico', 'Precio al cliente');

                formData = {
                    nombre: document.getElementById('productoNombre')?.value,
                    descripcion: document.getElementById('productoDescripcion')?.value,
                    precio: inversionValue,
                    precio_publico: precioClienteValue,
                    inversion: inversionValue,
                    tipo: document.getElementById('productoTipo')?.value,
                    activo: isEditing ? submitBtn.dataset.currentActive !== 'false' : true
                };
            } catch (parseError) {
                messageDiv.className = 'text-sm text-red-400';
                messageDiv.textContent = parseError.message || 'Valores de producto invalidos';
                submitBtn.disabled = false;
                submitBtn.textContent = isEditing ? 'Actualizar Producto' : 'Registrar Producto';
                return;
            }

            console.log('Sending product data:', formData);

            try {
                const url = isEditing ? `/api/v1/products/${isEditing}` : '/api/v1/products/';
                const method = isEditing ? 'PUT' : 'POST';

                const response = await fetch(url, {
                    method: method,
                    headers: {
                        'Content-Type': 'application/json',
                        Authorization: `Bearer ${storedToken}`
                    },
                    body: JSON.stringify(formData)
                });

                console.log('Product response:', response.status);

                if (response.ok) {
                    messageDiv.className = 'text-sm text-emerald-400';
                    messageDiv.textContent = `Producto ${isEditing ? 'actualizado' : 'registrado'} exitosamente`;
                    productoForm.reset();

                    // Reset button state
                    submitBtn.textContent = 'Registrar Producto';
                    delete submitBtn.dataset.editingId;
                    delete submitBtn.dataset.currentActive;

                    // Reload products list
                    await loadProducts();
                } else {
                    const error = await response.json();
                    console.error('Product error:', error);
                    messageDiv.className = 'text-sm text-red-400';
                    messageDiv.textContent = error.detail || `Error al ${isEditing ? 'actualizar' : 'registrar'} producto`;
                }
            } catch (err) {
                console.error('Product fetch error:', err);
                messageDiv.className = 'text-sm text-red-400';
                messageDiv.textContent = 'Error de conexión';
            } finally {
                submitBtn.disabled = false;
                submitBtn.textContent = submitBtn.dataset.editingId ? 'Actualizar Producto' : 'Registrar Producto';
            }
        });
    }

    // Product filter handlers
    const filterAllBtn = document.getElementById('filterAllBtn');
    const filterProductosBtn = document.getElementById('filterProductosBtn');
    const filterServiciosBtn = document.getElementById('filterServiciosBtn');
    const filterActivosBtn = document.getElementById('filterActivosBtn');
    const filterInactivosBtn = document.getElementById('filterInactivosBtn');

    if (filterAllBtn) {
        filterAllBtn.addEventListener('click', () => {
            loadProducts();
            updateFilterButtons('all');
        });
    }

    if (filterProductosBtn) {
        filterProductosBtn.addEventListener('click', () => {
            loadProducts('producto');
            updateFilterButtons('productos');
        });
    }

    if (filterServiciosBtn) {
        filterServiciosBtn.addEventListener('click', () => {
            loadProducts('servicio');
            updateFilterButtons('servicios');
        });
    }

    if (filterActivosBtn) {
        filterActivosBtn.addEventListener('click', () => {
            loadProducts(null, true);
            updateFilterButtons('activos');
        });
    }

    if (filterInactivosBtn) {
        filterInactivosBtn.addEventListener('click', () => {
            loadProducts(null, false);
            updateFilterButtons('inactivos');
        });
    }
}

function updateFilterButtons(activeFilter) {
    const buttons = [
        { id: 'filterAllBtn', filter: 'all' },
        { id: 'filterProductosBtn', filter: 'productos' },
        { id: 'filterServiciosBtn', filter: 'servicios' },
        { id: 'filterActivosBtn', filter: 'activos' },
        { id: 'filterInactivosBtn', filter: 'inactivos' }
    ];

    buttons.forEach(({ id, filter }) => {
        const button = document.getElementById(id);
        if (button) {
            if (filter === activeFilter) {
                button.className = 'px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-500 transition';
            } else {
                button.className = 'px-4 py-2 bg-slate-700 text-slate-300 rounded-lg hover:bg-slate-600 transition';
            }
        }
    });
}

async function confirmDeleteClient(clientId) {
    const confirmed = confirm('¿Estás seguro de que quieres eliminar este cliente? Esta acción no se puede deshacer.');
    if (!confirmed) {
        return;
    }

    try {
        const response = await fetch(`/api/v1/clients/${clientId}`, {
            method: 'DELETE',
            headers: {
                Authorization: `Bearer ${storedToken}`
            }
        });

        if (!response.ok) {
            const errorData = await response.json().catch(() => null);
            throw new Error(errorData?.detail || 'Error al eliminar cliente');
        }

        alert('Cliente eliminado exitosamente');
        await fetchClientsList();
    } catch (err) {
        console.error('Error deleting client:', err);
        alert(err.message || 'No se pudo eliminar el cliente');
    }
}

async function logout(redirectToLoginPage = manualLogoutRequested) {
    try {
        await fetch('/api/v1/users/logout', {
            method: 'POST',
            credentials: 'same-origin',
            headers: storedToken ? {
                Authorization: `Bearer ${storedToken}`
            } : {}
        });
    } catch (err) {
        console.error('Error clearing auth cookie:', err);
    }

    if (sessionCheckTimer) {
        clearInterval(sessionCheckTimer);
        sessionCheckTimer = null;
    }

    clearStoredSession();

    if (redirectToLoginPage) {
        redirectToLogin();
    }
}

async function fetchActiveSessions() {
    try {
        const response = await fetch('/api/v1/sessions/mine', {
            headers: {
                Authorization: `Bearer ${storedToken}`
            }
        });

        const sessionsContainer = document.getElementById('activeSessions');
        if (!sessionsContainer) return;

        if (response.status === 401) {
            await forceSessionLogout('La sesion fue revocada o expiro.');
            return;
        }

        if (!response.ok) {
            sessionsContainer.innerHTML = `
                <div class="text-center text-red-400 py-8">
                    <p>Error al cargar sesiones activas</p>
                </div>
            `;
            return;
        }

        const sessions = await response.json();

        if (!sessions.length) {
            sessionsContainer.innerHTML = `
                <div class="text-center text-slate-400 py-8">
                    <p>No hay sesiones activas</p>
                </div>
            `;
            return;
        }

        const { visibleItems, paginationHtml } = getPaginatedItems(sessions, 'activeSessions');

        sessionsContainer.innerHTML = visibleItems.map(session => `
            <div class="flex flex-col gap-4 rounded-lg border border-slate-700 bg-slate-800/80 p-4 md:flex-row md:items-center md:justify-between">
                <div class="space-y-2">
                    <div class="flex items-center gap-3">
                        <span class="text-sm font-semibold text-white">${session.is_current ? 'Esta sesion' : 'Sesion activa'}</span>
                        <span class="rounded-full px-3 py-1 text-xs ${session.is_current ? 'bg-emerald-500/20 text-emerald-300' : 'bg-amber-500/20 text-amber-300'}">${session.is_current ? 'Actual' : 'Remota'}</span>
                    </div>
                    <p class="text-sm text-slate-300">IP: ${session.ip || 'N/A'}</p>
                    <p class="text-sm text-slate-400 break-all">${session.user_agent || 'Sin user-agent'}</p>
                    <p class="text-xs text-slate-500">Inicio: ${session.created_at ? new Date(session.created_at).toLocaleString() : 'N/A'} | Expira: ${session.expires_at ? new Date(session.expires_at).toLocaleString() : 'N/A'}</p>
                </div>
                <div>
                    <button class="rounded-xl border border-red-500/40 bg-red-500/10 px-4 py-2 text-sm font-semibold text-red-300 transition hover:bg-red-500/20" data-revoke-session="${session.session_id}" data-current-session="${session.is_current}">
                        ${session.is_current ? 'Cerrar esta sesion' : 'Cerrar sesion'}
                    </button>
                </div>
            </div>
        `).join('') + paginationHtml;
    } catch (err) {
        console.error('Error fetching active sessions:', err);
    }
}

async function revokeDashboardSession(sessionId, isCurrentSession) {
    const confirmed = window.confirm(isCurrentSession ? 'Vas a cerrar tu sesion actual. Continuar?' : 'Cerrar esta sesion activa?');
    if (!confirmed) {
        return;
    }

    try {
        const response = await fetch(`/api/v1/sessions/${sessionId}`, {
            method: 'DELETE',
            headers: {
                Authorization: `Bearer ${storedToken}`
            }
        });

        if (response.status === 401) {
            await forceSessionLogout('La sesion fue revocada o expiro.');
            return;
        }

        const data = await response.json().catch(() => ({}));
        if (!response.ok) {
            throw new Error(data.detail || 'No se pudo cerrar la sesion');
        }

        if (data.was_current || isCurrentSession) {
            await forceSessionLogout('La sesion actual fue cerrada.');
            return;
        }

        await Promise.all([fetchActiveSessions(), fetchSecurityLogs()]);
    } catch (err) {
        console.error('Error revoking session:', err);
        alert(err.message || 'No se pudo cerrar la sesion');
    }
}

async function fetchSecurityLogs() {
    try {
        const page = superadminState.securityLogs?.page || 1;
        const pageSize = 10;
        const response = await fetch(`/api/v1/admin/security-logs?page=${page}&page_size=${pageSize}`, {
            headers: {
                Authorization: `Bearer ${storedToken}`
            }
        });

        if (!response.ok) {
            console.log('No hay logs de seguridad disponibles');
            return;
        }

        const data = await response.json();
        const logsContainer = document.getElementById('securityLogs');

        if (!logsContainer) return;

        if (!data.items || data.items.length === 0) {
            logsContainer.innerHTML = `
                <div class="text-center text-slate-400 py-8">
                    <svg class="w-12 h-12 mx-auto mb-4 opacity-50" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z"></path>
                    </svg>
                    <p>No hay logs de seguridad disponibles</p>
                </div>
            `;
            return;
        }

        logsContainer.innerHTML = data.items.map(log => `
            <div class="flex items-start gap-4 p-4 rounded-lg bg-slate-800 border border-slate-700">
                <div class="flex-shrink-0">
                    <div class="w-10 h-10 bg-red-600 rounded-full flex items-center justify-center">
                        <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-2.5L13.732 4c-.77-.833-1.964-.833-2.732 0L3.732 16.5c-.77.833.192 2.5 1.732 2.5z"></path>
                        </svg>
                    </div>
                </div>
                <div class="flex-1">
                    <div class="flex items-center justify-between">
                        <h4 class="text-white font-medium">${log.event_type}</h4>
                        <span class="text-slate-400 text-sm">${new Date(log.timestamp).toLocaleString()}</span>
                    </div>
                    <p class="text-slate-300 text-sm mt-1">${log.description}</p>
                    <div class="flex items-center gap-4 mt-2 text-xs text-slate-400">
                        <span>Usuario: ${log.user_id}</span>
                        <span>IP: ${log.ip_address || 'N/A'}</span>
                    </div>
                </div>
            </div>
        `).join('');
        
        // Agregar paginación
        const paginationHtml = `
            <div class="mt-4 flex flex-col gap-3 rounded-xl border border-slate-700 bg-slate-800/70 p-3 sm:flex-row sm:items-center sm:justify-between">
                <p class="text-xs text-slate-400">Mostrando ${data.items.length} de ${data.total}</p>
                <div class="flex items-center gap-2">
                    <button type="button" class="rounded-lg border border-slate-600 px-3 py-1.5 text-xs font-semibold text-slate-200 transition hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-40"
                        onclick="changeSecurityLogsPage(-1)" ${data.page === 1 ? 'disabled' : ''}>
                        Anterior
                    </button>
                    <span class="text-xs text-slate-300">${data.page}/${data.total_pages}</span>
                    <button type="button" class="rounded-lg border border-slate-600 px-3 py-1.5 text-xs font-semibold text-slate-200 transition hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-40"
                        onclick="changeSecurityLogsPage(1)" ${data.page === data.total_pages ? 'disabled' : ''}>
                        Siguiente
                    </button>
                </div>
            </div>
        `;
        logsContainer.innerHTML += paginationHtml;
    } catch (err) {
        console.error('Error fetching security logs:', err);
        const logsContainer = document.getElementById('securityLogs');
        if (logsContainer) {
            logsContainer.innerHTML = `
                <div class="text-center text-red-400 py-8">
                    <p>Error al cargar logs de seguridad</p>
                </div>
            `;
        }
    }
}

// Logout handler
if (logoutBtn) {
    logoutBtn.addEventListener('click', () => {
        manualLogoutRequested = true;
        logout();
    });
}

document.addEventListener('click', (event) => {
    const paginationButton = event.target.closest('[data-page-target]');
    if (paginationButton) {
        const target = paginationButton.getAttribute('data-page-target');
        const action = paginationButton.getAttribute('data-page-action');
        const currentPage = paginationState[target] || 1;

        if (action === 'prev') {
            paginationState[target] = Math.max(1, currentPage - 1);
        } else if (action === 'next') {
            paginationState[target] = currentPage + 1;
        }

        refreshPaginatedSection(target);
        return;
    }

    const button = event.target.closest('[data-revoke-session]');
    if (button) {
        revokeDashboardSession(
            button.getAttribute('data-revoke-session'),
            button.getAttribute('data-current-session') === 'true'
        );
        return;
    }

    const adminButton = event.target.closest('[data-admin-action]');
    if (adminButton) {
        const action = adminButton.getAttribute('data-admin-action');
        const userId = Number(adminButton.getAttribute('data-admin-userid'));
        const paymentId = Number(adminButton.getAttribute('data-admin-paymentid'));
        const storeOrderId = Number(adminButton.getAttribute('data-admin-storeorderid'));
        const username = adminButton.getAttribute('data-admin-username') || '';

        (async () => {
            try {
                if (action === 'toggle-active') {
                    const currentValue = adminButton.getAttribute('data-admin-active') === 'true';
                    await adminUpdateUser(userId, { active: !currentValue });
                } else if (action === 'toggle-banned') {
                    const currentValue = adminButton.getAttribute('data-admin-banned') === 'true';
                    let patchData = { banned: !currentValue };
                    if (!currentValue) {
                        const reason = prompt('Motivo del baneo:') || '';
                        patchData = { ...patchData, ban_reason: reason };
                    }
                    await adminUpdateUser(userId, patchData);
                } else if (action === 'set-superadmin') {
                    const currentValue = adminButton.getAttribute('data-admin-superadmin') === 'true';
                    await adminUpdateUser(userId, { is_super_admin: !currentValue });
                } else if (action === 'set-plan') {
                    const membershipLevel = prompt('Nuevo plan (semanal|quincenal|mensual|suprema|admin):');
                    if (!membershipLevel) return;
                    const expiresAtRaw = prompt('Fecha vencimiento (YYYY-MM-DD) o vacio:');
                    const patchData = { membership_level: membershipLevel.trim() };
                    if (expiresAtRaw && expiresAtRaw.trim()) {
                        patchData.membership_expires_at = `${expiresAtRaw.trim()}T23:59:59`;
                    }
                    await adminUpdateUser(userId, patchData);
                } else if (action === 'view-user') {
                    const detail = await adminFetchUserDetail(userId);
                    renderSuperadminUserDetail(detail);
                    return;
                } else if (action === 'reset-password') {
                    const newPassword = prompt('Nueva contraseña para el usuario:');
                    if (!newPassword) return;
                    const reason = prompt('Motivo del cambio (opcional):') || '';
                    await adminResetPassword(userId, newPassword, reason);
                } else if (action === 'delete-user') {
                    const targetUsername = username || `ID ${userId}`;
                    if (!confirm(`¿Eliminar usuario ${targetUsername}? Esta acción es irreversible.`)) return;
                    await deleteUserAsAdmin(userId, targetUsername);
                    return;
                } else if (action === 'mark-referral-paid') {
                    if (!confirm('¿Marcar como pagadas todas las ganancias de referido pendientes de este usuario?')) return;
                    const result = await adminMarkReferralPaid(userId);
                    alert(`Marcado exitoso: ${result.updated || 0} registros, monto $${Number(result.amount || 0).toFixed(2)}`);
                    const detail = await adminFetchUserDetail(userId);
                    renderSuperadminUserDetail(detail);
                    await fetchSuperadminUsers();
                    await fetchReferralStats();
                    return;
                } else if (action === 'delete-payment') {
                    if (!confirm(`¿Eliminar pago #${paymentId}?`)) return;
                    await adminDeletePayment(paymentId);
                } else if (action === 'mark-store-payout-paid') {
                    if (!confirm(`¿Marcar pedido #${storeOrderId} como pagado al usuario?`)) return;
                    await adminMarkStorePayout(storeOrderId, 'paid');
                } else if (action === 'mark-store-payout-pending') {
                    if (!confirm(`¿Volver pedido #${storeOrderId} a pendiente de pago al usuario?`)) return;
                    await adminMarkStorePayout(storeOrderId, 'pending');
                }

                await loadSuperadminData();
            } catch (err) {
                console.error(err);
                alert(err.message || 'Error de administración');
            }
        })();
        return;
    }

    const adminPaginationButton = event.target.closest('[data-admin-page-target]');
    if (!adminPaginationButton) {
        return;
    }

    const target = adminPaginationButton.getAttribute('data-admin-page-target');
    const action = adminPaginationButton.getAttribute('data-admin-page-action');

    if (target === 'users') {
        if (action === 'prev') superadminState.users.page = Math.max(1, superadminState.users.page - 1);
        if (action === 'next') superadminState.users.page += 1;
        fetchSuperadminUsers();
    }

    if (target === 'payments') {
        if (action === 'prev') superadminState.payments.page = Math.max(1, superadminState.payments.page - 1);
        if (action === 'next') superadminState.payments.page += 1;
        fetchSuperadminPayments();
    }

    if (target === 'store-orders') {
        if (action === 'prev') superadminState.storeOrders.page = Math.max(1, superadminState.storeOrders.page - 1);
        if (action === 'next') superadminState.storeOrders.page += 1;
        fetchSuperadminStoreOrders();
    }
});

// Initialize
document.addEventListener('DOMContentLoaded', async () => {
    console.log('Dashboard initialized');
    const hasValidSession = await validateActiveSession();
    if (!hasValidSession) {
        return;
    }
    startSessionValidationLoop();
    // Load initial data
    loadSectionData('inicio');
    // Initialize forms for the default section
    setTimeout(initializeForms, 100);

    const superadminRefresh = document.getElementById('superadminRefresh');
    if (superadminRefresh) {
        superadminRefresh.addEventListener('click', () => {
            loadSuperadminData();
        });
    }

    const usersSearchBtn = document.getElementById('saUsersSearchBtn');
    const usersSearchInput = document.getElementById('saUsersSearch');
    const runUsersSearch = () => {
        const q = usersSearchInput?.value?.trim() || '';
        superadminState.users.q = q;
        superadminState.users.page = 1;
        fetchSuperadminUsers();
    };
    if (usersSearchBtn) {
        usersSearchBtn.addEventListener('click', runUsersSearch);
    }
    if (usersSearchInput) {
        usersSearchInput.addEventListener('keydown', (event) => {
            if (event.key === 'Enter') {
                event.preventDefault();
                runUsersSearch();
            }
        });
    }

    const paymentsSearchBtn = document.getElementById('saPaymentsSearchBtn');
    const paymentsSearchInput = document.getElementById('saPaymentsSearch');
    const paymentsStatusInput = document.getElementById('saPaymentsStatus');
    const runPaymentsSearch = () => {
        const q = paymentsSearchInput?.value?.trim() || '';
        const status = paymentsStatusInput?.value || '';
        superadminState.payments.q = q;
        superadminState.payments.status = status;
        superadminState.payments.page = 1;
        fetchSuperadminPayments();
    };
    if (paymentsSearchBtn) {
        paymentsSearchBtn.addEventListener('click', runPaymentsSearch);
    }
    if (paymentsSearchInput) {
        paymentsSearchInput.addEventListener('keydown', (event) => {
            if (event.key === 'Enter') {
                event.preventDefault();
                runPaymentsSearch();
            }
        });
    }
    if (paymentsStatusInput) {
        paymentsStatusInput.addEventListener('change', runPaymentsSearch);
    }

    const storeOrdersSearchBtn = document.getElementById('saStoreOrdersSearchBtn');
    const storeOrdersSearchInput = document.getElementById('saStoreOrdersSearch');
    const storeOrdersPayoutStatusInput = document.getElementById('saStoreOrdersPayoutStatus');
    const storeOrdersOrderStatusInput = document.getElementById('saStoreOrdersOrderStatus');
    const runStoreOrdersSearch = () => {
        superadminState.storeOrders.q = storeOrdersSearchInput?.value?.trim() || '';
        superadminState.storeOrders.payoutStatus = storeOrdersPayoutStatusInput?.value || '';
        superadminState.storeOrders.orderStatus = storeOrdersOrderStatusInput?.value || '';
        superadminState.storeOrders.page = 1;
        fetchSuperadminStoreOrders();
    };
    if (storeOrdersSearchBtn) {
        storeOrdersSearchBtn.addEventListener('click', runStoreOrdersSearch);
    }
    if (storeOrdersSearchInput) {
        storeOrdersSearchInput.addEventListener('keydown', (event) => {
            if (event.key === 'Enter') {
                event.preventDefault();
                runStoreOrdersSearch();
            }
        });
    }
    if (storeOrdersPayoutStatusInput) {
        storeOrdersPayoutStatusInput.addEventListener('change', runStoreOrdersSearch);
    }
    if (storeOrdersOrderStatusInput) {
        storeOrdersOrderStatusInput.addEventListener('change', runStoreOrdersSearch);
    }

    const scanMembershipsBtn = document.getElementById('superadminScanMemberships');
    if (scanMembershipsBtn) {
        scanMembershipsBtn.addEventListener('click', async () => {
            try {
                const result = await adminScanMemberships();
                alert(`Escaneo completado. Avisados: ${result.warned || 0}, desactivados por vencimiento: ${result.expired_deactivated || 0}`);
                await loadSuperadminData();
            } catch (err) {
                console.error(err);
                alert(err.message || 'No se pudo ejecutar escaneo');
            }
        });
    }

    const createMembershipBtn = document.getElementById('saCreateMembershipBtn');
    if (createMembershipBtn) {
        createMembershipBtn.addEventListener('click', async () => {
            const statusEl = document.getElementById('saCreateMembershipStatus');
            try {
                const username = document.getElementById('saCreateUsername')?.value?.trim() || '';
                const password = document.getElementById('saCreatePassword')?.value?.trim() || '';
                const membership_level = document.getElementById('saCreatePlan')?.value || 'mensual';
                const tlgRaw = document.getElementById('saCreateTlgId')?.value?.trim() || '';
                const chatId = document.getElementById('saCreateChatId')?.value?.trim() || '';
                const daysRaw = document.getElementById('saCreateDays')?.value?.trim() || '';
                const allyId = document.getElementById('saCreateAllyId')?.value?.trim() || '';
                const storeSlug = document.getElementById('saCreateStoreSlug')?.value?.trim() || '';
                const storeTitle = document.getElementById('saCreateStoreTitle')?.value?.trim() || '';
                const storeEmail = document.getElementById('saCreateStoreEmail')?.value?.trim() || '';
                const storeAppPassword = document.getElementById('saCreateStoreAppPassword')?.value?.trim() || '';
                const storeDescription = document.getElementById('saCreateStoreDescription')?.value?.trim() || '';
                const storeEnabled = document.getElementById('saCreateStoreEnabled')?.checked || false;

                if (!username || !password) {
                    throw new Error('Username y contraseña son obligatorios');
                }

                const payload = {
                    username,
                    password,
                    membership_level,
                    telegram_chat_id: chatId || null,
                    ally_id: allyId || null,
                    store_enabled: storeEnabled,
                    store_slug: storeSlug || null,
                    store_title: storeTitle || null,
                    store_contact_email: storeEmail || null,
                    store_app_password: storeAppPassword || null,
                    store_description: storeDescription || null,
                };

                if (tlgRaw) {
                    const parsedTlg = Number(tlgRaw);
                    if (!Number.isFinite(parsedTlg)) {
                        throw new Error('Telegram ID no es válido');
                    }
                    payload.tlg_id = parsedTlg;
                }

                if (daysRaw) {
                    const parsedDays = Number(daysRaw);
                    if (!Number.isFinite(parsedDays) || parsedDays < 1) {
                        throw new Error('Duración de días no es válida');
                    }
                    payload.duration_days = parsedDays;
                }

                const result = await adminCreateMembership(payload);
                if (statusEl) {
                    statusEl.textContent = `Usuario ${result.user?.username || username} creado con plan ${result.user?.membership_level || membership_level}.`;
                    statusEl.className = 'text-xs text-emerald-300';
                }

                ['saCreateUsername', 'saCreatePassword', 'saCreateTlgId', 'saCreateChatId', 'saCreateDays', 'saCreateAllyId', 'saCreateStoreSlug', 'saCreateStoreTitle', 'saCreateStoreEmail', 'saCreateStoreAppPassword', 'saCreateStoreDescription'].forEach((id) => {
                    const el = document.getElementById(id);
                    if (el) el.value = '';
                });

                const storeEnabledEl = document.getElementById('saCreateStoreEnabled');
                if (storeEnabledEl) storeEnabledEl.checked = false;

                await loadSuperadminData();
            } catch (err) {
                console.error(err);
                if (statusEl) {
                    statusEl.textContent = err.message || 'Error al crear membresía';
                    statusEl.className = 'text-xs text-red-300';
                } else {
                    alert(err.message || 'Error al crear membresía');
                }
            }
        });
    }

    const sendNotificationBtn = document.getElementById('saSendNotificationBtn');
    if (sendNotificationBtn) {
        sendNotificationBtn.addEventListener('click', async () => {
            const statusEl = document.getElementById('saSendNotificationStatus');
            try {
                const targetType = document.getElementById('saNotifyTargetType')?.value || 'active';
                const userIdRaw = document.getElementById('saNotifyUserId')?.value?.trim() || '';
                const message = document.getElementById('saNotifyMessage')?.value?.trim() || '';

                if (!message) {
                    throw new Error('Debes escribir un mensaje');
                }

                const payload = {
                    target_type: targetType,
                    message,
                };

                if (targetType === 'single') {
                    const parsedUserId = Number(userIdRaw);
                    if (!Number.isFinite(parsedUserId) || parsedUserId <= 0) {
                        throw new Error('Para envío puntual debes indicar User ID válido');
                    }
                    payload.user_id = parsedUserId;
                }

                const result = await adminSendNotification(payload);
                if (statusEl) {
                    statusEl.textContent = `Enviadas: ${result.sent || 0}. Omitidas (sin chat): ${result.skipped_no_chat || 0}.`;
                    statusEl.className = 'text-xs text-emerald-300';
                }
            } catch (err) {
                console.error(err);
                if (statusEl) {
                    statusEl.textContent = err.message || 'Error enviando notificación';
                    statusEl.className = 'text-xs text-red-300';
                } else {
                    alert(err.message || 'Error enviando notificación');
                }
            }
        });
    }

    // User edit form handlers
    const saveUserEditBtn = document.getElementById('saveUserEditBtn');
    if (saveUserEditBtn) {
        saveUserEditBtn.addEventListener('click', async () => {
            const editSection = document.getElementById('superadminEditUserSection');
            const statusEl = document.getElementById('editUserStatus');
            const userId = parseInt(editSection.dataset.userId, 10);
            
            if (!userId) {
                alert('No hay usuario seleccionado');
                return;
            }

            try {
                const updateData = {};
                
                const username = document.getElementById('editUserUsername')?.value?.trim();
                if (username) updateData.username = username;
                
                const tlgIdRaw = document.getElementById('editUserTlgId')?.value?.trim();
                if (tlgIdRaw) {
                    const tlgId = Number(tlgIdRaw);
                    if (!Number.isFinite(tlgId)) throw new Error('Telegram ID inválido');
                    updateData.tlg_id = tlgId;
                } else if (tlgIdRaw === '') {
                    updateData.tlg_id = null;
                }
                
                const chatId = document.getElementById('editUserChatId')?.value?.trim();
                if (chatId !== undefined) updateData.telegram_chat_id = chatId || null;
                
                const membership = document.getElementById('editUserMembership')?.value;
                if (membership) updateData.membership_level = membership;
                
                const allyId = document.getElementById('editUserAllyId')?.value?.trim();
                if (allyId !== undefined) updateData.ally_id = allyId || null;
                
                const password = document.getElementById('editUserPassword')?.value?.trim();
                if (password) updateData.password = password;

                const storeSlug = document.getElementById('editUserStoreSlug')?.value?.trim();
                updateData.store_slug = storeSlug || null;

                const storeTitle = document.getElementById('editUserStoreTitle')?.value?.trim();
                updateData.store_title = storeTitle || null;

                const storeEmail = document.getElementById('editUserStoreEmail')?.value?.trim();
                updateData.store_contact_email = storeEmail || null;

                const storeAppPassword = document.getElementById('editUserStoreAppPassword')?.value?.trim();
                if (storeAppPassword) updateData.store_app_password = storeAppPassword;

                const storeDescription = document.getElementById('editUserStoreDescription')?.value?.trim();
                updateData.store_description = storeDescription || null;

                const storeSuspendedReason = document.getElementById('editUserStoreSuspendedReason')?.value?.trim();
                updateData.store_suspended_reason = storeSuspendedReason || null;
                
                const expiresDateStr = document.getElementById('editUserExpires')?.value;
                if (expiresDateStr) {
                    const expiresDate = new Date(expiresDateStr);
                    updateData.membership_expires_at = expiresDate.toISOString();
                }
                
                updateData.active = document.getElementById('editUserActive')?.checked ?? false;
                updateData.banned = document.getElementById('editUserBanned')?.checked ?? false;
                updateData.is_super_admin = document.getElementById('editUserSuperadmin')?.checked ?? false;
                updateData.store_enabled = document.getElementById('editUserStoreEnabled')?.checked ?? false;
                
                if (Object.keys(updateData).length === 0) {
                    throw new Error('No hay cambios para guardar');
                }
                
                await adminUpdateUser(userId, updateData);
                
                statusEl.textContent = 'Usuario actualizado correctamente';
                statusEl.className = 'text-xs text-emerald-300';
                
                // Reload user detail
                setTimeout(() => {
                    const detail = adminFetchUserDetail(userId);
                    detail.then(renderSuperadminUserDetail);
                    closeUserEditForm();
                }, 1000);
                
            } catch (err) {
                console.error(err);
                statusEl.textContent = err.message || 'Error al guardar cambios';
                statusEl.className = 'text-xs text-red-300';
            }
        });
    }
    
    const cancelUserEditBtn = document.getElementById('cancelUserEditBtn');
    if (cancelUserEditBtn) {
        cancelUserEditBtn.addEventListener('click', closeUserEditForm);
    }
});
