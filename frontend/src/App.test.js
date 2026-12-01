import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { TextEncoder } from "util";

global.TextEncoder = TextEncoder;
jest.mock("react-router-dom", () => jest.requireActual("react-router"));
jest.mock("react-markdown", () => () => null);
jest.mock("remark-gfm", () => () => {});

const App = require("./App").default;
const user = { id: 1, username: "test-user" };
const originalFetch = global.fetch;

function response(status, data = {}) {
    return { status, ok: status >= 200 && status < 300, json: async () => data };
}

beforeEach(() => {
    window.history.replaceState({}, "", "/profile");
    localStorage.setItem("user", JSON.stringify(user));
    localStorage.setItem("access", "old-access");
    localStorage.setItem("refresh", "refresh-token");
    global.fetch = jest.fn();
});

afterEach(() => {
    localStorage.clear();
    global.fetch = originalFetch;
});

test("reloading a protected page keeps the profile open after a successful refresh", async () => {
    fetch.mockImplementation(async (url, options) => {
        if (url === "/accounts/token/refresh/") return response(200, { access: "new-access" });
        if (options.headers.Authorization === "Bearer old-access") return response(401);
        if (url === "/accounts/profile/") return response(200, user);
        return response(200, []);
    });

    render(<App />);

    expect(screen.getByText("Проверка сессии…")).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: user.username })).toBeInTheDocument();
    expect(window.location.pathname).toBe("/profile");
    expect(localStorage.getItem("access")).toBe("new-access");
});

test("reloading with an expired refresh token redirects to sign-in", async () => {
    fetch.mockResolvedValue(response(401));

    render(<App />);

    expect(await screen.findByRole("alert")).toHaveTextContent("Сессия завершена.");
    await waitFor(() => expect(window.location.pathname).toBe("/auth"));
    expect(screen.queryByRole("link", { name: "Профиль" })).toBeNull();
    expect(localStorage.getItem("user")).toBeNull();
});

test("an expired session discovered during navigation signs out the visible account", async () => {
    let active = true;
    fetch.mockImplementation(async url => {
        if (!active) return response(401);
        if (url === "/accounts/profile/") return response(200, user);
        if (url === "/rental/cart/") return response(200, []);
        return response(200, { results: [] });
    });

    render(<App />);
    fireEvent.click(await screen.findByRole("link", { name: "Корзина" }));
    await screen.findByRole("heading", { name: "Корзина" });

    fireEvent.click(screen.getByRole("link", { name: "Профиль" }));
    await screen.findByRole("heading", { name: user.username });
    active = false;
    fireEvent.click(screen.getByRole("link", { name: "Корзина" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Сессия завершена.");
    await waitFor(() => expect(window.location.pathname).toBe("/auth"));
    expect(screen.queryByRole("link", { name: "Корзина" })).toBeNull();
});
