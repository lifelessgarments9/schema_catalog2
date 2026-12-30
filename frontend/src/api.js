export const API_BASE_URL = (process.env.REACT_APP_API_URL?.trim() || "").replace(/\/+$/, "");
const API = API_BASE_URL;
const jsonHeaders = { "Content-Type": "application/json" };

// ─── helpers ───────────────────────────────────────────────────────────────

export const SESSION_EXPIRED_EVENT = "fablab:session-expired";

let pendingRefresh;

export function clearSession() {
    localStorage.removeItem("access");
    localStorage.removeItem("refresh");
    localStorage.removeItem("user");
    sessionStorage.removeItem("ai_waiting_new");
}

function sessionExpired(access, refresh) {
    if (access === localStorage.getItem("access") && refresh === localStorage.getItem("refresh")
        && (access || refresh || localStorage.getItem("user"))) {
        clearSession();
        window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT));
    }

    return Object.assign(new Error("Войдите в аккаунт, чтобы продолжить."), { status: 401 });
}

function refreshAccessToken(access, refresh) {
    if (pendingRefresh?.refresh === refresh && pendingRefresh.access === access) {
        return pendingRefresh.promise;
    }

    const request = { access, refresh };
    request.promise = (async () => {
        const response = await fetch(`${API}/accounts/token/refresh/`, {
            method: "POST",
            headers: jsonHeaders,
            body: JSON.stringify({ refresh }),
        });

        if (refresh !== localStorage.getItem("refresh")) throw sessionExpired(access, refresh);
        const currentAccess = localStorage.getItem("access");
        if (currentAccess !== access) return currentAccess;
        if (response.status === 401 || response.status === 400) throw sessionExpired(access, refresh);
        if (!response.ok) throw new Error("Не удалось обновить сессию. Попробуйте ещё раз.");

        const data = await response.json();
        if (refresh !== localStorage.getItem("refresh")) throw sessionExpired(access, refresh);
        if (localStorage.getItem("access") !== access) return localStorage.getItem("access");
        if (typeof data.access !== "string" || !data.access) {
            throw new Error("Сервер не вернул токен доступа.");
        }
        localStorage.setItem("access", data.access);
        return data.access;
    })().finally(() => {
        if (pendingRefresh === request) pendingRefresh = undefined;
    });

    pendingRefresh = request;
    return request.promise;
}

async function authFetch(url, options = {}) {
    const access = localStorage.getItem("access");
    const refresh = localStorage.getItem("refresh");
    const send = token => fetch(url, {
        ...options,
        headers: { ...options.headers, Authorization: `Bearer ${token}` },
    });

    if (access) {
        const response = await send(access);
        if (response.status !== 401) return response;
    }

    if (!refresh || refresh !== localStorage.getItem("refresh")) throw sessionExpired(access, refresh);

    const currentAccess = localStorage.getItem("access");
    const renewedAccess = currentAccess && currentAccess !== access
        ? currentAccess
        : await refreshAccessToken(currentAccess, refresh);
    if (!renewedAccess || refresh !== localStorage.getItem("refresh")) throw sessionExpired(renewedAccess, refresh);

    const response = await send(renewedAccess);
    if (response.status === 401) throw sessionExpired(renewedAccess, refresh);
    return response;
}

// ─── catalog ───────────────────────────────────────────────────────────────

export async function getDevices(filters = {}, page = 1, pageSize = 8, signal) {
    const params = new URLSearchParams();

    Object.entries(filters).forEach(([key, value]) => {
        if (
            value !== "" &&
            value !== null &&
            value !== undefined
        ) {
            params.append(key, value);
        }
    });

    params.append("page", page);
    params.append("page_size", pageSize);

    const response = await fetch(
        `${API}/catalog/devices/?${params.toString()}`, { signal }
    );

    if (!response.ok) {
        const data = await response.json().catch(() => ({}));

        const error = new Error(
            data.detail || "Не удалось загрузить каталог"
        );

        error.status = response.status;

        throw error;
    }

    return await response.json();
}

export async function getDevice(id) {
    return fetch(`${API}/catalog/devices/${id}/`).then(r => r.json());
}

export async function getCategories() {
    if (!API_BASE_URL) {
        throw new Error("Не задана переменная REACT_APP_API_URL");
    }

    let response;
    try {
        response = await fetch(`${API}/catalog/categories/`);
    } catch (error) {
        if (error instanceof TypeError) {
            throw new Error(`Не удалось подключиться к API ${API_BASE_URL}. Проверьте адрес сервера и настройки CORS.`);
        }
        throw error;
    }

    if (!response.ok) {
        throw new Error(`Не удалось загрузить категории (HTTP ${response.status})`);
    }

    return response.json();
}

export async function addDevice(data) {
    const response = await authFetch(`${API}/catalog/devices/`, {
        method: "POST",
        body: data,
    });
    return response.json();
}

export async function getCatalogStats() {
    const response = await authFetch(`${API}/catalog/stats/`);
    return response.json();
}

// ─── auth ──────────────────────────────────────────────────────────────────

export async function register(data) {
    const response = await fetch(`${API}/accounts/register/`, {
        method: "POST",
        headers: {
            "Content-Type": "application/json"
        },
        body: JSON.stringify(data),
    });

    const result = await response.json();

    if (!response.ok) {
        const errorMessage = Object.entries(result)
            .map(([field, messages]) =>
                `${field}: ${Array.isArray(messages)
                    ? messages.join(", ")
                    : messages}`
            )
            .join("; ");

        throw new Error(errorMessage || "Ошибка регистрации");
    }

    return result;
}

export async function login(data) {
    const response = await fetch(`${API}/accounts/login/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data),
    });
    const result = await response.json();
    if (!response.ok || !result?.access || !result.refresh || !result.user) {
        throw new Error(result?.detail || result?.non_field_errors?.[0] || "Ошибка входа");
    }
    return result;
}

export async function getProfile() {
    const response = await authFetch(`${API}/accounts/profile/`);
    if (!response.ok) {
        throw Object.assign(new Error("Не удалось загрузить профиль пользователя."), { status: response.status });
    }
    return response.json();
}

export async function logoutFromSSO() {
    const response = await fetch(`${API}/accounts/sso/logout/`, {
        method: "POST",
        credentials: "same-origin",
    });
    if (!response.ok) {
        throw new Error(`Не удалось завершить сессию SSO (HTTP ${response.status})`);
    }
}

// ─── cart ──────────────────────────────────────────────────────────────────

export async function getCart() {
    const response = await authFetch(`${API}/rental/cart/`);
    if (!response.ok) {
        throw Object.assign(new Error("Не удалось загрузить корзину."), { status: response.status });
    }
    return response.json();
}

export async function addDeviceToCart(deviceId) {
    const response = await authFetch(`${API}/rental/cart/`, {
        method: "POST",
        headers: jsonHeaders,
        body: JSON.stringify({ device: deviceId }),
    });
    if (!response.ok) throw new Error("Не удалось добавить устройство в корзину.");
    return response.json();
}

export async function removeDeviceFromCart(deviceId) {
    const response = await authFetch(`${API}/rental/cart/`, {
        method: "DELETE",
        headers: jsonHeaders,
        body: JSON.stringify({ device: deviceId }),
    });
    if (!response.ok) throw new Error("Не удалось удалить устройство из корзины.");
    return response.json();
}

// ─── rental requests ───────────────────────────────────────────────────────

export async function getRentalRequests(page = 1, pageSize = 10) {
    const response = await authFetch(`${API}/rental/requests/?page=${page}&page_size=${pageSize}`);

    const data = await response.json();

    if (!response.ok) {
        const error = new Error(data.detail || "Ошибка загрузки заявок");
        error.status = response.status;
        throw error;
    }

    return data;
}

export async function getRentalRequest(id) {
    return authFetch(`${API}/rental/requests/${id}/`).then(r => r.json());
}

export async function createRentalRequest(data) {
    const response = await authFetch(`${API}/rental/requests/`, {
        method: "POST",
        headers: jsonHeaders,
        body: JSON.stringify(data),
    });
    return response.json();
}

async function changeRentalRequest(id, method) {
    const response = await authFetch(`${API}/rental/requests/${id}/`, { method });
    if (response.status === 204) return null;
    const data = await response.json();
    if (!response.ok) {
        const error = new Error(data.error || data.detail || "Не удалось изменить заявку.");
        error.status = response.status;
        throw error;
    }
    return data;
}

export const approveRentalRequest = id => changeRentalRequest(id, "PATCH");
export const deleteRentalRequest = id => changeRentalRequest(id, "DELETE");
export const returnRentalRequest = id => changeRentalRequest(id, "PUT");

export async function getRentalRequestPdf(id) {
    const response = await authFetch(`${API}/rental/requests/${id}/pdf/`);

    if (!response.ok) {
        let data;
        try {
            data = await response.json();
        } catch {
            data = {};
        }

        const error = new Error(data.detail || data.error || "Не удалось получить PDF");
        error.status = response.status;
        throw error;
    }
    return await response.blob();
}


//ai
export async function getChats() {
    try {
        const response = await authFetch(`${API}/ai/chats/`);
        const data = await response.json();
        return Array.isArray(data) ? data : [];
    } catch {
        return [];
    }
}

export async function getChat(id) {
    return authFetch(`${API}/ai/chats/${id}/`).then(r => r.json());
}


export async function askAI(message, chatId = null, diagram = false) {
    const body = { message, diagram };
    if (chatId) body.chat_id = chatId;
    const response = await authFetch(`${API}/ai/chat/`, {
        method: "POST",
        headers: jsonHeaders,
        body: JSON.stringify(body)
    });

    const data = await response.json();
    if (!response.ok) {
        const error = new Error(data.detail || "Request failed");
        error.status = response.status;
        error.chatDeleted = data.chat_deleted === true;
        throw error;
    }
    return data;
}

export async function deleteChat(id) {
    await authFetch(`${API}/ai/chats/${id}/`, {
        method: "DELETE",
    });
}

export async function deleteMessage(id) {
    await authFetch(`${API}/ai/messages/${id}/`, {
        method: "DELETE",
    });
}
