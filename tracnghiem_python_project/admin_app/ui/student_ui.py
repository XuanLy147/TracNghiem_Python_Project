"""Compatibility for callers holding an authenticated local Account."""
import tkinter as tk
from admin_app.ui.desktop import DesktopApp
from shared import school


def show_student_management_window(admin):
    school._roles(admin, school.Role.ADMIN)
    school.validate_account(admin)
    root = tk.Tk()
    DesktopApp(root, admin)
    root.mainloop()
