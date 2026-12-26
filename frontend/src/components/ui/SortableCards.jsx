import { useEffect, useRef, useState } from "react";

function readOrder(key) {
  try {
    const value = JSON.parse(window.localStorage.getItem(key) || "[]");
    return Array.isArray(value) ? value.map(String) : [];
  } catch { return []; }
}

function scrollParents(element) {
  const parents = [];
  for (let node = element.parentElement; node; node = node.parentElement) {
    if (node === document.scrollingElement) continue;
    if (/(auto|scroll)/.test(getComputedStyle(node).overflowY) && node.scrollHeight > node.clientHeight) parents.push(node);
  }
  return [...parents, window];
}

function scrollAtEdge(parents, x, y) {
  for (const parent of parents) {
    const win = parent === window;
    const rect = win ? { top: 0, bottom: innerHeight, left: 0, right: innerWidth } : parent.getBoundingClientRect();
    if (x < rect.left - 24 || x > rect.right + 24) continue;
    const top = Math.max(0, rect.top), bottom = Math.min(innerHeight, rect.bottom);
    const edge = Math.min(80, (bottom - top) / 4);
    if (edge <= 0) continue;
    const speed = y < top + edge ? -Math.min(18, 2 + 14 * (top + edge - y) / edge)
      : y > bottom - edge ? Math.min(18, 2 + 14 * (y - bottom + edge) / edge) : 0;
    if (!speed) continue;
    const before = win ? scrollY : parent.scrollTop;
    if (win) window.scrollBy(0, speed); else parent.scrollTop += speed;
    if (before !== (win ? scrollY : parent.scrollTop)) return true;
  }
  return false;
}

function insertionTarget(cards, key, x, y, horizontal) {
  const own = cards.find((card) => card.id === key);
  const inside = (r) => x >= r.left && x <= r.right && y >= r.top && y <= r.bottom;
  if (own && inside(own.rect)) return null;
  const distance = (r) => Math.hypot(Math.max(r.left - x, 0, x - r.right), Math.max(r.top - y, 0, y - r.bottom));
  const target = cards.filter((card) => card.id !== key).reduce((best, card) =>
    !best || distance(card.rect) < distance(best.rect) ? card : best, null);
  if (!target) return null;
  const side = horizontal
    ? (x < (target.rect.left + target.rect.right) / 2 ? "before" : "after")
    : (y < (target.rect.top + target.rect.bottom) / 2 ? "before" : "after");
  return { id: target.id, side };
}

export function useCardOrder(items, storageKey) {
  const [saved, setSaved] = useState(() => ({ key: storageKey, ids: readOrder(storageKey) }));
  const cleanup = useRef(null);
  const suppressClick = useRef(false);
  useEffect(() => () => cleanup.current?.(), []);
  const ids = saved.key === storageKey ? saved.ids : readOrder(storageKey);
  const byId = new Map(items.map((item) => [String(item.id), item]));
  const orderedIds = [...new Set([...ids.filter((id) => byId.has(id)), ...byId.keys()])];
  const orderRef = useRef(orderedIds);
  orderRef.current = orderedIds;

  function insert(from, target, side) {
    const current = orderRef.current;
    if (from === target || !current.includes(from) || !current.includes(target)) return;
    const next = current.filter((id) => id !== from);
    next.splice(next.indexOf(target) + (side === "after" ? 1 : 0), 0, from);
    if (next.join("|") === current.join("|")) return;
    orderRef.current = next;
    setSaved({ key: storageKey, ids: next });
    try { localStorage.setItem(storageKey, JSON.stringify(next)); } catch { /* Storage unavailable. */ }
  }

  function dragProps(id) {
    const key = String(id);
    return {
      "data-sort-id": key,
      tabIndex: 0,
      draggable: false,
      title: "Kartani bosib suring. Klaviaturada Alt va yo‘nalish tugmalaridan foydalaning.",
      className: "sortable-card",
      onPointerDown: (event) => {
        suppressClick.current = false;
        const handle = event.target.closest("[data-sort-handle]");
        if (event.button !== 0 || (!handle && event.target.closest("button, a, input, select, textarea, [role='button']"))) return;
        if (event.pointerType === "touch" && !handle) return;
        cleanup.current?.();
        const root = event.currentTarget, grid = root.parentElement;
        const startX = event.clientX, startY = event.clientY, pointerId = event.pointerId;
        const rect = root.getBoundingClientRect(), parents = scrollParents(root);
        const horizontal = getComputedStyle(grid).gridTemplateColumns.split(" ").filter(Boolean).length > 1;
        let x = startX, y = startY, active = false, dirty = true, ghost = null, frame = 0;
        let target = null, marked = null;
        const mark = (next) => {
          if (marked) marked.classList.remove("sortable-card--x-before", "sortable-card--x-after", "sortable-card--y-before", "sortable-card--y-after");
          marked = null;
          if (!next) return;
          marked = [...grid.querySelectorAll(":scope > [data-sort-id]")].find((node) => node.dataset.sortId === next.id);
          marked?.classList.add(`sortable-card--${horizontal ? "x" : "y"}-${next.side}`);
        };
        function update() {
          if (!active) return;
          ghost.style.transform = `translate3d(${x - (startX - rect.left)}px,${y - (startY - rect.top)}px,0)`;
          const cards = [...grid.querySelectorAll(":scope > [data-sort-id]")]
            .map((node) => ({ id: node.dataset.sortId, rect: node.getBoundingClientRect() }));
          const next = insertionTarget(cards, key, x, y, horizontal);
          if (next?.id !== target?.id || next?.side !== target?.side) mark(next);
          target = next;
        }
        function tick() {
          if (!active) return;
          if (scrollAtEdge(parents, x, y)) dirty = true;
          if (dirty) { update(); dirty = false; }
          frame = requestAnimationFrame(tick);
        }
        function move(pointer) {
          if (pointer.pointerId !== pointerId) return;
          x = pointer.clientX; y = pointer.clientY;
          if (!active && Math.hypot(x - startX, y - startY) < 7) return;
          if (!active) {
            active = true;
            ghost = root.cloneNode(true);
            ghost.classList.add("sortable-card-ghost");
            ghost.removeAttribute("data-sort-id");
            ghost.setAttribute("aria-hidden", "true");
            ghost.inert = true;
            Object.assign(ghost.style, { width: rect.width + "px", height: rect.height + "px", left: "0", top: "0" });
            document.body.appendChild(ghost);
            root.classList.add("sortable-card--dragging");
            frame = requestAnimationFrame(tick);
          }
          pointer.preventDefault();
          dirty = true;
        }
        function stop(cancel) {
          window.removeEventListener("pointermove", move);
          window.removeEventListener("pointerup", finish);
          window.removeEventListener("pointercancel", abort);
          window.removeEventListener("keydown", escape);
          window.removeEventListener("blur", abort);
          window.removeEventListener("scroll", onScroll, true);
          cancelAnimationFrame(frame);
          if (active && !cancel) update();
          mark(null);
          ghost?.remove();
          root.classList.remove("sortable-card--dragging");
          if (active) {
            suppressClick.current = true;
            if (!cancel && target) insert(key, target.id, target.side);
          }
          cleanup.current = null;
        }
        function finish(pointer) {
          if (pointer.pointerId !== pointerId) return;
          x = pointer.clientX; y = pointer.clientY;
          stop(false);
        }
        function abort() { stop(true); }
        function escape(e) { if (e.key === "Escape") abort(); }
        function onScroll() { dirty = true; }
        cleanup.current = abort;
        window.addEventListener("pointermove", move, { passive: false });
        window.addEventListener("pointerup", finish);
        window.addEventListener("pointercancel", abort);
        window.addEventListener("keydown", escape);
        window.addEventListener("blur", abort);
        window.addEventListener("scroll", onScroll, true);
      },
      onClickCapture: (event) => {
        if (suppressClick.current || event.target.closest("[data-sort-handle]")) {
          suppressClick.current = false;
          event.preventDefault(); event.stopPropagation();
        }
      },
      onKeyDown: (event) => {
        if (event.target !== event.currentTarget || !event.altKey || !["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(event.key)) return;
        event.preventDefault();
        const backwards = ["ArrowLeft", "ArrowUp"].includes(event.key);
        const target = orderRef.current[orderRef.current.indexOf(key) + (backwards ? -1 : 1)];
        if (target) insert(key, target, backwards ? "before" : "after");
      },
    };
  }
  return { orderedItems: orderedIds.map((id) => byId.get(id)), dragProps };
}

export function SortableCard({ dragProps, id, children }) {
  return <div {...dragProps(id)}>
    <span className="sortable-card-handle" data-sort-handle aria-label="Kartani surish" title="Kartani surish">⠿</span>
    {children}
  </div>;
}
