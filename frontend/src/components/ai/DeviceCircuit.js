import { useLayoutEffect, useRef, useState } from "react";
import "./DeviceCircuit.css";

function colorFor(net) {
    if (net === "GND") return "var(--text-muted)";
    if (/^(VCC|VDD|VIN|VBUS|\+\d+(\.\d+)?V)$/.test(net)) return "var(--danger-text)";
    return "var(--accent-text)";
}

function Device({ part, primary, active, onSelect }) {
    return (
        <div className={primary ? "circuit-device primary-device" : "circuit-device"}>
            <strong>{part.name}</strong>
            <div className="circuit-pins">
                {Object.entries(part.pins).map(([pin, net]) => (
                    <button key={pin} type="button" className="circuit-pin" data-net={net}
                        aria-pressed={active === net} aria-label={`${part.name}, ${pin}, цепь ${net}`}
                        onClick={() => onSelect(active === net ? null : net)}
                        style={{ "--wire": colorFor(net) }}>
                        {pin}
                        {!primary && <span className="circuit-net">{net}</span>}
                    </button>
                ))}
            </div>
        </div>
    );
}

// Each net has one vertical track. Only taps on that track are junctions.
function measureNets(board) {
    const bounds = board.querySelector(".circuit-wires").getBoundingClientRect();
    const groups = new Map();
    for (const pin of board.querySelectorAll("[data-net]")) {
        const net = pin.dataset.net;
        const rect = pin.getBoundingClientRect();
        const left = Boolean(pin.closest(".primary-device"));
        const x = left ? 0 : bounds.width;
        const y = rect.top + rect.height / 2 - bounds.top;
        if (!groups.has(net)) groups.set(net, []);
        groups.get(net).push({ x, y, left });
    }
    return Array.from(groups, ([name, points], index) => {
        const x = 24 + index * 16;
        points.sort((a, b) => a.y - b.y);
        return { name, points, x };
    });
}

function Wire({ net, active }) {
    const { points, x, name } = net;
    const top = points[0].y;
    const bottom = points[points.length - 1].y;
    const selected = name === active;
    const radius = points.length === 2 ? Math.min(8, (bottom - top) / 2) : 0;
    return (
        <g stroke={colorFor(name)} strokeWidth={selected ? 3 : 1.5}
            opacity={active && !selected ? 0.18 : 1} fill="none" strokeLinecap="round">
            <path d={`M ${x} ${top + radius} V ${bottom - radius}`} />
            {points.map((point, index) => {
                const y = point.y;
                const bend = y === top ? radius : y === bottom ? -radius : 0;
                const end = x + (point.left ? -1 : 1) * Math.abs(bend);
                return (
                    <g key={index}>
                        <path d={`M ${point.x} ${y} H ${end} Q ${x} ${y} ${x} ${y + bend}`} />
                        {points.length > 2 && (index > 0 && index < points.length - 1) &&
                            <circle cx={x} cy={y} r="3" fill={colorFor(name)} />}
                    </g>
                );
            })}
        </g>
    );
}

export default function DeviceCircuit({ parts }) {
    const board = useRef(null);
    const [active, setActive] = useState(null);
    const [nets, setNets] = useState([]);
    const count = new Set(parts.flatMap(part => Object.values(part.pins))).size;

    useLayoutEffect(() => {
        const element = board.current;
        const measure = () => setNets(measureNets(element));
        measure();
        const observer = new ResizeObserver(measure);
        observer.observe(element);
        element.querySelectorAll(".circuit-device").forEach(device => observer.observe(device));
        return () => observer.disconnect();
    }, [parts]);

    return (
        <div className="circuit-viewport" tabIndex={0} aria-label="Схема соединений">
            <div className="circuit-board" ref={board} style={{ "--gap": (164 + count * 16) + "px" }}>
                <svg className="circuit-wires" aria-hidden="true">
                    {nets.map(net => <Wire key={net.name} net={net} active={active} />)}
                </svg>
                <Device part={parts[0]} primary active={active} onSelect={setActive} />
                <div className="circuit-branches">
                    {parts.slice(1).map(part => (
                        <Device key={part.id} part={part} active={active} onSelect={setActive} />
                    ))}
                </div>
            </div>
        </div>
    );
}
