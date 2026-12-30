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
                <svg width="26" height="26" viewBox="0 0 32 32" fill="currentColor" aria-hidden="true">
                    <path d="M16 3V29 M3 3H8L12 7 M3 10H8L12 12 M3 16H12 M3 22H8L12 20 M3 29H8L12 25
                             M29 3H24L20 7 M29 10H24L20 12 M29 16H20 M29 22H24L20 20 M29 29H24L20 25"
                        fill="none" stroke="currentColor" strokeWidth="1.35" strokeLinejoin="round" />
                    {[3, 10, 16, 22, 29].map((y, i) => (
                        <g key={y}>
                            <circle cx="3" cy={y} r="1.55" />
                            <circle cx="29" cy={y} r="1.55" />
                            <circle cx="16" cy={y} r="1.55" />
                            <circle cx="12" cy={[7, 12, 16, 20, 25][i]} r="1.5" />
                            <circle cx="20" cy={[7, 12, 16, 20, 25][i]} r="1.5" />
                        </g>
                    ))}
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
                placeholder={diagram ? "Опишите схему которую хотите создать" : "Введите сообщение…"}
            />
            <button className="btn btn-custom" type="submit" disabled={disabled}>
                Отправить
            </button>
        </form>
    );
}
