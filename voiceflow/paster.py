"""Paste text into the focused app via the clipboard, restoring the old clipboard afterwards."""
import time

import keyboard
import pyperclip

from hotkey import wait_keys_up


def finalize(text: str) -> str:
    """Strip whitespace and add one trailing space."""
    text = text.strip()
    return text + " " if text else ""


def paste_text(text: str, copy=pyperclip.copy, paste=pyperclip.paste,
               send=keyboard.send, sleep=time.sleep, delay=0.15, wait_up=wait_keys_up):
    text = finalize(text)
    if not text:
        return
    try:
        old = paste()
    except Exception:
        old = ""
    copy(text)
    sleep(0.03)
    wait_up()  # Ctrl/Win must be physically up or this becomes Win+Ctrl+V; logs on timeout
    send("ctrl+v")
    sleep(delay)  # let the target app read the clipboard before we restore it
    copy(old)

