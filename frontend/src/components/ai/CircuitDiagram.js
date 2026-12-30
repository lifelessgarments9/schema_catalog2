import { createElement, useMemo } from "react";
import DeviceCircuit from "./DeviceCircuit";

// Only copy geometry and text from Schemdraw, never event handlers or URLs.
const shapes = new Set(["path", "circle", "ellipse", "polygon", "polyline", "text", "tspan", "g"]);
const attributes = new Set([
    "x", "y", "dx", "dy", "cx", "cy", "r", "rx", "ry", "d", "points", "transform",
    "fill", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin",
    "font-family", "font-size", "text-anchor", "dominant-baseline",
]);

function renderShape(node, key) {
    if (node.nodeType === Node.TEXT_NODE) return node.textContent;
    if (!shapes.has(node.localName)) return null;
    const props = { key };
    for (const name of attributes) {
        const value = node.getAttribute(name) || node.style.getPropertyValue(name);
        if (!value || /url/i.test(value)) continue;
        props[name.replace(/-([a-z])/g, (_, letter) => letter.toUpperCase())] = value;
    }
    return createElement(node.localName, props, Array.from(node.childNodes, renderShape));
}

function SavedDrawing({ svg }) {
    const drawing = useMemo(() => {
        const root = new DOMParser().parseFromString(svg, "image/svg+xml").documentElement;
        if (root.localName !== "svg") return null;
        return (
            <svg viewBox={root.getAttribute("viewBox")} role="img" aria-label="Схема соединений">
                {Array.from(root.childNodes, renderShape)}
            </svg>
        );
    }, [svg]);

    return <div className="diagram-scroll" tabIndex={0}>
        {drawing || "Не удалось отобразить схему."}
    </div>;
}

export default function CircuitDiagram({ diagram }) {
    return <>
        <figcaption className="fw-semibold mb-2">
            {diagram.parts ? "Схема соединений" : "Функциональная схема"}
        </figcaption>
        {diagram.format === "circuit-v1"
            ? <DeviceCircuit parts={diagram.parts} />
            : <SavedDrawing svg={diagram.svg} />}
        <small>Перед подключением сверьте распиновку и питание с документацией.</small>
    </>;
}
