"""Run separately from Streamlit to submit expired sessions after disconnects."""
import argparse
import logging
import time

from learning_repository import Error, expire_due_sessions


def main():
    parser = argparse.ArgumentParser(description="Tự nộp các bài đã hết thời gian.")
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    while True:
        try:
            count = expire_due_sessions()
            if count:
                logging.info("Đã nộp %s bài hết giờ.", count)
        except Error:
            logging.error("Chưa xử lý được bài hết giờ; kiểm tra database và migration.")
            if args.once:
                return 1
        if args.once:
            return 0
        time.sleep(5)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        pass
