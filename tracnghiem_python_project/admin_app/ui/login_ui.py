"""Compatibility entry point for the local, bcrypt-authenticated desktop app."""
import tkinter as tk
from admin_app.ui.desktop import DesktopApp


def show_login_window(on_success_callback=None):
    # One root owns the authenticated session; old dictionary callbacks are retired.
    root = tk.Tk()
    DesktopApp(root)
    root.mainloop()
