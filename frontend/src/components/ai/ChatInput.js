import {useState,useRef} from "react";

export default function ChatInput({onSend, disabled}){
    const [text,setText]=useState("");
    const textareaRef = useRef(null);

    async function submit(){
        if(!text.trim()|| disabled) return;
        const msg = text;
        setText("");
        if (textareaRef.current) {
            textareaRef.current.style.height = "auto";
        }
        await onSend(msg);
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
                placeholder="Введите сообщение…"
            />
            <button className="btn btn-custom" type="submit" disabled={disabled}>
                Отправить
            </button>
        </form>
    );
}
