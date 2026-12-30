import {useState,useRef} from "react";

export default function ChatInput({onSend, disabled}){
    const [text,setText]=useState("");
    const [diagram, setDiagram] = useState(false);
    const textareaRef = useRef(null);

    async function submit(){
        if(!text.trim()|| disabled) return;
        const msg = text;
        setDiagram(false);
        setText("");
        if (textareaRef.current) {
            textareaRef.current.style.height = "auto";
        }
        await onSend(msg, diagram);
    }

    function autoResize(e) {
        const el = e.target;
        el.style.height = "auto";        // сброс, чтобы уменьшилось при удалении
        el.style.height = el.scrollHeight + "px";  // подгон под контент
    }

    function handleKeyDown(e) {
        if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault();
            submit();
        }
    }

    return(
        <form className="chat-composer" onSubmit={event => {
            event.preventDefault();
            submit();
        }}>
            <button type="button" className="diagram-toggle" disabled={disabled}
                aria-pressed={diagram} aria-label="Создать схему"
                onClick={() => setDiagram(value => !value)}>
                <svg width="24" height="24" viewBox="0 0 24 24" fill="none"
                    stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round" aria-hidden="true">
                    <path d="M2 7h5m10 0h5M4 7v9h6m4 0h6V7M10 12v8m4-8v8" />
                    <rect x="7" y="4" width="10" height="6" rx="1" />
                </svg>
            </button>
            <textarea
                ref={textareaRef}
                className="form-control chat-composer-field"
                aria-label="Сообщение ассистенту"
                value={text}
                rows={1}
                onChange={e => {
                    setText(e.target.value);
                    autoResize(e);
                }}
                onKeyDown={handleKeyDown}
                disabled={disabled}
                placeholder={diagram ? "Какие устройства соединить?" : "Введите сообщение…"}
            />
            <button className="btn btn-custom" type="submit" disabled={disabled}>
                Отправить
            </button>
        </form>
    );
}
