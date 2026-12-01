import { getCart, getRentalRequests, SESSION_EXPIRED_EVENT } from "./api";

const originalFetch = global.fetch;
const refreshUrl = "/accounts/token/refresh/";

function response(status, data = {}) {
    return { status, ok: status >= 200 && status < 300, json: async () => data };
}

beforeEach(() => {
    localStorage.setItem("user", JSON.stringify({ id: 1 }));
    localStorage.setItem("access", "old-access");
    localStorage.setItem("refresh", "refresh-token");
    global.fetch = jest.fn();
});

afterEach(() => {
    localStorage.clear();
    global.fetch = originalFetch;
});

test("parallel requests share one token refresh and retry with the renewed access token", async () => {
    fetch.mockImplementation(async (url, options) => {
        if (url === refreshUrl) return response(200, { access: "new-access" });
        if (options.headers.Authorization === "Bearer old-access") return response(401);
        return response(200, url === "/rental/cart/" ? [] : { results: [] });
    });

    await expect(Promise.all([getCart(), getRentalRequests()])).resolves.toEqual([[], { results: [] }]);
    expect(fetch.mock.calls.filter(([url]) => url === refreshUrl)).toHaveLength(1);
    expect(fetch.mock.calls.filter(([, options]) =>
        options.headers.Authorization === "Bearer new-access")).toHaveLength(2);
    expect(localStorage.getItem("access")).toBe("new-access");
});

test("a rejected refresh clears the session and emits one expiration event", async () => {
    fetch.mockResolvedValue(response(401));
    const onExpired = jest.fn();
    window.addEventListener(SESSION_EXPIRED_EVENT, onExpired, { once: true });

    try {
        const results = await Promise.allSettled([getCart(), getRentalRequests()]);
        expect(results).toEqual([
            { status: "rejected", reason: expect.objectContaining({ status: 401 }) },
            { status: "rejected", reason: expect.objectContaining({ status: 401 }) },
        ]);
        expect(localStorage.getItem("access")).toBeNull();
        expect(localStorage.getItem("refresh")).toBeNull();
        expect(localStorage.getItem("user")).toBeNull();
        expect(onExpired).toHaveBeenCalledTimes(1);
    } finally {
        window.removeEventListener(SESSION_EXPIRED_EVENT, onExpired);
    }
});

test("a temporary refresh outage leaves the session available for retry", async () => {
    fetch
        .mockResolvedValueOnce(response(401))
        .mockResolvedValueOnce(response(503));

    await expect(getCart()).rejects.toThrow("Не удалось обновить сессию");
    expect(localStorage.getItem("refresh")).toBe("refresh-token");
    expect(localStorage.getItem("user")).not.toBeNull();
});

test("a refresh response from before a new login cannot replace the new session", async () => {
    let finishRefresh;
    let startRefresh;
    const refreshing = new Promise(resolve => { startRefresh = resolve; });
    fetch
        .mockResolvedValueOnce(response(401))
        .mockImplementationOnce(() => {
            startRefresh();
            return new Promise(resolve => { finishRefresh = resolve; });
        });

    const cart = getCart();
    await refreshing;
    localStorage.setItem("access", "different-access");
    localStorage.setItem("refresh", "different-refresh");
    finishRefresh(response(200, { access: "stale-access" }));

    await expect(cart).rejects.toMatchObject({ status: 401 });
    expect(localStorage.getItem("access")).toBe("different-access");
    expect(fetch).toHaveBeenCalledTimes(2);
});
