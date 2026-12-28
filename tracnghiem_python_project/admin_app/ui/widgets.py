"""Native, keyboard-accessible Tk widgets for local school management."""
import tkinter as tk
from tkinter import messagebox, ttk

NAVY, GOLD, GROUND, INK, MUTED = '#0D2340', '#C9972B', '#F4F7FB', '#14263D', '#526078'


def theme(root):
    root.configure(bg=GROUND)
    style = ttk.Style(root)
    style.theme_use('clam')
    style.configure('.', font=('Segoe UI', 11), foreground=INK, background=GROUND)
    style.configure('TFrame', background=GROUND)
    style.configure('TLabel', background=GROUND)
    style.configure('Title.TLabel', font=('Segoe UI', 24, 'bold'))
    style.configure('Subtitle.TLabel', foreground=MUTED)
    style.configure('TButton', padding=(14, 9), background='#FFFFFF', borderwidth=1)
    style.map('TButton', background=[('active', '#E7EDF5')], foreground=[('disabled', '#687588')])
    style.configure('Primary.TButton', foreground='white', background=NAVY)
    style.map('Primary.TButton', background=[('active', '#16345A'), ('disabled', '#69788B')], foreground=[('disabled', '#FFFFFF')])
    style.configure('TEntry', fieldbackground='white', padding=8)
    style.configure('TCombobox', fieldbackground='white', padding=7)
    style.map('TCombobox', fieldbackground=[('readonly', '#FFFFFF')], foreground=[('readonly', INK)])
    style.configure('Treeview', rowheight=38, background='#FFFFFF', fieldbackground='#FFFFFF', borderwidth=0)
    style.configure('Treeview.Heading', font=('Segoe UI', 11, 'bold'), padding=(12, 10), background='#E8EEF5')
    style.map('Treeview', background=[('selected', NAVY)], foreground=[('selected', '#FFFFFF')])
    style.configure('TNotebook', background=GROUND, borderwidth=0)
    style.configure('TNotebook.Tab', padding=(18, 9), font=('Segoe UI', 11, 'bold'), background='#E2E7EF', foreground=INK)
    style.map('TNotebook.Tab', background=[('selected', '#FFFFFF'), ('active', '#EDF3FF')], foreground=[('selected', NAVY)])


class Choice(ttk.Combobox):
    def __init__(self, parent, options, selected=None, **kwargs):
        self.options = list(options)
        super().__init__(parent, values=[label for _, label in self.options], state='readonly', **kwargs)
        index = next((i for i, (key, _) in enumerate(self.options) if key == selected), 0)
        if self.options:
            self.current(index)
        self.bind('<MouseWheel>', self._wheel)

    def _wheel(self, event):
        """Scroll the surrounding form; ttk would silently change the selected value."""
        form = self.winfo_toplevel()
        if isinstance(form, Form):
            form.scroll(event)
        return 'break'

    def value(self):
        index = self.current()
        if index < 0 or index >= len(self.options):
            raise ValueError('Vui lòng chọn một giá trị trong danh sách.')
        return self.options[index][0]


class DataTable(ttk.Frame):
    def __init__(self, parent, columns, rows, height=12):
        super().__init__(parent)
        self.rows = {str(i): row for i, row in enumerate(rows)}
        keys = [key for key, _, _ in columns]
        self.tree = ttk.Treeview(self, columns=keys, show='headings', height=height, selectmode='browse')
        for key, title, width in columns:
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, minwidth=80, stretch=True)
        for iid, row in self.rows.items():
            self.tree.insert('', 'end', iid=iid, values=[row.get(key, '') if row.get(key) is not None else 'Chưa có' for key in keys])
        self.tree.grid(row=0, column=0, sticky='nsew')
        ttk.Scrollbar(self, orient='vertical', command=self.tree.yview).grid(row=0, column=1, sticky='ns')
        vertical = self.grid_slaves(row=0, column=1)[0]
        self.tree.configure(yscrollcommand=vertical.set)
        horizontal = ttk.Scrollbar(self, orient='horizontal', command=self.tree.xview)
        horizontal.grid(row=1, column=0, sticky='ew')
        self.tree.configure(xscrollcommand=horizontal.set)
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)

    def selected(self):
        selection = self.tree.selection()
        if not selection:
            raise ValueError('Chọn một dòng trong bảng trước khi thực hiện.')
        return self.rows[selection[0]]


class Form(tk.Toplevel):
    """Scrolls at small desktop sizes; save/cancel stay visible."""
    def __init__(self, parent, title, on_submit, submit_label='Lưu', note='', on_cancel=None):
        super().__init__(parent)
        self.title(title)
        self.geometry(f"760x{min(740,parent.winfo_screenheight()-100)}")
        self.minsize(620, 480)
        self.transient(parent)
        self.configure(bg=GROUND)
        self.fields = {}
        self.initial = {}
        self.on_submit = on_submit
        self.on_cancel = on_cancel
        self.protocol('WM_DELETE_WINDOW', self.request_close)
        ttk.Label(self, text=title, font=('Segoe UI', 19, 'bold')).pack(anchor='w', padx=24, pady=(20, 8))
        if note:
            ttk.Label(self, text=note, style='Subtitle.TLabel', wraplength=680).pack(anchor='w', padx=24, pady=(0, 12))
        footer = ttk.Frame(self, padding=(24, 12))
        footer.pack(side='bottom', fill='x')
        self.submit = ttk.Button(footer, text=submit_label, style='Primary.TButton', command=self.save)
        self.submit.pack(side='right')
        ttk.Button(footer, text='Hủy', command=self.request_close).pack(side='right', padx=8)
        self.feedback = ttk.Label(footer, text='', wraplength=400)
        self.feedback.pack(side='left', fill='x', expand=True)
        area = ttk.Frame(self)
        area.pack(fill='both', expand=True, padx=24)
        self.canvas = tk.Canvas(area, bg=GROUND, highlightthickness=0)
        scrollbar = ttk.Scrollbar(area, orient='vertical', command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side='right', fill='y')
        self.canvas.pack(side='left', fill='both', expand=True)
        self.body = ttk.Frame(self.canvas, padding=(0, 0, 14, 16))
        self.window = self.canvas.create_window((0, 0), window=self.body, anchor='nw')
        self.body.bind('<Configure>', lambda _: self.canvas.configure(scrollregion=self.canvas.bbox('all')))
        self.canvas.bind('<Configure>', lambda e: self.canvas.itemconfigure(self.window, width=e.width))
        self.bind('<MouseWheel>', lambda e: self.scroll(e) if not isinstance(e.widget, (tk.Text, tk.Listbox)) else None)
        self.bind('<Escape>', lambda _: self.request_close())
        self.bind('<Control-Return>', lambda _: self.save())
        self.after_idle(lambda: self.grab_set() if self.winfo_viewable() else None)

    def scroll(self, event):
        self.canvas.yview_scroll(-int(event.delta / 120), 'units')

    def _read(self, key):
        try:
            return self.fields[key][1]()
        except ValueError:
            return None

    def dirty(self):
        return any(self._read(key) != value for key, value in self.initial.items())

    def request_close(self):
        """Every way out except a successful save; typed work is never dropped silently."""
        if self.dirty() and not messagebox.askyesno('Đóng cửa sổ', 'Bỏ nội dung đang soạn?', parent=self):
            return
        self.destroy()
        if self.on_cancel:
            self.on_cancel()

    def field(self, key, label, value='', options=None, multiline=False, password=False, multiple=False, boolean=False):
        ttk.Label(self.body, text=label).pack(anchor='w', pady=(12, 5))
        if options is not None and multiple:
            outer = ttk.Frame(self.body)
            outer.pack(fill='x')
            widget = tk.Listbox(outer, selectmode='extended', exportselection=False, height=min(7, max(3, len(options))),
                                bg='white', fg=INK, selectbackground=NAVY, selectforeground='white', font=('Segoe UI', 11), activestyle='dotbox')
            widget.options = list(options)
            for _, text in options:
                widget.insert('end', text)
            widget.pack(side='left', fill='both', expand=True)
            scroll = ttk.Scrollbar(outer, command=widget.yview)
            scroll.pack(side='right', fill='y')
            widget.configure(yscrollcommand=scroll.set)
            horizontal = ttk.Scrollbar(self.body, orient='horizontal', command=widget.xview)
            horizontal.pack(fill='x')
            widget.configure(xscrollcommand=horizontal.set)
            for i, (identifier, _) in enumerate(options):
                if identifier in (value or []):
                    widget.selection_set(i)
            getter = lambda: [widget.options[i][0] for i in widget.curselection()]
        elif options is not None:
            widget = Choice(self.body, options, selected=value)
            widget.pack(fill='x')
            getter = widget.value
        elif boolean:
            variable = tk.BooleanVar(self, value=bool(value))
            widget = ttk.Checkbutton(self.body, text='Bật', variable=variable)
            widget.pack(anchor='w')
            getter = variable.get
        elif multiline:
            widget = tk.Text(self.body, height=4, wrap='word', font=('Segoe UI', 11), padx=8, pady=8, bg='white', fg=INK, insertbackground=INK, undo=True)
            widget.insert('1.0', str(value))
            widget.pack(fill='x')
            def traverse(event, backward=False):
                target = event.widget.tk_focusPrev() if backward else event.widget.tk_focusNext()
                if target is not None:
                    target.focus_set()
                return 'break'
            widget.bind('<Tab>', traverse)
            widget.bind('<Shift-Tab>', lambda event: traverse(event, True))
            widget.bind('<ISO_Left_Tab>', lambda event: traverse(event, True))
            getter = lambda: widget.get('1.0', 'end-1c')
        else:
            widget = ttk.Entry(self.body, show='●' if password else '')
            widget.insert(0, str(value))
            widget.pack(fill='x')
            getter = widget.get
        self.fields[key] = (widget, getter)
        self.initial[key] = self._read(key)
        # Tabbing to a lower input scrolls it into view without trapping focus.
        def reveal(_):
            self.update_idletasks()
            height = max(self.body.winfo_height(), 1)
            top = widget.winfo_rooty() - self.body.winfo_rooty()
            self.canvas.yview_moveto(max(0, (top - 50) / height))
        widget.bind('<FocusIn>', reveal, add='+')
        return widget

    def values(self):
        return {key: getter() for key, (_, getter) in self.fields.items()}

    def save(self):
        try:
            self.on_submit(self.values(), self)
        except ValueError as exc:
            self.feedback.configure(text=str(exc))


def text_window(parent, title, content):
    window = tk.Toplevel(parent)
    window.title(title)
    window.geometry('900x700')
    window.minsize(620, 480)
    body = tk.Text(window, wrap='word', padx=24, pady=20, bg='white', fg=INK, font=('Segoe UI', 12), selectbackground=NAVY, selectforeground='white')
    scrollbar = ttk.Scrollbar(window, command=body.yview)
    body.configure(yscrollcommand=scrollbar.set)
    scrollbar.pack(side='right', fill='y')
    body.pack(fill='both', expand=True)
    body.insert('1.0', content)
    body.configure(state='disabled')
    return window
