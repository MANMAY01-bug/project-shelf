"""Optional system tray icon (requires pystray + pillow)."""

from __future__ import annotations

import threading
import webbrowser


def available() -> bool:
    try:
        import pystray  # noqa: F401
        from PIL import Image  # noqa: F401
        return True
    except ImportError:
        return False


def start(url: str, on_quit=None) -> bool:
    if not available():
        return False
    import pystray
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (64, 64), (18, 21, 27))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((18, 8, 46, 56), radius=5, fill=(124, 156, 255))
    draw.rectangle((24, 17, 40, 22), fill=(18, 21, 27))
    draw.rectangle((24, 28, 40, 33), fill=(18, 21, 27))
    draw.rectangle((24, 39, 34, 44), fill=(18, 21, 27))

    def open_ui(icon, item) -> None:
        webbrowser.open(url)

    def quit_app(icon, item) -> None:
        icon.stop()
        if on_quit is not None:
            on_quit()

    menu = pystray.Menu(
        pystray.MenuItem("Open Project Shelf", open_ui, default=True),
        pystray.MenuItem("Quit", quit_app),
    )
    icon = pystray.Icon("project-shelf", image, "Project Shelf", menu)
    threading.Thread(target=icon.run, daemon=True).start()
    return True
