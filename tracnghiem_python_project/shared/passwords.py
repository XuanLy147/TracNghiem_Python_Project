"""Password hashing shared by student registration and desktop account management."""
import bcrypt
import hmac


def hash_password(password, minimum_length=6):
    encoded = password.encode("utf-8")
    if len(password) < minimum_length or len(encoded) > 72:
        raise ValueError("Mật khẩu cần ít nhất 6 ký tự và không quá 72 byte UTF-8.")
    return bcrypt.hashpw(encoded, bcrypt.gensalt()).decode("ascii")


def replacement_hash(current, new, stored):
    """Hash for a password its owner is changing; refuses without proof of the old one."""
    if not verify_password(current, stored)[0]:
        raise ValueError("Mật khẩu hiện tại không đúng.")
    if new == current:
        raise ValueError("Mật khẩu mới cần khác mật khẩu hiện tại.")
    return hash_password(new)


def verify_password(password, stored):
    """Returns (valid, needs_upgrade), supporting existing plaintext student rows."""
    encoded = password.encode("utf-8")
    if not stored or len(encoded) > 72:
        return False, False
    if stored.startswith(("$2a$", "$2b$", "$2y$")):
        try:
            return bcrypt.checkpw(encoded, stored.encode("ascii")), False
        except (ValueError, UnicodeError):
            return False, False
    if stored.startswith(("$", "hashed_")):
        return False, False
    return hmac.compare_digest(encoded, stored.encode("utf-8")), True
