"""Desktop architecture, credential routing and local view behavior."""
from concurrent.futures import Future
from datetime import datetime
from io import BytesIO
from pathlib import Path
import subprocess
import sys
import threading
import tkinter as tk
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from admin_app.services import DesktopService, login, local_time, student_template, whole_number, VN
from admin_app.ui.desktop import DesktopApp, staff_destinations
from admin_app.ui.widgets import Form
from shared import school
from shared.reports import result_text


class DesktopTests(unittest.TestCase):
    def setUp(self):
        self.admin = school.Account(school.Role.ADMIN, 1, 'admin', 'Quản trị')
        self.teacher = school.Account(school.Role.TEACHER, 2, 'teacher', 'Giáo viên')

    def test_desktop_has_no_streamlit_or_web_path_dependency(self):
        result = subprocess.run([sys.executable, '-B', '-c', "import sys; from admin_app.ui.desktop import DesktopApp; assert 'streamlit' not in sys.modules; assert not any(p.endswith('web_app') for p in sys.path)"], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        for entry in ('admin_app/main.py','run_student_web.py','run_school_web.py'):
            help_result = subprocess.run([sys.executable,'-B',entry,'--help'],cwd=ROOT,capture_output=True)
            self.assertEqual(help_result.returncode,0,help_result.stderr)
            self.assertIn('--migrate',help_result.stdout.decode('utf-8'))

    def test_login_selects_namespace_preserves_password_and_rejects_students(self):
        with patch('shared.school.authenticate_account', return_value=self.admin) as auth:
            self.assertEqual(login('admin',' admin ',' secret '),self.admin)
            auth.assert_called_once_with('admin',' admin ',' secret ')
            with self.assertRaises(school.AccessDenied):
                login('student','student','secret')

    def test_role_navigation_excludes_admin_controls_for_teacher(self):
        teacher = dict(staff_destinations(self.teacher))
        self.assertEqual(set(teacher), {'classes','bank','assignments'})
        self.assertIn('students',dict(staff_destinations(self.admin)))
        with self.assertRaises(school.AccessDenied):
            staff_destinations(school.Account(school.Role.STUDENT,3,'student','Học sinh'))

    def test_local_publish_converts_vietnam_time_and_keeps_policies(self):
        with patch('shared.learning_repository.publish_assignment') as publish:
            DesktopService(self.teacher).publish('Bài kiểm tra',[10],[20], '2026-11-01 08:00','2026-11-01 09:00','45','2','latest','after_close',False)
        args = publish.call_args.args
        self.assertEqual(args[:4], (self.teacher,'Bài kiểm tra',[10],[20]))
        self.assertEqual(args[4],datetime(2026,11,1,8,tzinfo=VN).timestamp())
        self.assertEqual(args[6:],(2700,2,'latest','after_close',False))
        with self.assertRaises(ValueError):
            local_time('01/11/2026')

    def test_start_year_must_be_a_number(self):
        self.assertEqual(whole_number(' 2026 ', 'Năm bắt đầu cần là số, ví dụ 2026.'), 2026)
        with self.assertRaisesRegex(ValueError, 'Năm bắt đầu cần là số, ví dụ 2026'):
            whole_number('2026-2027', 'Năm bắt đầu cần là số, ví dụ 2026.')

    def test_missing_record_message_is_shown_but_internal_lookup_errors_are_not(self):
        self.run_tk('''import time, tkinter as tk
from unittest.mock import patch
from admin_app.ui.desktop import DesktopApp
root=tk.Tk(); root.withdraw(); app=DesktopApp(root)
for error, shown in ((LookupError('Không tìm thấy giáo viên.'),True),(KeyError('internal_key'),False)):
    def work(): raise error
    with patch('admin_app.ui.desktop.messagebox') as box:
        app.run(work,lambda _:None)
        while app.pending: app.poll(); time.sleep(.01)
        text=str(box.mock_calls)
        assert (str(error) in text)==shown and 'internal_key' not in text, text
app.close()
''')

    def test_student_template_has_only_contract_columns_and_no_password_rows(self):
        from openpyxl import load_workbook
        workbook = load_workbook(BytesIO(student_template()),read_only=True)
        try:
            self.assertEqual(list(workbook.active.values),[('username','full_name','password')])
        finally:
            workbook.close()

    def test_report_reads_saved_order_and_unanswered_without_regrading(self):
        snapshot = dict(subject_name='Toán',score=0,correct=0,total=1,unanswered=1,details=[dict(text='Hai cộng ba?',options=['6','5','3','4'],choice=None,correct=1,explanation='2+3=5',source_reference='Học liệu',original_labels_in_display_order=['D','C','A','B'])])
        text = result_text(snapshot)
        self.assertIn('B. 5 — Đáp án đúng',text)
        self.assertIn('Học sinh chưa trả lời',text)
        self.assertIn('C → B',text)

    def test_invalid_publish_inputs_do_not_call_repository(self):
        with patch('shared.learning_repository.publish_assignment') as publish:
            with self.assertRaises(ValueError):
                DesktopService(self.admin).publish('x',[1],[2],'bad','bad','1.5','2','best','immediate',False)
        publish.assert_not_called()

    def test_app_database_job_is_off_tk_thread_and_busy_does_not_submit_twice(self):
        # Tcl interpreters must not be garbage-collected by a later Streamlit
        # script thread in the same discovery process. Keep native tests isolated.
        script = '''import tkinter as tk
import threading
from admin_app.ui.desktop import DesktopApp
root=tk.Tk(); root.withdraw()
app=DesktopApp(root)
main_thread=threading.get_ident()
called=[]
gate=threading.Event()
app.run(lambda:(gate.wait(2),threading.get_ident())[1],called.append)
app.run(lambda:(_ for _ in ()).throw(AssertionError('duplicate')),called.append)
future=app.pending[0]
gate.set()
identifier=future.result(timeout=3)
app.poll()
assert identifier!=main_thread
assert called==[identifier]
app.close()
'''
        child = subprocess.run([sys.executable,'-B','-c',script],cwd=ROOT,capture_output=True,text=True,timeout=15)
        self.assertEqual(child.returncode,0,child.stderr)

    def run_tk(self, script):
        """Tcl stays in its own process; windows stay withdrawn."""
        child = subprocess.run([sys.executable, '-B', '-X', 'utf8', '-c', script], cwd=ROOT, capture_output=True, text=True, encoding='utf-8', timeout=20)
        self.assertEqual(child.returncode, 0, child.stderr)

    def test_mouse_wheel_never_changes_a_choice(self):
        self.run_tk('''import tkinter as tk
from admin_app.ui.widgets import Form, Choice
root=tk.Tk(); root.withdraw()
form=Form(root,'Câu hỏi',lambda v,f:None); form.withdraw()
answer=form.field('correct','Đáp án đúng',1,options=[(i,chr(65+i)) for i in range(4)])
loose=Choice(root,[(1,'a'),(2,'b'),(3,'c')],selected=2); loose.pack()
root.update()
for widget in (answer,loose):
    for delta in (-120,-120,120):
        widget.event_generate('<MouseWheel>',delta=delta); root.update()
assert form.values()['correct']==1, form.values()
assert loose.value()==2, loose.value()
root.destroy()
''')

    def test_closing_a_changed_form_asks_first(self):
        self.run_tk('''import tkinter as tk
from unittest.mock import patch
from admin_app.ui.widgets import Form
root=tk.Tk(); root.withdraw()
cancelled=[]
def build():
    form=Form(root,'Câu hỏi',lambda v,f:None,on_cancel=lambda: cancelled.append(1)); form.withdraw()
    form.field('text','Nội dung','Cũ',multiline=True)
    form.field('name','Tên','A')
    form.field('empty','Trống',options=[])
    form.field('many','Nhiều',[2],options=[(1,'x'),(2,'y')],multiple=True)
    return form
ask='admin_app.ui.widgets.messagebox.askyesno'
form=build()
assert form.dirty() is False
with patch(ask) as question:
    form.request_close()
    question.assert_not_called()
assert not form.winfo_exists() and cancelled==[1]
form=build()
form.fields['name'][0].insert('end','B')
assert form.dirty() is True
with patch(ask,return_value=False) as question:
    form.request_close()
    assert 'Bỏ nội dung đang soạn?' in question.call_args.args
    assert form.winfo_exists() and cancelled==[1]
with patch(ask,return_value=True):
    form.request_close()
assert not form.winfo_exists() and cancelled==[1,1]
form=build(); form.fields['text'][0].insert('1.0','Mới ')
assert form.dirty() is True
form.destroy()
assert cancelled==[1,1], 'a successful save closes without the cancel callback'
root.destroy()
''')

    def test_default_admin_must_change_password_before_anything_else(self):
        self.run_tk('''import time, tkinter as tk
from unittest.mock import patch
from admin_app.ui.desktop import DesktopApp
from admin_app.ui.widgets import Form
from admin_app.services import DesktopService
from shared import school
root=tk.Tk(); root.withdraw()
admin=school.Account(school.Role.ADMIN,1,'admin','admin')
def forms(): return [w for w in root.winfo_children() if isinstance(w,Form)]
def settle(app):
    while app.pending: app.poll(); time.sleep(.01)
with patch.object(DesktopService,'class_data',return_value=([],[])), patch('shared.school.change_own_password') as change:
    app=DesktopApp(root)
    app.signed_in(admin,'123456')
    assert len(forms())==1 and not hasattr(app,'nav'), 'no dashboard before the change'
    forms()[0].request_close()
    assert app.actor is None and not forms(), 'cancelling signs out'
    app.signed_in(admin,'123456')
    form=forms()[0]; form.withdraw()
    form.fields['new'][0].insert(0,'Moi12345'); form.fields['confirm'][0].insert(0,'khac')
    form.save(); settle(app)
    change.assert_not_called()
    form.fields['confirm'][0].delete(0,'end'); form.fields['confirm'][0].insert(0,'Moi12345')
    form.save(); settle(app)
    change.assert_called_once_with(admin,'123456','Moi12345')
    assert set(app.nav)>={'classes','students'} and not forms()
    app.logout()
    app.signed_in(admin,'Moi12345'); settle(app)
    assert not forms() and app.actor==admin
app.close()
''')

    def test_admin_opens_student_history_and_renames_a_subject(self):
        self.run_tk('''import time, tkinter as tk
from tkinter import ttk
from unittest.mock import patch
from admin_app.ui.desktop import DesktopApp
from admin_app.ui.widgets import DataTable, Form
from admin_app.services import DesktopService
from shared import school
root=tk.Tk(); root.withdraw()
admin=school.Account(school.Role.ADMIN,1,'admin','admin')
def every(w):
    for c in w.winfo_children(): yield c; yield from every(c)
def settle():
    while app.pending: app.poll(); time.sleep(.01)
def pick():
    tree=next(w for w in every(root) if isinstance(w,DataTable)).tree; tree.selection_set(tree.get_children()[0])
def press(text):
    next(w for w in every(root) if isinstance(w,ttk.Button) and str(w.cget('text'))==text).invoke(); settle()
row=dict(attempt_id=9,subject_name='Toán',level='Dễ',right='1/3',points='3,33',date='01/06/2026 08:00')
scope=[(dict(subject_id=4,subject_name='Toán'),[6]),(dict(subject_id=5,subject_name='Lý'),[6])]
with patch.object(DesktopService,'class_data',return_value=([],[])), patch.object(DesktopService,'students',return_value=[dict(student_id=7,username='an',full_name='An')]), \\
     patch.object(DesktopService,'practice_history',return_value=[row]) as history, patch.object(DesktopService,'practice_result',return_value={}) as result, \\
     patch('admin_app.ui.desktop.result_text',return_value='BAI LAM'), patch('admin_app.ui.desktop.text_window') as window, \\
     patch.object(DesktopService,'scope',return_value=scope), patch('shared.school.rename_subject') as rename:
    app=DesktopApp(root); app.signed_in(admin,'x'); settle()
    app.students(); settle(); pick(); press('Lịch sử tự luyện')
    history.assert_called_once_with(7)
    pick(); press('Xem bài làm')
    result.assert_called_once_with(7,9)
    assert window.call_args.args[2]=='BAI LAM'
    app.bank(); settle(); press('Sửa tên môn')
    form=next(w for w in root.winfo_children() if isinstance(w,Form)); form.withdraw()
    form.fields['subject'][0].current(1); form.fields['name'][0].insert(0,'Vật lý')
    form.save(); settle()
    rename.assert_called_once_with(admin,5,'Vật lý')
app.close()
''')

    def test_scrollable_question_form_preserves_values_and_fixed_actions(self):
        script = '''import tkinter as tk
from admin_app.ui.widgets import Form
root=tk.Tk(); root.withdraw()
form=Form(root,'Question',lambda values,window:None); form.withdraw()
form.field('text','Content','Two lines\\nContent',multiline=True)
form.field('classes','Class',[2],options=[(1,'6A1'),(2,'6A2')],multiple=True)
form.field('correct','Answer',2,options=[(i,chr(65+i)) for i in range(4)])
assert form.values()==dict(text='Two lines\\nContent',classes=[2],correct=2)
assert form.submit.winfo_exists()
root.deiconify(); form.deiconify(); root.update()
text=form.fields['text'][0]
text.focus_force(); root.update()
text.event_generate('<Tab>'); root.update()
assert form.focus_get()==form.fields['classes'][0], 'Tab must advance from Text'
assert form.values()['text']=='Two lines\\nContent', 'Tab must not insert content'
text.focus_force(); root.update()
previous=text.tk_focusPrev()
text.event_generate('<Shift-Tab>'); root.update()
assert form.focus_get()==previous, 'Shift+Tab must move backward from Text'
root.destroy()
'''
        child = subprocess.run([sys.executable,'-B','-c',script],cwd=ROOT,capture_output=True,text=True,timeout=15)
        self.assertEqual(child.returncode,0,child.stderr)
