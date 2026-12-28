"""Tkinter staff app. All database work runs outside the Tk event loop."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

from mysql.connector import Error
from admin_app.services import DesktopService, local_time, login, student_template, whole_number, VN
from admin_app.ui.widgets import Choice, DataTable, Form, text_window, theme, NAVY, GOLD, GROUND
from shared import school, school_import, learning_repository as learning, ai_tutor, repository
from shared.reports import csv_report, result_text


DEFAULT_ADMIN_PASSWORD = '123456'  # Shipped in database/tracnghiem_python2.sql.


def year_name(row):
    return f"{row['start_year']}–{row['start_year'] + 1}"


def staff_destinations(actor):
    school._roles(actor, school.Role.ADMIN, school.Role.TEACHER)
    common = [('classes', 'Lớp học'), ('bank', 'Ngân hàng câu hỏi'), ('assignments', 'Bài đã giao')]
    return ([('students', 'Học sinh'), *common, ('teachers', 'Giáo viên'), ('years', 'Năm học'), ('ai', 'Sử dụng AI')]
            if actor.role is school.Role.ADMIN else common)


class DesktopApp:
    def __init__(self, root, actor=None):
        self.root = root
        self.actor = actor
        self.service = DesktopService(actor) if actor else None
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='school-db')
        self.pending = None
        self.closed = False
        self.dialogs = []
        self.status = tk.StringVar(root, 'Sẵn sàng')
        theme(root)
        root.title('Quản trị local — Hệ thống trắc nghiệm')
        root.protocol('WM_DELETE_WINDOW', self.close)
        if actor:
            self.dashboard()
        else:
            self.login_view()
        root.after(80, self.poll)

    def run(self, work, done, form=None):
        if self.pending:
            self.status.set('Đang xử lý. Vui lòng chờ thao tác hiện tại hoàn tất.')
            return
        self.status.set('Đang tải và kiểm tra dữ liệu…')
        self.root.configure(cursor='watch')
        if form and form.winfo_exists():
            form.submit.configure(state='disabled')
            form.feedback.configure(text='Đang lưu…')
        self.pending = self.executor.submit(work), done, form

    def poll(self):
        if self.closed:
            return
        if self.pending and self.pending[0].done():
            future, done, form = self.pending
            self.pending = None
            self.root.configure(cursor='')
            if form and form.winfo_exists():
                form.submit.configure(state='normal')
                form.feedback.configure(text='')
            try:
                result = future.result()
                self.status.set('Dữ liệu đã được cập nhật.')
                done(result)
            except school.AccessDenied as exc:
                self.status.set('Quyền truy cập đã thay đổi. Tải lại hoặc đăng nhập lại.')
                messagebox.showwarning('Không có quyền', str(exc), parent=form if form and form.winfo_exists() else self.root)
            except (ValueError, LookupError) as exc:
                if isinstance(exc, (KeyError, IndexError)):  # Programming errors, not messages for people.
                    exc = 'Không xử lý được thao tác. Tải lại danh sách rồi thử lại.'
                self.status.set(str(exc))
                if form and form.winfo_exists():
                    form.feedback.configure(text=str(exc))
                else:
                    messagebox.showwarning('Kiểm tra dữ liệu', str(exc), parent=self.root)
            except Error:
                self.status.set('Chưa kết nối hoặc lưu được dữ liệu. Bạn có thể thử lại hoặc đăng xuất.')
                messagebox.showerror('Lỗi database', 'Chưa đọc hoặc lưu được dữ liệu. Kiểm tra MySQL và cấu hình DB_*. Nếu chưa nâng cấp, chạy database/migrate_learning.py.', parent=self.root)
            except (OSError, tk.TclError):
                self.status.set('Chưa đọc/ghi được tệp hoặc cửa sổ đã đóng. Vui lòng thử lại.')
            except Exception:
                self.status.set('Thao tác chưa hoàn tất. Kiểm tra tệp và dữ liệu rồi thử lại.')
                messagebox.showerror('Chưa hoàn tất', 'Không xử lý được thao tác. Kiểm tra định dạng tệp và dữ liệu rồi thử lại.', parent=self.root)
        self.root.after(80, self.poll)

    def action(self, callback):
        if self.pending:
            self.status.set('Đang xử lý. Vui lòng chờ.')
            return
        try:
            callback()
        except (ValueError, school.AccessDenied) as exc:
            messagebox.showwarning('Kiểm tra lựa chọn', str(exc), parent=self.root)
        except OSError:
            messagebox.showerror('Tệp chưa mở được', 'Kiểm tra quyền đọc/ghi và dung lượng tệp.', parent=self.root)

    def button(self, parent, text, callback, primary=False):
        button = ttk.Button(parent, text=text, command=lambda: self.action(callback), style='Primary.TButton' if primary else 'TButton')
        button.pack(side='left', padx=(0, 8), pady=4)
        return button

    def clear(self):
        for child in self.root.winfo_children():
            if isinstance(child, tk.Toplevel):
                child.destroy()
            else:
                child.destroy()

    def login_view(self):
        self.clear()
        self.root.geometry('900x600')
        self.root.minsize(860, 580)
        left = tk.Frame(self.root, bg=NAVY, width=330)
        left.pack(side='left', fill='y')
        left.pack_propagate(False)
        tk.Label(left, text='Hệ thống\ntrắc nghiệm', bg=NAVY, fg='white', font=('Segoe UI', 25, 'bold'), justify='left').pack(anchor='w', padx=32, pady=(72, 30))
        tk.Label(left, text='Quản lý nhà trường\ntrên ứng dụng local.', bg=NAVY, fg='#E1E9F3', font=('Segoe UI', 14), justify='left').pack(anchor='w', padx=32)
        tk.Label(left, text='Học viên làm bài trên web.\nDữ liệu dùng chung MySQL.', bg=NAVY, fg='#E1E9F3', font=('Segoe UI', 11), justify='left').pack(side='bottom', anchor='w', padx=32, pady=38)
        right = ttk.Frame(self.root, padding=(40, 38))
        right.pack(side='right', fill='both', expand=True)
        ttk.Label(right, text='Đăng nhập quản lý', style='Title.TLabel').pack(anchor='w', pady=(0, 8))
        ttk.Label(right, text='Tài khoản quản trị hoặc giáo viên được cấp.', style='Subtitle.TLabel').pack(anchor='w', pady=(0, 22))
        ttk.Label(right, text='Vai trò').pack(anchor='w')
        role = Choice(right, [('admin', 'Quản trị'), ('teacher', 'Giáo viên')])
        role.pack(fill='x', pady=(6, 14))
        ttk.Label(right, text='Tên đăng nhập').pack(anchor='w')
        username = ttk.Entry(right)
        username.pack(fill='x', pady=(6, 14))
        ttk.Label(right, text='Mật khẩu').pack(anchor='w')
        password = ttk.Entry(right, show='●')
        password.pack(fill='x', pady=(6, 18))
        def submit():
            selected_role, name, secret = role.value(), username.get(), password.get()
            def work():
                actor = login(selected_role, name, secret)
                if actor:
                    DesktopService(actor).ready()
                return actor
            def success(actor):
                password.delete(0, 'end')
                if actor is None:
                    self.status.set('Sai tài khoản/mật khẩu hoặc tài khoản đã bị khóa.')
                    return
                self.signed_in(actor, secret)
            self.run(work, success)
        ttk.Button(right, text='Đăng nhập', style='Primary.TButton', command=lambda: self.action(submit)).pack(fill='x')
        password.bind('<Return>', lambda _: self.action(submit))
        username.bind('<Return>', lambda _: password.focus_set())
        ttk.Label(right, textvariable=self.status, style='Subtitle.TLabel', wraplength=440).pack(anchor='w', pady=(18, 0))
        username.focus_set()

    def signed_in(self, actor, secret):
        self.actor, self.service = actor, DesktopService(actor)
        if actor.role is school.Role.ADMIN and secret == DEFAULT_ADMIN_PASSWORD:
            self.clear()
            ttk.Label(self.root, text='Đổi mật khẩu mặc định', style='Title.TLabel').pack(anchor='w', padx=40, pady=(40, 8))
            ttk.Label(self.root, text='Tài khoản quản trị đang dùng mật khẩu mặc định mà ai cũng biết. Đặt mật khẩu mới để tiếp tục.', style='Subtitle.TLabel', wraplength=700).pack(anchor='w', padx=40)
            self.password_form(self.dashboard, current=secret, on_cancel=self.logout)
        else:
            self.dashboard()

    def password_form(self, done, current=None, on_cancel=None):
        def submit(v, f):
            if v['new'] != v['confirm']:
                raise ValueError('Hai mật khẩu mới không khớp.')
            old = v['current'] if current is None else current
            self.save(lambda: school.change_own_password(self.actor, old, v['new']), f, done)
        form = Form(self.root, 'Đổi mật khẩu', submit, 'Lưu mật khẩu mới', 'Mật khẩu tối thiểu 6 ký tự.', on_cancel=on_cancel)
        if current is None:
            form.field('current', 'Mật khẩu hiện tại', password=True)
        form.field('new', 'Mật khẩu mới', password=True)
        form.field('confirm', 'Nhập lại mật khẩu mới', password=True)

    def change_password(self):
        self.password_form(lambda: self.status.set('Đã đổi mật khẩu.'))

    def dashboard(self):
        self.clear()
        self.root.geometry(f"{min(1240, self.root.winfo_screenwidth()-80)}x{min(780, self.root.winfo_screenheight()-100)}")
        self.root.minsize(1040, 680)
        rail = tk.Frame(self.root, width=220, bg=NAVY)
        rail.pack(side='left', fill='y')
        rail.pack_propagate(False)
        tk.Label(rail, text='Hệ thống\ntrắc nghiệm', font=('Segoe UI', 21, 'bold'), bg=NAVY, fg='white', justify='left').pack(anchor='w', padx=22, pady=(20, 20))
        self.nav = {}
        for key, name in staff_destinations(self.actor):
            button = tk.Button(rail, text=name, anchor='w', font=('Segoe UI', 11), bg=NAVY, fg='white', activebackground='#1E3A5F', activeforeground='white', relief='flat', bd=0, padx=22, pady=9, command=lambda k=key: self.action(lambda: self.navigate(k)))
            button.pack(fill='x', pady=2)
            self.nav[key] = button
        account = tk.Frame(rail, bg=NAVY)
        account.pack(side='bottom', fill='x', padx=22, pady=22)
        tk.Label(account, text=self.actor.full_name, wraplength=175, justify='left', bg=NAVY, fg='white', font=('Segoe UI', 11, 'bold')).pack(anchor='w')
        tk.Label(account, text='Quản trị local' if self.service.admin else 'Giáo viên local', bg=NAVY, fg='#D9E4F0', font=('Segoe UI', 10)).pack(anchor='w', pady=(4, 12))
        ttk.Button(account, text='Đổi mật khẩu', command=lambda: self.action(self.change_password)).pack(fill='x', pady=(0, 8))
        ttk.Button(account, text='Đăng xuất', command=lambda: self.action(self.logout)).pack(fill='x')
        shell = ttk.Frame(self.root)
        shell.pack(fill='both', expand=True)
        footer = ttk.Frame(shell, padding=(28, 12))
        footer.pack(side='bottom', fill='x')
        ttk.Label(footer, textvariable=self.status, wraplength=850, style='Subtitle.TLabel').pack(anchor='w')
        self.content = ttk.Frame(shell, padding=28)
        self.content.pack(fill='both', expand=True)
        self.navigate('classes')

    def logout(self):
        self.actor = self.service = None
        self.status.set('Đã đăng xuất. Nhập tài khoản để tiếp tục.')
        self.login_view()

    def navigate(self, key):
        if key not in self.nav:
            raise school.AccessDenied('Chức năng không thuộc quyền tài khoản này.')
        self.view = key
        for name, button in self.nav.items():
            button.configure(bg='#1E3A5F' if name == key else NAVY)
        for widget in self.content.winfo_children():
            widget.destroy()
        getattr(self, key)()

    def header(self, title, subtitle):
        for child in self.content.winfo_children():
            child.destroy()
        title_label = ttk.Label(self.content, text=title, style='Title.TLabel', wraplength=850)
        title_label.pack(anchor='w')
        subtitle_label = ttk.Label(self.content, text=subtitle, style='Subtitle.TLabel', wraplength=850)
        subtitle_label.pack(anchor='w', pady=(6, 18))
        def wrap(event):
            if title_label.winfo_exists():
                title_label.configure(wraplength=max(300,event.width-56))
                subtitle_label.configure(wraplength=max(300,event.width-56))
        self.content.bind('<Configure>', wrap)

    def tools(self):
        row = ttk.Frame(self.content)
        row.pack(fill='x', pady=(0, 12))
        return row

    def table(self, columns, rows, parent=None, height=12, expand=True):
        parent = parent or self.content
        if not rows:
            ttk.Label(parent, text='Chưa có dữ liệu trong danh sách này.', style='Subtitle.TLabel').pack(anchor='w', pady=8)
        table = DataTable(parent, columns, rows, height)
        table.pack(fill='both' if expand else 'x', expand=expand)
        return table

    def form(self, title, callback, label='Lưu', note=''):
        return Form(self.root, title, callback, label, note)

    def save(self, work, form, refresh):
        def done(_):
            if form.winfo_exists():
                form.destroy()
            refresh()
        self.run(work, done, form)

    def confirm(self, title, text, work, done):
        if messagebox.askyesno(title, text, parent=self.root):
            self.run(work, done)

    def classes(self):
        self.header('Lớp học', 'Quản lý lớp theo năm học, xếp học sinh và phân công giảng dạy.')
        self.run(self.service.class_data, self.classes_render)

    def classes_render(self, data):
        rows, years = data
        filters = self.tools()
        year = Choice(filters, [(None, 'Tất cả năm học'), *[(r['school_year_id'], year_name(r)) for r in years]], width=14)
        year.pack(side='left', padx=(0, 10))
        grade = Choice(filters, [(None, 'Tất cả khối'), *[(i, f'Khối {i}') for i in range(6, 13)]], width=11)
        grade.pack(side='left', padx=(0, 10))
        holder = ttk.Frame(self.content)
        holder.pack(fill='both', expand=True)
        current = {}
        def render(_=None):
            for child in holder.winfo_children():
                child.destroy()
            selected = [dict(r, year=year_name(r)) for r in rows if (year.value() is None or r['school_year_id'] == year.value()) and (grade.value() is None or r['grade'] == grade.value())]
            current['table'] = self.table([('class_name','Lớp',150),('grade','Khối',80),('year','Năm học',160),('student_count','Học sinh',100)], selected, holder)
            current['table'].tree.bind('<Double-1>', lambda _: self.action(lambda: self.open_class(current['table'].selected())))
        year.bind('<<ComboboxSelected>>', render)
        grade.bind('<<ComboboxSelected>>', render)
        self.button(filters, 'Mở lớp', lambda: self.open_class(current['table'].selected()), True)
        if self.service.admin:
            def new_class():
                if not years:
                    raise ValueError('Tạo năm học trước khi thêm lớp.')
                form = self.form('Tạo lớp mới', lambda v, f: self.save(lambda: school.create_class(self.actor, v['year'], v['grade'], v['name']), f, self.classes))
                form.field('year', 'Năm học', options=[(r['school_year_id'], year_name(r)) for r in years])
                form.field('grade', 'Khối lớp', options=[(i, str(i)) for i in range(6, 13)])
                form.field('name', 'Tên lớp')
            def remove():
                selected = current['table'].selected()
                self.confirm('Xóa lớp', f"Xóa lớp {selected['class_name']}? Chỉ xóa được lớp chưa có học sinh, phân công và bài giao.", lambda: school.delete_class(self.actor, selected['class_id']), lambda _: self.classes())
            self.button(filters, 'Tạo lớp', new_class)
            self.button(filters, 'Xóa lớp', remove)
        self.button(filters, 'Tải lại', self.classes)
        render()

    def open_class(self, row):
        self.header(row['class_name'], f"Khối {row['grade']} · Năm học {year_name(row)}")
        tools = self.tools()
        self.button(tools, 'Danh sách lớp', self.classes)
        self.button(tools, 'Tải lại', lambda: self.open_class(row))
        self.run(lambda: self.service.roster_data(row['class_id']), lambda data: self.class_render(row, data))

    def class_render(self, row, data):
        roster, teaching, teachers, subjects = data
        tabs = ttk.Notebook(self.content)
        tabs.pack(fill='both', expand=True)
        students = ttk.Frame(tabs, padding=14)
        staff = ttk.Frame(tabs, padding=14)
        tabs.add(students, text=f'Học sinh ({len(roster)})')
        tabs.add(staff, text='Phân công giảng dạy')
        if self.service.admin:
            tools = ttk.Frame(students)
            tools.pack(fill='x', pady=(0, 12))
            self.button(tools, 'Xếp học sinh', lambda: self.enroll(row))
            self.button(tools, 'Nhập Excel', lambda: self.import_students(row))
            self.button(tools, 'Tải mẫu Excel', self.export_template)
            self.button(tools, 'Chuyển lớp', lambda: self.transfer(row, pupils.selected()))
            def unenroll():
                pupil = pupils.selected()
                self.confirm('Gỡ khỏi lớp', f"Gỡ {pupil['full_name']} khỏi lớp {row['class_name']}? Học sinh sẽ không còn thấy bài của lớp này. Tài khoản vẫn được giữ.", lambda: school.unenroll_student(self.actor, row['class_id'], pupil['student_id']), lambda _: self.open_class(row))
            self.button(tools, 'Gỡ khỏi lớp', unenroll)
        pupils = self.table([('student_id','Mã',80),('username','Tên đăng nhập',220),('full_name','Họ tên',350)], roster, students)
        actions = ttk.Frame(staff)
        actions.pack(fill='x', pady=(0, 12))
        table = self.table([('subject_name','Môn học',250),('full_name','Giáo viên',350)], teaching, staff)
        if self.service.admin:
            def assign():
                if not subjects or not any(t['is_active'] for t in teachers):
                    raise ValueError('Cần môn học và giáo viên đang hoạt động trước khi phân công.')
                form = self.form('Phân công giảng dạy', lambda v, f: self.save(lambda: school.assign_teacher(self.actor, row['class_id'], v['subject'], v['teacher']), f, lambda: self.open_class(row)))
                form.field('subject', 'Môn học', options=[(s['subject_id'], s['subject_name']) for s in subjects])
                form.field('teacher', 'Giáo viên', options=[(t['teacher_id'], t["full_name"] + ' · ' + t['username']) for t in teachers if t['is_active']])
            def revoke():
                selected = table.selected()
                if messagebox.askyesno('Thu hồi phân công', 'Thu hồi phân công đã chọn? Giáo viên sẽ mất quyền tương ứng ở thao tác tiếp theo.', parent=self.root):
                    self.run(lambda: school.unassign_teacher(self.actor, row['class_id'], selected['subject_id'], selected['teacher_id']), lambda _: self.open_class(row))
            self.button(actions, 'Thêm phân công', assign, True)
            self.button(actions, 'Thu hồi phân công', revoke)

    def transfer(self, row, pupil):
        def choose(data):
            others = [c for c in data[0] if c['school_year_id'] == row['school_year_id'] and c['class_id'] != row['class_id']]
            if not others:
                raise ValueError('Chưa có lớp khác trong cùng năm học để chuyển đến.')
            form = self.form('Chuyển lớp · ' + pupil['full_name'], lambda v, f: self.save(lambda: school.transfer_student(self.actor, pupil['student_id'], row['class_id'], v['target']), f, lambda: self.open_class(row)), 'Chuyển lớp',
                             'Học sinh sẽ không còn thấy bài và kết quả của lớp cũ. Giáo viên vẫn xem được điểm cũ trong báo cáo.')
            form.field('target', 'Lớp mới', options=[(c['class_id'], f"{c['class_name']} · Khối {c['grade']}") for c in others])
        self.run(self.service.class_data, choose)

    def enroll(self, row):
        window = tk.Toplevel(self.root)
        window.title('Xếp học sinh vào ' + row['class_name'])
        window.geometry('820x580')
        body = ttk.Frame(window, padding=20)
        body.pack(fill='both', expand=True)
        ttk.Label(body, text='Tìm theo họ tên hoặc tên đăng nhập (ít nhất 2 ký tự)').pack(anchor='w')
        tools = ttk.Frame(body)
        tools.pack(fill='x', pady=12)
        entry = ttk.Entry(tools)
        entry.pack(side='left', fill='x', expand=True, padx=(0, 12))
        holder = ttk.Frame(body)
        holder.pack(fill='both', expand=True)
        def found(rows):
            if not window.winfo_exists():
                return
            for child in holder.winfo_children():
                child.destroy()
            buttons = ttk.Frame(holder)
            buttons.pack(fill='x', pady=(0, 8))
            table = self.table([('username','Tên đăng nhập',200),('full_name','Họ tên',340)], rows, holder)
            def commit():
                selected = table.selected()
                self.run(lambda: school.enroll_student(self.actor, row['class_id'], selected['student_id']), lambda _: (window.destroy(), self.open_class(row)))
            self.button(buttons, 'Xếp vào lớp', commit, True)
        def search():
            term = entry.get()
            self.run(lambda: school.find_students(self.actor, term), found)
        self.button(tools, 'Tìm', search)

    def export_template(self):
        path = filedialog.asksaveasfilename(parent=self.root, defaultextension='.xlsx', initialfile='mau_hoc_sinh.xlsx', filetypes=[('Excel', '*.xlsx')])
        if path:
            Path(path).write_bytes(student_template())
            self.status.set('Đã lưu mẫu Excel: username, full_name, password.')

    def import_students(self, row):
        path = filedialog.askopenfilename(parent=self.root, filetypes=[('Excel', '*.xlsx')])
        if not path:
            return
        if Path(path).stat().st_size > 5 * 1024 * 1024:
            raise ValueError('Tệp tối đa 5 MB.')
        data = Path(path).read_bytes()
        def preview(rows):
            window = tk.Toplevel(self.root)
            window.title('Xem trước nhập học sinh — ' + row['class_name'])
            window.geometry('1000x600')
            body = ttk.Frame(window, padding=20)
            body.pack(fill='both', expand=True)
            ttk.Label(body, text='Mật khẩu được ẩn. Chỉ ghi khi tất cả các dòng hợp lệ.', style='Subtitle.TLabel').pack(anchor='w', pady=(0, 12))
            shown = [dict(r, error='; '.join(r['errors']) or 'Hợp lệ') for r in rows]
            table = self.table([('row','Dòng',65),('username','Tên đăng nhập',180),('full_name','Họ tên',220),('action','Thao tác',230),('error','Kết quả kiểm tra',300)], shown, body)
            def detail():
                selected = table.selected()
                text_window(window, 'Chi tiết dòng', '\n'.join(str(selected[k]) for k in ('row','username','full_name','action','error')))
            footer = ttk.Frame(body)
            footer.pack(fill='x', pady=(12, 0))
            self.button(footer, 'Xem chi tiết dòng', detail)
            def commit():
                def done(result):
                    window.destroy()
                    self.open_class(row)
                    self.status.set(f"Đã tạo {result['created']} tài khoản, xếp {result['enrolled']} học sinh; {result['unchanged']} đã ở lớp.")
                self.run(lambda: school_import.import_students(self.actor, row['class_id'], data), done)
            button = self.button(footer, 'Nhập danh sách đã kiểm tra', commit, True)
            if any(r['errors'] for r in rows):
                button.configure(state='disabled')
        self.run(lambda: school_import.preview_import(self.actor, row['class_id'], data), preview)

    def years(self):
        self.header('Năm học', 'Giữ riêng lớp và lịch sử ghi danh của từng năm học.')
        def render(rows):
            tools = self.tools()
            def create():
                def submit(v, f):
                    start = whole_number(v['start'], 'Năm bắt đầu cần là số, ví dụ 2026.')
                    self.save(lambda: school.create_school_year(self.actor, start), f, self.years)
                form = self.form('Thêm năm học', submit)
                form.field('start', 'Năm bắt đầu', datetime.now(VN).year)
            self.button(tools, 'Thêm năm học', create, True)
            self.button(tools, 'Tải lại', self.years)
            self.table([('school_year_id','Mã',100),('label','Năm học',400)], [dict(r, label=year_name(r)) for r in rows])
        self.run(lambda: school.school_years(self.actor), render)

    def teachers(self):
        self.header('Giáo viên', 'Cấp tài khoản local; phân công môn và lớp tại chi tiết lớp học.')
        def render(rows):
            tools = self.tools()
            table = self.table([('username','Tên đăng nhập',220),('full_name','Họ tên',350),('state','Trạng thái',150)], [dict(r, state='Hoạt động' if r['is_active'] else 'Đã khóa') for r in rows])
            def create():
                def submit(v, f):
                    if v['password'] != v['confirm']:
                        raise ValueError('Hai mật khẩu không khớp.')
                    self.save(lambda: school.create_teacher(self.actor, v['username'], v['password'], v['name']), f, self.teachers)
                form = self.form('Tạo tài khoản giáo viên', submit)
                form.field('name','Họ tên')
                form.field('username','Tên đăng nhập')
                form.field('password','Mật khẩu ban đầu',password=True)
                form.field('confirm','Nhập lại mật khẩu',password=True)
            def toggle():
                row = table.selected()
                if messagebox.askyesno('Cập nhật giáo viên', ('Khóa' if row['is_active'] else 'Mở khóa') + ' tài khoản ' + row['username'] + '?', parent=self.root):
                    self.run(lambda: school.set_teacher_active(self.actor, row['teacher_id'], not row['is_active']), lambda _: self.teachers())
            self.button(tools, 'Tạo giáo viên', create, True)
            def reset():
                row = table.selected()
                def submit(v, f):
                    if v['password'] != v['confirm']:
                        raise ValueError('Hai mật khẩu không khớp.')
                    self.save(lambda: school.reset_teacher_password(self.actor, row['teacher_id'], v['password']), f, self.teachers)
                form = self.form('Đặt lại mật khẩu · ' + row['username'], submit, note='Báo mật khẩu mới cho giáo viên và nhắc họ đổi lại sau khi đăng nhập.')
                form.field('password','Mật khẩu mới',password=True)
                form.field('confirm','Nhập lại mật khẩu',password=True)
            self.button(tools, 'Khóa / mở khóa', toggle)
            self.button(tools, 'Đặt lại mật khẩu', reset)
            self.button(tools, 'Tải lại', self.teachers)
        self.run(lambda: school.teachers(self.actor), render)

    def students(self, term=''):
        self.header('Học sinh', 'Quản lý tài khoản; xếp lớp và nhập danh sách Excel tại Lớp học. Tối đa 500 kết quả.')
        def render(rows):
            tools = self.tools()
            ttk.Label(tools, text='Tìm học sinh').pack(side='left', padx=(0,8))
            search = ttk.Entry(tools, width=22)
            search.insert(0, term)
            search.pack(side='left', padx=(0, 8))
            self.button(tools, 'Tìm', lambda: self.students(search.get()))
            self.button(tools, 'Tải lại', self.students)
            actions = self.tools()
            table = self.table([('student_id','Mã',90),('username','Tên đăng nhập',240),('full_name','Họ tên',400)], rows)
            def edit(row=None):
                row = row or {}
                form = self.form('Sửa học sinh' if row else 'Thêm học sinh', lambda v, f: self.save(lambda: self.service.save_student(row.get('student_id'), v['username'], v['name'], v['password']), f, self.students), note='Để trống mật khẩu nếu giữ mật khẩu cũ.' if row else 'Mật khẩu tối thiểu 6 ký tự, tối đa 72 byte UTF-8.')
                form.field('username','Tên đăng nhập',row.get('username',''))
                form.field('name','Họ tên',row.get('full_name',''))
                form.field('password','Mật khẩu mới' if row else 'Mật khẩu',password=True)
            def delete():
                row = table.selected()
                if messagebox.askyesno('Xóa học sinh', f"Xóa tài khoản {row['username']}? Tài khoản có ghi danh/bài làm sẽ được giữ để bảo toàn lịch sử.", parent=self.root):
                    self.run(lambda: self.service.delete_student(row['student_id']), lambda _: self.students())
            self.button(actions, 'Thêm học sinh', edit, True)
            self.button(actions, 'Sửa', lambda: edit(table.selected()))
            self.button(actions, 'Lịch sử tự luyện', lambda: self.practice_history(table.selected(), term))
            self.button(actions, 'Xóa', delete)
        self.run(lambda: self.service.students(term), render)

    def practice_history(self, student, term=''):
        def render(rows):
            self.header('Lịch sử tự luyện · ' + student['full_name'], 'Các bài tự luyện đã nộp, mới nhất trước. Điểm bài giao theo lớp xem tại Bài đã giao.')
            tools = self.tools()
            self.button(tools, 'Danh sách học sinh', lambda: self.students(term))
            self.button(tools, 'Tải lại', lambda: self.practice_history(student, term))
            if not rows:
                ttk.Label(self.content, text='Học sinh chưa nộp bài tự luyện nào.').pack(anchor='w', pady=20)
                return
            def show():
                row = table.selected()
                self.run(lambda: self.service.practice_result(student['student_id'], row['attempt_id']), lambda result: text_window(self.root, 'Bài làm — ' + student['full_name'], result_text(result)))
            self.button(tools, 'Xem bài làm', show, True)
            table = self.table([('subject_name','Môn học',220),('level','Mức độ',115),('right','Số câu đúng',130),('points','Điểm',80),('date','Nộp lúc',170)], rows)
        self.run(lambda: self.service.practice_history(student['student_id']), render)

    def bank(self):
        self.header('Ngân hàng câu hỏi', 'Soạn và duyệt theo môn, khối, chương và chủ đề; bài đã giao giữ bản lưu cũ.')
        self.run(self.service.scope, self.bank_scope)

    def bank_scope(self, scope):
        tools = self.tools()
        if self.service.admin:
            def subject_form():
                form = self.form('Thêm môn học', lambda v, f: self.save(lambda: school.create_subject(self.actor, v['name']), f, self.bank))
                form.field('name','Tên môn học')
            def rename():
                if not scope:
                    raise ValueError('Chưa có môn học để sửa.')
                form = self.form('Sửa tên môn học', lambda v, f: self.save(lambda: school.rename_subject(self.actor, v['subject'], v['name']), f, self.bank), note='Câu hỏi, bài giao và điểm của môn được giữ nguyên.')
                form.field('subject', 'Môn học', options=[(s['subject_id'], s['subject_name']) for s, _ in scope])
                form.field('name', 'Tên mới')
            def remove():
                if not scope:
                    raise ValueError('Chưa có môn học để xóa.')
                names = {s['subject_id']: s['subject_name'] for s, _ in scope}
                def submit(v, f):
                    if messagebox.askyesno('Xóa môn học', f"Xóa môn {names[v['subject']]}? Thao tác này không hoàn tác được.", parent=f):
                        self.save(lambda: school.delete_subject(self.actor, v['subject']), f, self.bank)
                form = self.form('Xóa môn học', submit, 'Xóa môn', 'Chỉ xóa được môn chưa có câu hỏi, chủ đề, phân công, bài giao và kết quả.')
                form.field('subject', 'Môn học', options=list(names.items()))
            self.button(tools, 'Thêm môn', subject_form)
            self.button(tools, 'Sửa tên môn', rename)
            self.button(tools, 'Xóa môn', remove)
            self.button(tools, 'Câu hỏi tự luyện / Excel', self.legacy_bank)
        self.button(tools, 'Tải lại', self.bank)
        if not scope:
            ttk.Label(self.content, text='Chưa có môn được phân công. Liên hệ quản trị.').pack(anchor='w')
            return
        filters = self.tools()
        subject = Choice(filters, [(s['subject_id'], s['subject_name']) for s, _ in scope])
        subject.pack(side='left', padx=(0, 10))
        grade = Choice(filters, [(g, f'Khối {g}') for g in scope[0][1]], width=12)
        grade.pack(side='left', padx=(0, 10))
        def change(_):
            levels = next(gs for s, gs in scope if s['subject_id'] == subject.value())
            grade.options = [(g, f'Khối {g}') for g in levels]
            grade.configure(values=[label for _, label in grade.options])
            grade.set('')
            if levels:
                grade.current(0)
        subject.bind('<<ComboboxSelected>>', change)
        area = ttk.Frame(self.content)
        area.pack(fill='both', expand=True)
        def load():
            sid, level = subject.value(), grade.value()
            self.run(lambda: learning.topics(self.actor, sid, level), lambda rows: self.bank_topics(area, sid, level, rows))
        self.button(filters, 'Mở chủ đề', load, True)
        ttk.Label(area, text='Chọn môn và khối rồi mở chủ đề để xem câu hỏi.', style='Subtitle.TLabel').pack(anchor='w', pady=20)

    def bank_topics(self, area, subject_id, grade, topics):
        for widget in area.winfo_children():
            widget.destroy()
        tools = ttk.Frame(area)
        tools.pack(fill='x', pady=(0, 12))
        def reload():
            self.run(lambda: learning.topics(self.actor, subject_id, grade), lambda rows: self.bank_topics(area, subject_id, grade, rows))
        def create():
            form = self.form('Thêm chủ đề', lambda v, f: self.save(lambda: learning.create_topic(self.actor, subject_id, grade, v['chapter'], v['topic']), f, reload), note=f'Khối {grade}. Chủ đề thuộc môn đang chọn.')
            form.field('chapter','Tên chương')
            form.field('topic','Tên chủ đề')
        self.button(tools, 'Thêm chủ đề', create)
        if not topics:
            ttk.Label(area, text='Chưa có chủ đề. Thêm chủ đề để soạn câu hỏi.').pack(anchor='w')
            return
        topic = Choice(tools, [(r['topic_id'], r['chapter_name'] + ' · ' + r['topic_name']) for r in topics], width=36)
        topic.pack(side='left', padx=8)
        holder = ttk.Frame(area)
        holder.pack(fill='both', expand=True)
        def load():
            topic_id = topic.value()
            self.run(lambda: learning.bank_questions(self.actor, topic_id), lambda rows: self.bank_questions(holder, topic_id, rows, load))
        self.button(tools, 'Xem câu hỏi', load, True)
        self.button(tools, 'Xóa chủ đề', lambda: self.confirm('Xóa chủ đề', 'Xóa chủ đề đang chọn? Chỉ xóa được chủ đề không còn câu hỏi.', (lambda topic_id: lambda: learning.delete_topic(self.actor, topic_id))(topic.value()), lambda _: reload()))

    def bank_questions(self, holder, topic_id, rows, reload):
        for widget in holder.winfo_children():
            widget.destroy()
        tools = ttk.Frame(holder)
        tools.pack(fill='x', pady=(0, 12))
        table = self.table([('question_id','Mã',70),('question_text','Câu hỏi',470),('status','Trạng thái',130),('revision','Phiên bản',95)], [dict(r, status='Đã duyệt' if r['state']=='approved' else 'Bản nháp') for r in rows], holder)
        self.button(tools, 'Soạn câu mới', lambda: self.question_form(topic_id, None, reload), True)
        self.button(tools, 'Xem / sửa', lambda: self.question_form(topic_id, table.selected(), reload))
        def approve():
            q = table.selected()
            self.run(lambda: learning.approve_question(self.actor, q['question_id'], q['revision']), lambda _: reload())
        def remove():
            q = table.selected()
            self.confirm('Xóa câu hỏi', f"Xóa câu #{q['question_id']} khỏi ngân hàng? Bài đã giao vẫn giữ bản lưu của câu này.", lambda: learning.delete_question(self.actor, q['question_id'], q['revision']), lambda _: reload())
        self.button(tools, 'Duyệt câu', approve)
        self.button(tools, 'Xóa câu', remove)
        def copy():
            def choose(old):
                window = tk.Toplevel(self.root)
                window.title('Chọn câu cũ phù hợp chủ đề')
                window.geometry('900x560')
                body = ttk.Frame(window, padding=20)
                body.pack(fill='both', expand=True)
                ttk.Label(body, text='Câu cũ chưa có khối/chủ đề. Kiểm tra và bổ sung lời giải trước khi duyệt.', style='Subtitle.TLabel', wraplength=800).pack(anchor='w', pady=(0, 12))
                selected = self.table([('question_id','Mã',80),('question_content','Câu hỏi',680)], old, body)
                def edit():
                    q = selected.selected()
                    draft = dict(question_text=q['question_content'], options=[q['option_'+k] for k in 'abcd'], correct_index='ABCD'.index(q['correct_option']), difficulty=q['difficulty_level'], explanation='', source_reference=f"Ngân hàng cũ · Câu #{q['question_id']}")
                    window.destroy()
                    self.question_form(topic_id, draft, reload)
                self.button(body, 'Sao chép thành nháp', edit)
            self.run(lambda: learning.legacy_questions_for_topic(self.actor, topic_id), choose)
        self.button(tools, 'Sao chép câu cũ', copy)

    def question_form(self, topic_id, question, refresh):
        q = question or {}
        if q.get('question_id') and not self.service.admin and q['author_teacher_id'] != self.actor.account_id:
            text_window(self.root, 'Chi tiết câu hỏi', '\n'.join([q['question_text'], *[f'{chr(65+i)}. {s}' for i, s in enumerate(q['options'])], 'Đáp án đúng: '+chr(65+q['correct_index']), q['explanation'], q['source_reference']]))
            return
        def submit(v, form):
            args = (v['text'], [v[k] for k in 'ABCD'], v['correct'], v['difficulty'], v['explanation'], v['source'])
            work = (lambda: learning.update_question(self.actor, q['question_id'], q['revision'], *args)) if q.get('question_id') else (lambda: learning.create_question(self.actor, topic_id, *args))
            self.save(work, form, refresh)
        form = self.form('Chỉnh sửa câu hỏi' if q.get('question_id') else 'Soạn câu hỏi', submit, 'Lưu bản nháp', 'Lưu thành nháp và cần duyệt trước khi giao. Bài đã giao giữ bản lưu cũ.')
        form.field('text','Nội dung câu hỏi',q.get('question_text',''),multiline=True)
        for i, key in enumerate('ABCD'):
            form.field(key, 'Lựa chọn '+key, q.get('options',['']*4)[i], multiline=True)
        form.field('correct','Đáp án đúng',q.get('correct_index',0),options=[(i,chr(65+i)) for i in range(4)])
        form.field('difficulty','Mức độ',q.get('difficulty','EASY'),options=list(repository.DIFFICULTIES.items()))
        form.field('explanation','Lời giải',q.get('explanation',''),multiline=True)
        form.field('source','Nguồn học liệu',q.get('source_reference',''))

    def legacy_bank(self):
        self.header('Câu hỏi tự luyện', 'Ngân hàng cũ phục vụ tự luyện trên web; chưa gán khối/chương. Tối đa 500 câu mỗi môn.')
        def subjects_render(subjects):
            tools = self.tools()
            self.button(tools, 'Ngân hàng theo chủ đề', self.bank)
            if not subjects:
                ttk.Label(self.content, text='Thêm môn học trong Ngân hàng câu hỏi trước.').pack(anchor='w')
                return
            choice = Choice(tools, [(r['subject_id'],r['subject_name']) for r in subjects])
            choice.pack(side='left', padx=(0,8))
            holder = ttk.Frame(self.content)
            holder.pack(fill='both', expand=True)
            def load():
                subject_id = choice.value()
                self.run(lambda: self.service.legacy_questions(subject_id), lambda rows: render(subject_id, rows))
            def render(subject_id, rows):
                for widget in holder.winfo_children():
                    widget.destroy()
                actions = ttk.Frame(holder)
                actions.pack(fill='x', pady=(0,12))
                table = self.table([('question_id','Mã',80),('question_content','Nội dung',580),('difficulty_level','Mức độ',130)], rows, holder)
                def edit(q=None):
                    q = q or {}
                    def submit(v,f):
                        self.save(lambda: self.service.save_legacy_question(subject_id,q.get('question_id'),v['text'],[v[k] for k in 'ABCD'],v['correct'],v['difficulty']),f,load)
                    form = self.form('Câu hỏi tự luyện',submit)
                    form.field('text','Nội dung',q.get('question_content',''),multiline=True)
                    for key in 'ABCD':
                        form.field(key,'Lựa chọn '+key,q.get('option_'+key.lower(),''),multiline=True)
                    form.field('correct','Đáp án đúng','ABCD'.index(q.get('correct_option','A')),options=[(i,chr(65+i)) for i in range(4)])
                    form.field('difficulty','Mức độ',q.get('difficulty_level','EASY'),options=list(repository.DIFFICULTIES.items()))
                def import_file():
                    path = filedialog.askopenfilename(parent=self.root,filetypes=[('Excel','*.xlsx')])
                    if path:
                        if Path(path).stat().st_size>5*1024*1024:
                            raise ValueError('Tệp tối đa 5 MB.')
                        data=Path(path).read_bytes()
                        if messagebox.askyesno('Nhập câu hỏi tự luyện','Nhập tệp theo định dạng cũ? Tối đa 100 câu, ghi toàn bộ hoặc rollback nếu lỗi; chưa tự gán khối/chương.',parent=self.root):
                            def imported(result):
                                names=', '.join(f'{name}: {count}' for name,count in result['subjects'].items())
                                messagebox.showinfo('Nhập câu hỏi tự luyện',f"Đã nhập {result['created']} câu"+(f' ({names})' if names else '')+(f", bỏ qua {result['skipped']} câu trùng" if result['skipped'] else '')+'.',parent=self.root)
                                load()
                            self.run(lambda:self.service.import_legacy(data),imported)
                self.button(actions,'Thêm câu',edit,True)
                def remove():
                    q=table.selected()
                    self.confirm('Xóa câu hỏi',f"Xóa câu #{q['question_id']}? Câu đã có trong bài làm của học sinh sẽ được giữ lại.",lambda:self.service.delete_legacy_question(q['question_id']),lambda _:load())
                self.button(actions,'Sửa câu',lambda:edit(table.selected()))
                self.button(actions,'Xóa câu',remove)
                self.button(actions,'Nhập Excel',import_file)
                self.button(actions,'Mẫu Excel',self.legacy_template)
            self.button(tools,'Tải câu hỏi',load,True)
        self.run(lambda:school.allowed_subjects(self.actor),subjects_render)

    def legacy_template(self):
        from openpyxl import Workbook
        path=filedialog.asksaveasfilename(parent=self.root,defaultextension='.xlsx',initialfile='mau_cau_hoi_tu_luyen.xlsx',filetypes=[('Excel','*.xlsx')])
        if path:
            workbook=Workbook()
            workbook.active.append(['subject_id','difficulty_level','question_content','option_a','option_b','option_c','option_d','correct_option'])
            workbook.save(path)
            workbook.close()

    def assignments(self):
        self.header('Bài đã giao', 'Giao bài cho lớp và xem điểm, trạng thái, yêu cầu giải thích của học sinh.')
        def render(rows):
            tools=self.tools()
            now=datetime.now(VN).timestamp()
            table=self.table([('assignment_id','Mã',70),('title','Tên bài',330),('subject_name','Môn học',150),('grade','Khối',75),('state','Trạng thái',110),('close','Đóng bài (VN)',170)], [dict(r,close=datetime.fromtimestamp(r['closes_at'],VN).strftime('%d/%m/%Y %H:%M'),state='Chưa mở' if now<r['opens_at'] else 'Đang mở' if now<r['closes_at'] else 'Đã đóng') for r in rows])
            def extend():
                row=table.selected()
                form=self.form('Gia hạn · '+row['title'],lambda v,f:self.save(lambda:learning.extend_assignment(self.actor,row['assignment_id'],local_time(v['closes'])),f,self.assignments),'Gia hạn','Học sinh đang làm dở giữ hạn nộp cũ; lượt bắt đầu sau khi gia hạn theo giờ đóng mới.')
                form.field('closes','Giờ đóng mới — YYYY-MM-DD HH:MM',datetime.fromtimestamp(row['closes_at'],VN).strftime('%Y-%m-%d %H:%M'))
            def close():
                row=table.selected()
                def closed(count):
                    self.assignments()
                    messagebox.showinfo('Đã đóng bài',f'Đã đóng bài và nộp {count} bài đang làm dở.',parent=self.root)
                self.confirm('Đóng bài sớm',f"Đóng “{row['title']}” ngay bây giờ? Bài đang làm sẽ được nộp với các đáp án đã lưu, và đáp án được công bố cho học sinh. Không mở lại được.",lambda:learning.close_assignment(self.actor,row['assignment_id']),closed)
            def cancel():
                row=table.selected()
                self.confirm('Hủy bài giao',f"Hủy “{row['title']}”? Chỉ hủy được khi chưa có học sinh nào làm. Không hoàn tác được.",lambda:learning.cancel_assignment(self.actor,row['assignment_id']),lambda _:self.assignments())
            self.button(tools,'Giao bài mới',self.publish_scope,True)
            self.button(tools,'Xem báo cáo',lambda:self.open_report(table.selected()))
            self.button(tools,'Gia hạn',extend)
            self.button(tools,'Đóng sớm',close)
            self.button(tools,'Hủy bài giao',cancel)
            self.button(tools,'Tải lại',self.assignments)
        self.run(lambda:learning.staff_assignments(self.actor),render)

    def publish_scope(self):
        def scope_render(scope):
            if not scope:
                raise ValueError('Chưa có môn được phân công. Tạo chủ đề và duyệt câu trước khi giao bài.')
            form=self.form('Chọn nội dung giao bài',lambda v,f:self.publish_topics(v,f),'Chọn chủ đề')
            pairs=[((s['subject_id'],g),s['subject_name']+f' · Khối {g}') for s,grades in scope for g in grades]
            form.field('pair','Môn và khối được phân công',options=pairs)
        self.run(self.service.scope,scope_render)

    def publish_topics(self,values,form):
        subject_id,grade=values['pair']
        def render(topics):
            if not topics:
                raise ValueError('Chưa có chủ đề cho môn/khối này.')
            form.destroy()
            chooser=self.form('Chọn chủ đề và mức độ',lambda v,f:self.publish_questions(subject_id,grade,[r for r in topics if r['topic_id'] in v['topics']],v['difficulty'],f),'Chọn câu hỏi')
            chooser.field('topics','Chương · Chủ đề (giữ Ctrl để chọn nhiều)',[topics[0]['topic_id']],multiple=True,options=[(r['topic_id'],r['chapter_name']+' · '+r['topic_name']) for r in topics])
            chooser.field('difficulty','Mức độ',options=[(None,'Tất cả mức độ'),*repository.DIFFICULTIES.items()])
        self.run(lambda:learning.topics(self.actor,subject_id,grade),render,form)

    def publish_questions(self,subject_id,grade,topics,difficulty,chooser):
        def render(data):
            chooser.destroy()
            questions,classes=data
            now=datetime.now(VN).replace(second=0,microsecond=0)
            def submit(v,f):
                self.save(lambda:self.service.publish(v['title'],v['classes'],v['questions'],v['opens'],v['closes'],v['minutes'],v['attempts'],v['score'],v['release'],v['ai']),f,self.assignments)
            form=self.form('Giao bài cho lớp',submit,'Giao bài','Giữ Ctrl/Shift để chọn nhiều dòng. Chọn các lớp cùng năm học. Ngày giờ theo Việt Nam (UTC+7). Khi công bố trước giờ đóng, học sinh nộp sớm có thể chia sẻ đáp án; với bài kiểm tra, nên chọn Sau giờ đóng bài.')
            form.field('title','Tên bài')
            form.field('classes','Lớp được giao',multiple=True,options=[(c['class_id'],c['class_name']+' · '+year_name(c)) for c in classes])
            form.field('questions','Câu hỏi đã duyệt',value=[q['question_id'] for q in questions[:10]],multiple=True,options=[(q['question_id'],q['label']) for q in questions])
            form.field('opens','Mở bài — YYYY-MM-DD HH:MM',now.strftime('%Y-%m-%d %H:%M'))
            form.field('closes','Đóng bài — YYYY-MM-DD HH:MM',(now+timedelta(days=7)).strftime('%Y-%m-%d %H:%M'))
            form.field('minutes','Thời lượng (1–180 phút)','45')
            form.field('attempts','Số lượt tối đa (1–10)','1')
            form.field('score','Cách lấy điểm',options=[('best','Điểm cao nhất'),('latest','Lượt nộp cuối cùng')])
            form.field('release','Công bố điểm và lời giải',options=[('after_close','Sau giờ đóng bài'),('immediate','Ngay khi học sinh dùng hết lượt')])
            form.field('ai','Cho phép AI sau khi công bố',False,boolean=True)
        self.run(lambda:self.service.publish_options(subject_id,grade,topics,difficulty),render,chooser)

    def open_report(self,row):
        self.header(row['title'],'Báo cáo trong phạm vi được phân công; điểm theo chính sách đã chọn của đề.')
        tools=self.tools()
        self.button(tools,'Danh sách bài',self.assignments)
        self.button(tools,'Tải lại',lambda:self.open_report(row))
        def render(data):
            report,help_rows,feedback=data
            tabs=ttk.Notebook(self.content)
            tabs.pack(fill='both',expand=True)
            grade_tab=ttk.Frame(tabs,padding=14)
            needs_tab=ttk.Frame(tabs,padding=14)
            feedback_tab=ttk.Frame(tabs,padding=14)
            tabs.add(grade_tab,text='Bảng điểm')
            tabs.add(needs_tab,text='Học sinh chưa hiểu')
            tabs.add(feedback_tab,text='Phản ánh AI')
            tools=ttk.Frame(grade_tab)
            tools.pack(fill='x',pady=(0,10))
            rows=report['students']
            table=self.table([('class_name','Lớp',80),('full_name','Học sinh',250),('status','Trạng thái',150),('completed_count','Lượt nộp',90),('score','Điểm',90)],rows,grade_tab)
            def result():
                selected=table.selected()
                if not selected['run_id']:
                    raise ValueError('Học sinh chưa có bài đã nộp.')
                self.run(lambda:learning.staff_result(self.actor,row['assignment_id'],selected['run_id']),lambda r:text_window(self.root,'Bài làm — '+selected['full_name'],result_text(r)))
            def export():
                path=filedialog.asksaveasfilename(parent=self.root,defaultextension='.csv',initialfile=f"bang_diem_{row['assignment_id']}.csv",filetypes=[('CSV','*.csv')])
                if path:
                    # Reload permission and report immediately before export; don't trust an old table.
                    self.run(lambda:csv_report(learning.assignment_report(self.actor,row['assignment_id'])['students']),lambda payload:Path(path).write_bytes(payload))
            self.button(tools,'Xem bài đã nộp',result,True)
            self.button(tools,'Xuất CSV',export)
            self.table([('full_name','Học sinh',240),('question','Câu hỏi',620)],help_rows,needs_tab)
            ft=self.table([('Học sinh','Học sinh',220),('Câu','Câu',70),('Phản ánh','Phản ánh',560)],feedback,feedback_tab)
            self.button(feedback_tab,'Đọc phản ánh',lambda:text_window(self.root,'Phản ánh lời giải AI',str(ft.selected()['Phản ánh'])))
        self.run(lambda:self.service.report(row['assignment_id']),render)

    def ai(self):
        self.header('Sử dụng AI','Thống kê theo ngày UTC. OpenAI được cấu hình tại môi trường máy chủ web học viên.')
        def render(rows):
            tools=self.tools()
            self.button(tools,'Tải lại',self.ai)
            ttk.Label(self.content,text='Bảng này đọc usage dùng chung trong MySQL; trạng thái khóa/model trên máy local không xác định trạng thái AI của web.',style='Subtitle.TLabel',wraplength=850).pack(anchor='w',pady=(0,14))
            self.table([('usage_day','Ngày UTC',160),('requests_count','Yêu cầu',130),('total_tokens','Token đã dùng',180),('reserved_tokens','Token đang xử lý',180)],rows)
        self.run(lambda:ai_tutor.usage_for_admin(self.actor),render)

    def close(self):
        if self.closed:
            return
        self.closed=True
        self.executor.shutdown(wait=False,cancel_futures=True)
        self.root.destroy()
