"""Rows of small photos where a click puts a photo in the album or takes it out.

A Streamlit component without a build step, like :mod:`photoseder.ui.arranger`:
file names reach the page as data and are never parsed as HTML.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import lru_cache

import streamlit as st

_CSS = """
.photos { display: flex; flex-wrap: wrap; gap: 8px; padding: 3px; }
.photo { position: relative; border: 3px solid #2f9e6b; border-radius: 10px; padding: 0;
  background: none; cursor: pointer; line-height: 0; overflow: hidden; }
.photo img { height: 92px; min-width: 60px; max-width: 170px; object-fit: cover; display: block; }
.photo .mark { position: absolute; top: 4px; inset-inline-end: 4px; width: 20px; height: 20px;
  border-radius: 50%; background: #2f9e6b; color: #fff; font: 700 13px/20px var(--st-font);
  text-align: center; }
.photo.out { border-color: #c9d3dc; }
.photo.out img { opacity: .38; }
.photo.out .mark { background: #8a94a0; }
.photo:hover, .photo:focus-visible { outline: 3px solid var(--st-primary-color); }
.photos.busy { opacity: .6; pointer-events: none; }
"""

_JS = """
export default function(component) {
  const { data, parentElement, setTriggerValue } = component;
  let box = parentElement.querySelector('.photos');
  if (!box) {
    box = document.createElement('div');
    box.className = 'photos';
    parentElement.appendChild(box);
  }
  box.classList.remove('busy');
  box.dir = data.dir;
  box.replaceChildren(...data.photos.map((photo) => {
    const item = document.createElement('button');
    item.type = 'button';
    item.className = photo.kept ? 'photo' : 'photo out';
    item.title = photo.name + ' - ' + (photo.kept ? data.drop : data.add);
    item.setAttribute('aria-label', item.title);
    item.setAttribute('aria-pressed', String(photo.kept));
    const image = document.createElement('img');
    image.src = photo.src;
    image.alt = photo.name;
    const mark = document.createElement('span');
    mark.className = 'mark';
    mark.textContent = photo.kept ? '\\u2713' : '+';
    item.append(image, mark);
    item.onclick = () => {
      box.classList.add('busy');
      setTriggerValue('toggle', { id: photo.id, keep: !photo.kept });
    };
    return item;
  }));
}
"""


@lru_cache(maxsize=1)
def _component() -> Callable:
    """Register the component once per server."""
    return st.components.v2.component("photoseder_picker", css=_CSS, js=_JS)


def pick_photos(
    photos: list[dict[str, object]],
    *,
    rtl: bool,
    add: str,
    drop: str,
    key: str,
    on_toggle: Callable[[], None],
) -> None:
    """Show photos that are in (with a tick) or out (faded) and let a click switch them.

    Args:
        photos: ``id``, ``name``, ``src`` (data URI) and ``kept`` of each photo.
        rtl: Lay the row out from right to left.
        add: Hover text of a photo that is out.
        drop: Hover text of a photo that is in.
        key: Widget key; ``st.session_state[key].toggle`` holds ``id`` and
            ``keep`` while the callback runs.
        on_toggle: Called after a click.
    """
    _component()(
        data={"photos": photos, "dir": "rtl" if rtl else "ltr", "add": add, "drop": drop},
        key=key,
        on_toggle_change=on_toggle,
    )
