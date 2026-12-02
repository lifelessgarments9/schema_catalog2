export default function EmptyChat() {
    return (
        <div className="chat-empty">
            <div className="chat-empty-icon">
                <svg
                    width="32"
                    height="32"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="1.7"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    aria-hidden="true"
                >
                    <rect x="6" y="6" width="12" height="12" rx="2.5" />
                    <path d="M9 3v3m6-3v3m3 3h3m-3 6h3m-6 3v3m-6-3v3m-6-6h3M3 9h3m4 1h4v4h-4z" />
                </svg>
            </div>
            <div>
                <h1 className="section-title mb-2">ИИ ассистент Фаблаб</h1>
                <p className="text-muted mb-0">Задайте вопрос по оборудованию лаборатории.</p>
            </div>
        </div>
    );
}
