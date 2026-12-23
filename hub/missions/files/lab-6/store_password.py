# How the app saves a new password today:
import hashlib
def save_password(user, password):
    db.save(user, hashlib.md5(password.encode()).hexdigest())

# Options for the fix:
#   A  hashlib.sha1(password)                  (faster hash)
#   B  base64.b64encode(password)              (encoding)
#   C  bcrypt.hashpw(password, bcrypt.gensalt())   (slow, salted password hash)
#   D  save the password as plain text so users can recover it
