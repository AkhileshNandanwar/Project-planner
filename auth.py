"""Minimal authentication helpers using Python's built-in scrypt password hashing."""
import hashlib, hmac, os, secrets
from database import db, rows

ROLES = ['ENTITY_SPOC','INTERNAL_VIEWER','INTERNAL_MANAGER','SYSTEM_ADMIN']
INTERNAL = {'INTERNAL_VIEWER','INTERNAL_MANAGER','SYSTEM_ADMIN'}

def hash_password(password, salt=None):
    if len(password) < 12:
        raise ValueError('Password must be at least 12 characters.')
    salt = salt or os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return salt.hex()+':'+digest.hex()

def verify_password(password, stored):
    try:
        salt_hex, digest_hex = stored.split(':',1)
        digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), n=2**14, r=8, p=1, dklen=32)
        return hmac.compare_digest(digest.hex(), digest_hex)
    except Exception:
        return False

def user_by_username(username):
    with db() as c:
        result=rows(c,'SELECT * FROM users WHERE username=? COLLATE NOCASE',(username.strip(),))
        if not result: return None
        u=result[0]
        u['entities']=[r[0] for r in c.execute('SELECT entity FROM user_entities WHERE user_id=? ORDER BY entity',(u['id'],))]
        return u

def authenticate(username,password):
    u=user_by_username(username)
    if not u or not u['active'] or not verify_password(password,u['password_hash']): return None
    return {k:u[k] for k in ('id','username','full_name','email','role','must_change_password','entities')}

def has_users():
    with db() as c: return c.execute('SELECT 1 FROM users LIMIT 1').fetchone() is not None

def create_user(username,full_name,email,password,role,entities=()):
    username=username.strip(); full_name=full_name.strip()
    if not username or not full_name: raise ValueError('Username and full name are required.')
    if role not in ROLES: raise ValueError('Invalid role.')
    if role=='ENTITY_SPOC' and not entities: raise ValueError('Assign at least one entity to an SPOC.')
    with db(True) as c:
        uid=c.execute('INSERT INTO users(username,full_name,email,password_hash,role,must_change_password) VALUES (?,?,?,?,?,0)',
          (username,full_name,email.strip(),hash_password(password),role)).lastrowid
        for e in entities: c.execute('INSERT INTO user_entities(user_id,entity) VALUES (?,?)',(uid,e))
        c.execute('INSERT INTO audit_log(username,action,details) VALUES (?,?,?)',(username,'USER_CREATED',role+'; entities='+','.join(entities)))
    return uid

def reset_password(user_id,password):
    with db(True) as c:
        c.execute('UPDATE users SET password_hash=?,must_change_password=0 WHERE id=?',(hash_password(password),user_id))
        c.execute('INSERT INTO audit_log(username,action,details) SELECT username,?,? FROM users WHERE id=?',('PASSWORD_RESET','Admin reset password',user_id))

def change_password(user_id,password):
    with db(True) as c:
        c.execute('UPDATE users SET password_hash=?,must_change_password=0 WHERE id=?',(hash_password(password),user_id))

def list_users():
    with db() as c:
        us=rows(c,'SELECT id,username,full_name,email,role,active,must_change_password,created_at FROM users ORDER BY username')
        for u in us: u['entities']=[r[0] for r in c.execute('SELECT entity FROM user_entities WHERE user_id=? ORDER BY entity',(u['id'],))]
        return us

def set_user_entities(user_id,entities):
    with db(True) as c:
        c.execute('DELETE FROM user_entities WHERE user_id=?',(user_id,))
        for e in entities:c.execute('INSERT INTO user_entities(user_id,entity) VALUES (?,?)',(user_id,e))

def set_active(user_id,active):
    with db(True) as c:c.execute('UPDATE users SET active=? WHERE id=?',(int(active),user_id))

def log_action(username,action,details=''):
    with db(True) as c:c.execute('INSERT INTO audit_log(username,action,details) VALUES (?,?,?)',(username,action,details))

def audit_entries(limit=200):
    with db() as c:return rows(c,'SELECT * FROM audit_log ORDER BY id DESC LIMIT ?',(limit,))
