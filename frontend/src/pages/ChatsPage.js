import {useEffect, useRef, useState} from "react";
import {useNavigate, useParams} from "react-router-dom";

import {
    getChats,
    getChat,
    askAI,
    deleteChat,
} from "../api";

import ChatSidebar from "../components/ai/ChatSidebar";
import ChatWindow from "../components/ai/ChatWindow";
import ChatInput from "../components/ai/ChatInput";
import EmptyChat from "../components/ai/EmptyChat";
import LoginRequired from "../components/ai/LoginRequired";
import Modal from "../components/Modal";
import Toast from "../components/Toast";

export default function ChatsPage({ currentUser }) {

    const {id} = useParams();
    const navigate = useNavigate();
    const [chats,setChats]=useState([]);
    const [messages,setMessages]=useState([]);
    const [showLogin, setShowLogin] = useState(false);
    const [loading, setLoading] = useState(false);
    const [waitingMessage, setWaitingMessage] = useState("");
    const [loadedChatId, setLoadedChatId] = useState(null);
    const [hasSent, setHasSent] = useState(false);
    const [sidebarOpen, setSidebarOpen] = useState(false);

    const [modal, setModal] = useState(null);
    const [toast, setToast] = useState(null);

    const chatMessagesRef = useRef(null);
    const activeChat = useRef(id);
    const sidebarToggleRef = useRef(null);
    const sidebarCloseRef = useRef(null);

    useEffect(() => {
        activeChat.current = id;
        setHasSent(false);
    }, [id]);

    useEffect(() => {
        if (sidebarOpen) sidebarCloseRef.current?.focus();
    }, [sidebarOpen]);

    useEffect(() => {
        if (currentUser)
            loadChats();
    }, [currentUser]);

    useEffect(() => {
        setMessages([]);
        setLoadedChatId(null);
        if (!id || !currentUser) return;

        let ignore = false;
        getChat(id).then(data => {
            if (ignore) return;
            if (!Array.isArray(data)) {
                console.error("Ошибка загрузки сообщений:", data);
                return;
            }
            setMessages(data);
            setLoadedChatId(id);
        }).catch(error => {
            if (!ignore) console.error("Ошибка загрузки сообщений:", error);
        });
        return () => { ignore = true; };
    }, [id, currentUser]);

    useEffect(() => {
        if (!id) {
            const message = sessionStorage.getItem("ai_waiting_new");
            if (message) {
                setWaitingMessage(message);
                setLoading(true);
            } else {
                setWaitingMessage("");
            }
            return;
        }
        setWaitingMessage("");
    }, [id]);

    useEffect(() => {
        const container = chatMessagesRef.current;
        if (!container) {
            return;
        }
        container.scrollTo({
            top: container.scrollHeight,
            behavior: "smooth"
        });
    }, [messages, loading, waitingMessage]);

    async function loadChats(){
        setChats(await getChats());
    }

    function closeSidebar() {
        if (!sidebarOpen) return;
        setSidebarOpen(false);
        sidebarToggleRef.current?.focus();
    }

    async function send(message, diagram) {
        if (!currentUser) {
            setShowLogin(true);
            return;
        }
        if (loading) return;
        setHasSent(true);
        setLoading(true);
        if (!id) {
            setWaitingMessage(message);
            sessionStorage.setItem("ai_waiting_new", message);
        } else {
            setMessages(prev => [...prev, {id: `temp-${Date.now()}`, role: "user", content: message,temporary: true}]);

        }
        try {
            const result = await askAI(message, id, diagram);
            if (!id) {
                sessionStorage.removeItem("ai_waiting_new");
                setWaitingMessage("");
                await loadChats();
                if (activeChat.current === id) navigate(`/chats/${result.chat_id}`, { replace: true });
            } else if (activeChat.current === id) {
                setMessages(prev => [
                    ...prev.filter(message => !message.temporary),
                    ...result.messages
                ]);
            }
        } catch (error) {
            if(!id){
                sessionStorage.removeItem("ai_waiting_new");
                setWaitingMessage("");
            }
            else if (activeChat.current === id) {
                setMessages(prev =>
                    prev.filter(message => !message.temporary)
                );
            }
            if (id && error.chatDeleted) {
                setChats(prev => prev.filter(chat => chat.id !== id));
                if (activeChat.current === id) navigate("/chats", { replace: true });
            }

            if (error.status === 429) {
                setToast({
                    message: "Лимит запросов на сегодня исчерпан"
                });
                return;
            }
            console.error(error);
            setToast({
                message: "Не удалось получить ответ от ИИ."
            });
        } finally {
            setLoading(false);
        }
    }

    async function remove(chatId) {
        setModal({
            title: "Удалить чат?",
            message: "Вся история сообщений будет потеряна.",
            onConfirm: async () => {
                await deleteChat(chatId);
                if (chatId === id) navigate("/chats");
                await loadChats();
                setModal(null);
            },
        });
    }

    const visibleMessages = id ? messages : (
        waitingMessage ? [{ id: "pending", role: "user", content: waitingMessage }] : []
    );
    const showIntro = !loading && visibleMessages.length === 0 && (!id || loadedChatId === id);
    const centerComposer = showIntro && !hasSent;

    return(
        <div className="container-fluid p-0" onKeyDown={event => {
            if (event.key === "Escape") closeSidebar();
        }}>
            <div className="row g-0 chat-container">
                <ChatSidebar
                    chats={chats}
                    current={id}
                    open={sidebarOpen}
                    onClose={closeSidebar}
                    closeButtonRef={sidebarCloseRef}
                    onDelete={chatId => {
                        closeSidebar();
                        remove(chatId);
                    }}
                />
                {sidebarOpen && (
                    <div className="chat-sidebar-backdrop" onClick={closeSidebar} aria-hidden="true" />
                )}
                <div className="col chat-main">
                    <button
                        ref={sidebarToggleRef}
                        className="btn btn-custom chat-sidebar-toggle"
                        type="button"
                        aria-label="Открыть историю чатов"
                        aria-controls="chat-history"
                        aria-expanded={sidebarOpen}
                        onClick={() => setSidebarOpen(true)}
                    >
                        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor"
                             strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                            <rect x="3" y="5" width="18" height="14" rx="2" />
                            <path d="M9 5v14M6 9h.01M6 12h.01M6 15h.01" />
                        </svg>
                    </button>
                    <div className={`chat-content${centerComposer ? " chat-content-centered" : ""}`}>
                        <div
                            className={`chat-messages custom-scroll${showIntro ? " chat-messages-empty" : ""}`}
                            ref={chatMessagesRef}
                        >
                            {showIntro ? <EmptyChat /> : <ChatWindow messages={visibleMessages} loading={loading} />}
                        </div>
                        <div className="chat-input">
                            <ChatInput onSend={send} disabled={loading} />
                        </div>
                    </div>
                </div>
            </div>
            {showLogin && <LoginRequired onClose={() => setShowLogin(false)} message="Чтобы использовать ИИ-ассистента, необходимо войти" />}
            {modal && (
                <Modal
                    title={modal.title}
                    message={modal.message}
                    confirmText={modal.confirmText}
                    onConfirm={modal.onConfirm}
                    onCancel={() => setModal(null)}
                />
            )}
            {toast && (
                <Toast
                    message={toast.message}
                    onClose={() => setToast(null)}
                />
            )}
        </div>
    );
}
