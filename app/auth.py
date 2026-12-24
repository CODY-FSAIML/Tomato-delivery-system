import hashlib, hmac, os, time, jwt
from fastapi import Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from . import config
from .db import Actor, tx
from .errors import require, ApiError
bearer=HTTPBearer(auto_error=False)

def token(actor):
    return jwt.encode({'sub':actor.id,'role':actor.role,'iat':int(time.time()),'exp':int(time.time())+86400,'iss':'tomato-live'},config.JWT_SECRET,algorithm='HS256')

def current(credentials:HTTPAuthorizationCredentials|None=Depends(bearer)):
    require(credentials is not None,401,'UNAUTHORIZED','Bearer token required')
    try: claims=jwt.decode(credentials.credentials,config.JWT_SECRET,algorithms=['HS256'],issuer='tomato-live',options={'require':['sub','role','exp']})
    except jwt.PyJWTError: raise ApiError(401,'UNAUTHORIZED','Invalid or expired token')
    with tx() as s:
        a=s.get(Actor,claims['sub']); require(a is not None and a.role==claims['role'],401,'UNAUTHORIZED','Unknown actor')
        a.token_expiry=int(claims['exp'])
        return a

def role(a,*roles): require(a.role in roles,403,'FORBIDDEN','Role not permitted')
def rider_access(a,rid): require(a.role=='rider' and a.id==rid,403,'FORBIDDEN','Rider access denied')
def order_access(a,o):
    require(o is not None,404,'NOT_FOUND','Order not found')
    require(a.role=='admin' or (a.role=='customer' and a.id==o.customer_id) or (a.role=='restaurant' and a.id==o.restaurant_id) or (a.role=='rider' and a.id==o.rider_id),403,'FORBIDDEN','Order access denied')

def hash_password(password):
    salt=os.urandom(16); return salt.hex()+':'+hashlib.scrypt(password.encode(),salt=salt,n=16384,r=8,p=1).hex()
def verify_password(password, stored):
    if not stored: return False
    salt,expected=stored.split(':'); return hmac.compare_digest(hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1).hex(),expected)
