import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { getCart } from "../api";

const iconPaths = {
    moon: "M20.9 13.35A9 9 0 0 1 10.65 3.1a9 9 0 1 0 10.25 10.25Z",
    sun: "M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM12 2v2m0 16v2M2 12h2m16 0h2M4.93 4.93l1.42 1.42m11.3 11.3 1.42 1.42m0-14.14-1.42 1.42m-11.3 11.3-1.42 1.42",
    cart: "M2 3h3l3 13h11l3-10H6M10 21h.01M18 21h.01",
    requests: "M9 5H5v16h14V5h-4M9 3h6v4H9zM8 11h8M8 15h8",
    assistant: "M4 8h16v11H4zM12 8V4M2 12v3m20-3v3M8 12h.01M16 12h.01M9 16h6",
    profile: "M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM4 21v-2a4 4 0 0 1 4-4h8a4 4 0 0 1 4 4v2",
    login: "M14 4h6v16h-6M3 12h12m-5-5 5 5-5 5",
};

const baseLayerCount = 5;
const extraLayerCount = 4;
const lowerLayers = Array.from({ length: baseLayerCount + extraLayerCount - 1 }, (_, index) => index + 1);

function FablabLogo() {
    return (
        <svg
            className="header-brand-icon"
            width="32"
            height="32"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.25"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
            focusable="false"
        >
            <g className="header-brand-stack">
                <path d="M3.5 6.25 12 2.75l8.5 3.5L12 9.75Z" />
                {lowerLayers.map(layer => {
                    const extraIndex = layer - baseLayerCount;
                    return (
                        <g key={layer} transform={`translate(0 ${layer * 2.8})`}>
                            {extraIndex < 0 ? (
                                <path d="M3.5 6.25 12 9.75l8.5-3.5" />
                            ) : (
                                <path
                                    className="header-brand-extra-layer"
                                    d="M3.5 6.25 12 9.75l8.5-3.5"
                                    style={{
                                        "--layer-enter-delay": `${220 + extraIndex * 50}ms`,
                                        "--layer-exit-delay": `${720 + (extraLayerCount - 1 - extraIndex) * 112}ms`,
                                    }}
                                />
                            )}
                        </g>
                    );
                })}
            </g>
        </svg>
    );
}

function HeaderIcon({ name }) {
    return (
        <svg
            width="22"
            height="22"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
            focusable="false"
        >
            <path d={iconPaths[name]} />
        </svg>
    );
}

function ThemeToggle() {
    const [isDark, setIsDark] = useState(() => document.documentElement.dataset.bsTheme === "dark");

    function toggleTheme() {
        const theme = isDark ? "light" : "dark";
        document.documentElement.dataset.bsTheme = theme;
        setIsDark(!isDark);
        try {
            localStorage.setItem("fablab-theme", theme);
        } catch {
            // The current page can still switch themes without storage.
        }
    }

    return (
        <button
            type="button"
            className="btn btn-custom header-action theme-toggle"
            role="switch"
            aria-checked={isDark}
            aria-label="Тёмная тема"
            title={isDark ? "Включить светлую тему" : "Включить тёмную тему"}
            onClick={toggleTheme}
        >
            <HeaderIcon name={isDark ? "sun" : "moon"} />
        </button>
    );
}

export default function Header({ currentUser, cartRevision }) {
    const [cartCount, setCartCount] = useState(null);
    const [logoAnimation, setLogoAnimation] = useState(0);
    const isSignedIn = Boolean(currentUser);

    useEffect(() => {
        if (!isSignedIn) return;

        let ignore = false;
        getCart()
            .then(devices => {
                if (!ignore && Array.isArray(devices)) setCartCount(devices.length);
            })
            .catch(error => {
                if (!ignore && error.status !== 401) console.error("Ошибка загрузки счётчика корзины:", error);
            });

        return () => { ignore = true; };
    }, [isSignedIn, cartRevision]);

    const accountLabel = currentUser ? "Профиль" : "Войти";

    return (
        <header className="header-navbar navbar border-0 shadow-sm">
            <div className="container d-flex justify-content-between align-items-center gap-2">
                <Link
                    to="/"
                    className="navbar-brand header-logo header-action m-0 text-decoration-none"
                    aria-label="Фаблаб"
                    onClick={() => setLogoAnimation(animation => animation + 1)}
                >
                    <FablabLogo key={logoAnimation} />
                    <span className="header-label">Фаблаб</span>
                </Link>

                <nav className="header-navigation d-flex align-items-center" aria-label="Основная навигация">
                    <ThemeToggle />
                    {currentUser && (
                        <Link
                            to="/cart"
                            className="btn btn-custom header-action"
                            aria-label="Корзина"
                            aria-describedby="header-cart-status"
                        >
                            <span className="header-cart-icon">
                                <HeaderIcon name="cart" />
                                {cartCount !== null && (
                                    <span className="header-cart-count" aria-hidden="true">{cartCount}</span>
                                )}
                            </span>
                            <span className="header-label">Корзина</span>
                            <span id="header-cart-status" className="visually-hidden" aria-live="polite">
                                {cartCount !== null && `Позиций в корзине: ${cartCount}`}
                            </span>
                        </Link>
                    )}
                    {currentUser?.is_staff && (
                        <Link to="/requests" className="btn btn-custom header-action" aria-label="Заявки">
                            <HeaderIcon name="requests" />
                            <span className="header-label">Заявки</span>
                        </Link>
                    )}
                    <Link to="/chats" className="btn btn-custom header-action" aria-label="Ассистент">
                        <HeaderIcon name="assistant" />
                        <span className="header-label">Ассистент</span>
                    </Link>
                    <Link
                        to={currentUser ? "/profile" : "/auth"}
                        className="btn btn-custom header-action"
                        aria-label={accountLabel}
                    >
                        <HeaderIcon name={currentUser ? "profile" : "login"} />
                        <span className="header-label">{accountLabel}</span>
                    </Link>
                </nav>
            </div>
        </header>
    );
}
