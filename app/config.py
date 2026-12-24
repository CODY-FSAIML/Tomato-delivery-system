import os

def flag(name, default='false'):
    return os.getenv(name, default).lower() in {'true','1','yes'}

DATABASE_URL = os.getenv('DATABASE_URL', 'sqlite:///./tomato.db')
if DATABASE_URL.startswith('postgres://'):
    DATABASE_URL = DATABASE_URL.replace('postgres://','postgresql+psycopg://',1)
elif DATABASE_URL.startswith('postgresql://'):
    DATABASE_URL = DATABASE_URL.replace('postgresql://','postgresql+psycopg://',1)
JWT_SECRET = os.getenv('JWT_SECRET') or os.urandom(32).hex()
WEBHOOK_SECRET = os.getenv('WEBHOOK_SECRET') or ('whsec_aiopen_r2_test' if os.getenv('ENABLE_EVAL','').lower()=='true' else '')
ENABLE_EVAL = os.getenv('ENABLE_EVAL','').lower()=='true'
RUN_WORKER = flag('RUN_WORKER','true')
RADIUS_KM = float(os.getenv('DISPATCH_RADIUS_KM','8'))
OFFER_TTL = float(os.getenv('OFFER_TTL_SECONDS','30'))
OFFLINE_SECONDS = 60
POLL_SECONDS = float(os.getenv('WORKER_POLL_SECONDS','0.2'))
RETRY_SECONDS = float(os.getenv('DISPATCH_RETRY_SECONDS','2'))
ETA_SPEED_KMH = float(os.getenv('ETA_SPEED_KMH','20'))

RATE_LIMIT = flag('RATE_LIMIT','true')
BATCH_ROUTES = flag('BATCH_ROUTES')
MAX_DETOUR_KM = float(os.getenv('MAX_DETOUR_KM','2'))
MAX_DELAY_MIN = float(os.getenv('MAX_DELAY_MIN','8'))
SURGE = flag('SURGE')
SURGE_WINDOW = max(0,min(10,float(os.getenv('SURGE_WINDOW','3'))))
