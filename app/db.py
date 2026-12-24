from contextlib import contextmanager
from sqlalchemy import create_engine, event, text, String, Integer, Float, Boolean, ForeignKey, UniqueConstraint, CheckConstraint, Index, JSON, Numeric
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from . import config
import time, uuid, os
from sqlalchemy.engine import make_url
from decimal import Decimal

def uid(): return str(uuid.uuid4())
def now(): return time.time()

url = make_url(config.DATABASE_URL)
if url.get_backend_name() == "sqlite":
    options = dict(connect_args={"check_same_thread": False, "timeout": 30})
else:
    if url.host not in {"localhost", "127.0.0.1", "db"}:
        if url.query.get("sslmode") not in {"verify-ca", "verify-full"}:
            url = url.update_query_dict({"sslmode": "require"})
    options = dict(pool_size=max(1, min(10, int(os.getenv("DB_POOL_SIZE", "5")))),
                   max_overflow=1, pool_timeout=8, pool_recycle=600,
                   connect_args={"connect_timeout": 5, "prepare_threshold": None})
engine = create_engine(url, pool_pre_ping=True, hide_parameters=True, **options)
if engine.dialect.name == "postgresql":
    @event.listens_for(engine, "connect")
    def configure_session(conn, _):
        conn.autocommit = True
        try:
            with conn.cursor() as cur:
                cur.execute("SET search_path TO public, extensions")
                cur.execute("SET lock_timeout TO '4s'")
                cur.execute("SET statement_timeout TO '15s'")
        finally:
            conn.autocommit = False

SQLITE = engine.dialect.name == 'sqlite'
if SQLITE:
    @event.listens_for(engine,'connect')
    def pragmas(conn, _):
        c=conn.cursor(); c.execute('PRAGMA journal_mode=WAL'); c.execute('PRAGMA foreign_keys=ON'); c.execute('PRAGMA busy_timeout=30000'); c.close()
Session = sessionmaker(engine, expire_on_commit=False)
class Base(DeclarativeBase): pass

class Actor(Base):
    __tablename__='actors'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    role: Mapped[str]=mapped_column(String(16),index=True)
    email: Mapped[str|None]=mapped_column(String(250),unique=True,nullable=True)
    password_hash: Mapped[str|None]=mapped_column(String(300),nullable=True)
    capacity: Mapped[int]=mapped_column(Integer,default=0)
    active: Mapped[int]=mapped_column(Integer,default=0)
    reserved: Mapped[int]=mapped_column(Integer,default=0)
    lat: Mapped[float|None]=mapped_column(Float,nullable=True)
    lng: Mapped[float|None]=mapped_column(Float,nullable=True)
    __table_args__=(CheckConstraint('active >= 0 AND reserved >= 0 AND active + reserved <= capacity',name='valid_capacity'),)

class Location(Base):
    __tablename__='rider_locations'
    rider_id: Mapped[str]=mapped_column(ForeignKey('actors.id'),primary_key=True)
    lat: Mapped[float]=mapped_column(Float)
    lng: Mapped[float]=mapped_column(Float)
    seen_at: Mapped[float]=mapped_column(Float,index=True)
    __table_args__=(Index('ix_location_lat_lng','lat','lng'),)

class Order(Base):
    __tablename__='orders'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    customer_id: Mapped[str]=mapped_column(ForeignKey('actors.id'),index=True)
    restaurant_id: Mapped[str]=mapped_column(ForeignKey('actors.id'),index=True)
    rider_id: Mapped[str|None]=mapped_column(ForeignKey('actors.id'),nullable=True,index=True)
    status: Mapped[str]=mapped_column(String(16),default='PLACED',index=True)
    total: Mapped[Decimal]=mapped_column(Numeric(14,2))
    paid: Mapped[bool]=mapped_column(Boolean,default=False)
    items: Mapped[list]=mapped_column(JSON,default=list)
    pickup_lat: Mapped[float]=mapped_column(Float)
    pickup_lng: Mapped[float]=mapped_column(Float)
    delivery_lat: Mapped[float]=mapped_column(Float)
    delivery_lng: Mapped[float]=mapped_column(Float)
    created_at: Mapped[float]=mapped_column(Float,default=now)
    updated_at: Mapped[float]=mapped_column(Float,default=now)
    ready_at: Mapped[float|None]=mapped_column(Float,nullable=True)
    idem_key: Mapped[str]=mapped_column(String(200))
    request_hash: Mapped[str]=mapped_column(String(64))
    __table_args__=(UniqueConstraint('customer_id','idem_key',name='unique_customer_idempotency'),)

class Offer(Base):
    __tablename__='offers'
    id: Mapped[str]=mapped_column(String(36),primary_key=True,default=uid)
    order_id: Mapped[str]=mapped_column(ForeignKey('orders.id'),index=True)
    rider_id: Mapped[str]=mapped_column(ForeignKey('actors.id'),index=True)
    status: Mapped[str]=mapped_column(String(16),default='PENDING')
    created_at: Mapped[float]=mapped_column(Float,default=now)
    expires_at: Mapped[float]=mapped_column(Float)
    __table_args__=(Index('ix_offer_rider_status','rider_id','status'),Index('uq_pending_order','order_id',unique=True,sqlite_where=text("status = 'PENDING'"),postgresql_where=text("status = 'PENDING'")),Index('uq_accepted_order','order_id',unique=True,sqlite_where=text("status = 'ACCEPTED'"),postgresql_where=text("status = 'ACCEPTED'")))

class Job(Base):
    __tablename__='dispatch_jobs'
    order_id: Mapped[str]=mapped_column(ForeignKey('orders.id'),primary_key=True)
    due_at: Mapped[float]=mapped_column(Float,index=True)

class PaymentEvent(Base):
    __tablename__='payment_events'
    id: Mapped[str]=mapped_column(String(200),primary_key=True)
    order_id: Mapped[str]=mapped_column(ForeignKey('orders.id'))
    created_at: Mapped[float]=mapped_column(Float,default=now)

class OrderEvent(Base):
    __tablename__='order_events'
    id: Mapped[int]=mapped_column(Integer,primary_key=True,autoincrement=True)
    order_id: Mapped[str]=mapped_column(ForeignKey('orders.id'),index=True)
    payload: Mapped[dict]=mapped_column(JSON)

@contextmanager
def tx(write=False):
    with Session() as s:
        try:
            if write and SQLITE: s.execute(text('BEGIN IMMEDIATE'))
            yield s
            s.commit()
        except BaseException:
            s.rollback(); raise

def lock(s, model, key):
    return s.get(model,key,with_for_update=True,populate_existing=True)

def init_db():
    # Production uses PostGIS for indexed radius queries. Serialize startup DDL across processes.
    if not SQLITE:
        with engine.begin() as c:
            c.execute(text('SELECT pg_advisory_xact_lock(87231015)'))
            c.execute(text('CREATE EXTENSION IF NOT EXISTS postgis'))
            Base.metadata.create_all(c)
            c.execute(text('CREATE INDEX IF NOT EXISTS ix_rider_geog ON rider_locations USING GIST ((ST_SetSRID(ST_MakePoint(lng, lat),4326)::geography))'))
    else: Base.metadata.create_all(engine)
