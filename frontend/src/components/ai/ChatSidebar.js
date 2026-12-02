import { Link } from "react-router-dom";

export default function ChatSidebar({ chats, current, onDelete, open, onClose, closeButtonRef }) {
    return (
        <aside
            id="chat-history"
            className={`col-3 chat-sidebar p-3${open ? " chat-sidebar-open" : ""}`}
            aria-labelledby="chat-history-title"
        >
            <div className="d-flex align-items-center justify-content-between gap-2 mb-3">
                <h2 id="chat-history-title" className="h6 mb-0">История чатов</h2>
                <button
                    ref={closeButtonRef}
                    type="button"
                    className="btn btn-close chat-sidebar-close"
                    onClick={onClose}
                    aria-label="Закрыть историю чатов"
                />
            </div>
            {chats.length === 0 && <p className="text-muted small">Здесь появятся ваши чаты.</p>}
            {chats.map(chat => (
                <div
                    key={chat.id}
                    className={`card mb-2 ${current === chat.id ? "border-primary" : ""}`}
                >
                    <div className="card-body p-3 d-flex align-items-center justify-content-between">
                        <Link
                            to={`/chats/${chat.id}`}
                            className="text-decoration-none text-truncate fw-medium"
                            style={{ color: "inherit" }}
                            aria-current={current === chat.id ? "page" : undefined}
                            onClick={onClose}
                        >
                            {chat.title || `Чат ${chat.id}`}
                        </Link>

                        <button
                            className="btn btn-sm btn-danger float-end ms-2"
                            onClick={() => onDelete(chat.id)}
                            title="Удалить чат"
                        >
                            ×
                        </button>

                    </div>
                </div>
            ))}
        </aside>
    );
}
