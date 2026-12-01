import { useEffect, useState } from "react";
import { BrowserRouter, Navigate, Routes, Route } from "react-router-dom";
import { clearSession, getProfile, logoutFromSSO, SESSION_EXPIRED_EVENT } from "./api";
import Header from "./components/Header";

import HomePage from "./pages/HomePage";
import CatalogPage from "./pages/CatalogPage";
import DevicePage from "./pages/DevicePage";
import AuthPage from "./pages/AuthPage";
import ProfilePage from "./pages/ProfilePage";
import AddDevicePage from "./pages/AddDevicePage";
import SSOCallback from "./pages/SSOCallback";
import CartPage from "./pages/CartPage";
import RequestsPage from "./pages/RequestsPage";
import ChatsPage from "./pages/ChatsPage";

const BASE_PATH = (process.env.REACT_APP_BASE_PATH || "").replace(/\/+$/, "");

function getStoredUser() {
  const storedUser = localStorage.getItem("user");
  if (!storedUser || storedUser === "undefined" || storedUser === "null") return null;

  try {
    return JSON.parse(storedUser);
  } catch {
    localStorage.removeItem("user");
    return null;
  }
}

function AppContent({ currentUser, handleLogin, handleLogout }) {
  const [cartRevision, setCartRevision] = useState(0);
  const loginRedirect = <Navigate to="/auth" replace />;

  function handleCartChange() {
    setCartRevision(revision => revision + 1);
  }

  return (
    <>
      <Header key={currentUser?.id} currentUser={currentUser} cartRevision={cartRevision} />

        <Routes>

          <Route path="/" element={<HomePage currentUser={currentUser} onLogout={handleLogout} />} />

          <Route path="/catalog" element={<CatalogPage />} />

          <Route path="/catalog/devices" element={<CatalogPage />} />

          <Route path="/device/:id" element={<DevicePage currentUser={currentUser} onCartChange={handleCartChange} />} />

          <Route path="/auth" element={<AuthPage onLogin={handleLogin} />} />

          <Route path="/sso/callback"element={<SSOCallback onLogin={handleLogin} />}/>

          <Route path="/device/add" element={currentUser ? <AddDevicePage /> : loginRedirect} />

          <Route path="/profile" element={currentUser ? <ProfilePage user={currentUser} onLogout={handleLogout} /> : loginRedirect} />

          <Route path="/cart" element={currentUser ? <CartPage onCartChange={handleCartChange} /> : loginRedirect} />

          <Route path="/chats" element={<ChatsPage key={currentUser?.id} currentUser={currentUser} />} />

          <Route path="/chats/:id" element={<ChatsPage key={currentUser?.id} currentUser={currentUser} />} />

          <Route path="/requests" element={currentUser ? <RequestsPage /> : loginRedirect} />

        </Routes>
    </>
  );
}

export default function App() {
  const [currentUser, setCurrentUser] = useState(getStoredUser);
  const [checkingSession, setCheckingSession] = useState(() => Boolean(currentUser));
  const [sessionExpired, setSessionExpired] = useState(false);

  useEffect(() => {
    let ignore = false;

    function handleSessionExpired() {
      setCurrentUser(null);
      setSessionExpired(true);
    }

    window.addEventListener(SESSION_EXPIRED_EVENT, handleSessionExpired);
    if (getStoredUser()) {
      getProfile()
        .catch(error => {
          if (!ignore && error.status !== 401) console.error("Ошибка проверки сессии:", error);
        })
        .finally(() => {
          if (!ignore) setCheckingSession(false);
        });
    } else {
      setCheckingSession(false);
    }

    return () => {
      ignore = true;
      window.removeEventListener(SESSION_EXPIRED_EVENT, handleSessionExpired);
    };
  }, []);

  function handleLogin(user) {
    setCurrentUser(user);
    setSessionExpired(false);
  }

  async function handleLogout() {
    clearSession();
    setCurrentUser(null);
    try {
      await logoutFromSSO();
    } catch (error) {
      console.error("SSO logout error:", error);
    }
  }

  if (checkingSession) {
    return (
      <div className="d-flex justify-content-center py-5">
        <div className="spinner-border" role="status">
          <span className="visually-hidden">Проверка сессии…</span>
        </div>
      </div>
    );
  }

  return (
    <BrowserRouter basename={BASE_PATH || "/"}>
      {sessionExpired && (
        <div className="alert alert-warning text-center mb-0" role="alert">
          Сессия завершена. Войдите в аккаунт снова.
        </div>
      )}
      <AppContent
        currentUser={currentUser}
        handleLogin={handleLogin}
        handleLogout={handleLogout}
      />
    </BrowserRouter>
  );
}
