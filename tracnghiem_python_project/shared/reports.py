"""Presentation-independent exports and snapshot reading."""
import csv
from io import StringIO


def csv_report(rows):
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(["Lớp", "Tên đăng nhập", "Họ tên", "Trạng thái", "Lượt đã nộp", "Điểm"])
    for row in rows:
        values = [row["class_name"], row["username"], row["full_name"], row["status"], row["completed_count"], row["score"] if row["score"] is not None else ""]
        writer.writerow(["'" + value if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")) else value for value in values])
    return output.getvalue().encode("utf-8-sig")


def result_text(result):
    lines = [result.get('assignment_title') or result['subject_name'],
             f"Điểm: {result['score']} / 10 · Đúng {result['correct']}/{result['total']} · Bỏ trống {result['unanswered']}"]
    for index, q in enumerate(result['details'], 1):
        lines.extend(['', f"Câu {index}. {q['text']}"])
        for i, option in enumerate(q['options']):
            flags = []
            if q['choice'] == i:
                flags.append('Học sinh chọn')
            if q['correct'] == i:
                flags.append('Đáp án đúng')
            lines.append(f"{chr(65+i)}. {option}" + (' — ' + ', '.join(flags) if flags else ''))
        if q['choice'] is None:
            lines.append('Học sinh chưa trả lời.')
        if q.get('original_labels_in_display_order'):
            lines.append('Ký hiệu đề gốc → lượt làm: ' + '; '.join(f'{old} → {chr(65+i)}' for i, old in enumerate(q['original_labels_in_display_order'])))
        lines.extend(['Lời giải: ' + q.get('explanation', 'Chưa có'), 'Nguồn: ' + q.get('source_reference', 'Chưa ghi')])
    return '\n'.join(lines)
