"""Drag photos into order on an album page, and click where the crop should stay.

A small Streamlit component without a build step: plain JavaScript shipped as
text. File names reach the page as data and are set with ``textContent``, never
as HTML.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import lru_cache

import streamlit as st

_CSS = """
.strip { display: flex; flex-wrap: wrap; gap: 12px; padding: 2px; }
.item { width: 150px; cursor: grab; border-radius: 10px; padding: 5px;
  border: 2px solid transparent; box-sizing: border-box; }
.item.over { border-color: var(--st-primary-color); }
.item.dragged { opacity: .4; }
.frame { position: relative; line-height: 0; cursor: crosshair; }
.frame img { width: 100%; border-radius: 7px; -webkit-user-drag: none; user-select: none; }
.dot { position: absolute; width: 16px; height: 16px; margin: -10px 0 0 -10px;
  border-radius: 50%; border: 3px solid #fff; background: var(--st-primary-color);
  box-shadow: 0 0 4px rgba(0,0,0,.7); pointer-events: none; }
.name { font: 600 12px var(--st-font); color: var(--st-text-color); margin-top: 5px;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
"""

_JS = """
export default function(component) {
  const { data, parentElement, setTriggerValue } = component;
  let strip = parentElement.querySelector('.strip');
  if (!strip) {
    strip = document.createElement('div');
    strip.className = 'strip';
    parentElement.appendChild(strip);
  }
  strip.replaceChildren();
  strip.dir = data.dir;
  let dragged = null;
  data.photos.forEach((photo, index) => {
    const item = document.createElement('div');
    item.className = 'item';
    item.draggable = true;
    item.dataset.id = photo.id;
    const frame = document.createElement('div');
    frame.className = 'frame';
    const image = document.createElement('img');
    image.src = photo.src;
    image.alt = photo.name;
    image.draggable = false;
    const dot = document.createElement('div');
    dot.className = 'dot';
    dot.style.left = photo.x + '%';
    dot.style.top = photo.y + '%';
    frame.append(image, dot);
    const name = document.createElement('div');
    name.className = 'name';
    name.dir = 'ltr';
    name.textContent = (index + 1) + ' · ' + photo.name;
    item.append(frame, name);
    frame.onclick = (event) => {
      const box = frame.getBoundingClientRect();
      setTriggerValue('focus', {
        id: photo.id,
        x: 100 * (event.clientX - box.left) / box.width,
        y: 100 * (event.clientY - box.top) / box.height,
      });
    };
    item.ondragstart = (event) => {
      dragged = item;
      item.classList.add('dragged');
      event.dataTransfer.effectAllowed = 'move';
      event.dataTransfer.setData('text/plain', photo.id);
    };
    item.ondragend = () => { item.classList.remove('dragged'); dragged = null; };
    item.ondragover = (event) => {
      if (dragged && dragged !== item) { event.preventDefault(); item.classList.add('over'); }
    };
    item.ondragleave = () => item.classList.remove('over');
    item.ondrop = (event) => {
      event.preventDefault();
      item.classList.remove('over');
      if (!dragged || dragged === item) return;
      const items = [...strip.children];
      const forward = items.indexOf(dragged) < items.indexOf(item);
      strip.insertBefore(dragged, forward ? item.nextSibling : item);
      setTriggerValue('order', [...strip.children].map((child) => child.dataset.id));
    };
    strip.appendChild(item);
  });
}
"""


@lru_cache(maxsize=1)
def _component() -> Callable:
    """Register the component once per server."""
    return st.components.v2.component("photoseder_arranger", css=_CSS, js=_JS)


def arrange_photos(
    photos: list[dict[str, object]],
    *,
    rtl: bool,
    key: str,
    on_order: Callable[[], None],
    on_focus: Callable[[], None],
) -> None:
    """Show the photos of one page as a strip that can be rearranged.

    Args:
        photos: ``id``, ``name``, ``src`` (data URI) and the focal point ``x``/``y``
            in percent, in page order.
        rtl: Lay the strip out from right to left.
        key: Widget key; ``st.session_state[key]`` holds ``order`` (list of ids)
            or ``focus`` (``id``, ``x``, ``y``) while the callbacks run.
        on_order: Called after a photo was dropped in a new place.
        on_focus: Called after a click on a photo.
    """
    _component()(
        data={"photos": photos, "dir": "rtl" if rtl else "ltr"},
        key=key,
        on_order_change=on_order,
        on_focus_change=on_focus,
    )
