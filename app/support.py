"""Grounded tool-backed support; the model only selects an intent, not factual content."""
import os, json, logging
import httpx
from sqlalchemy import select
from .db import tx, Order, Offer, now
from .auth import order_access
from .service import snapshot
log=logging.getLogger(__name__)

def get_order_context(actor,order_id):
    with tx() as s:
        o=s.get(Order,order_id); order_access(actor,o)
        data=snapshot(s,o)
        if o.status=='READY' and not o.rider_id:
            data['last_offer']=s.scalar(select(Offer.status).where(Offer.order_id==o.id).order_by(Offer.created_at.desc()).limit(1))
        return data

def classify_delay(d):
    status=d['status']; elapsed=now()-d['updated_at']
    if status in {'DELIVERED','CANCELLED'}: return 'NONE'
    if not d['paid']: return 'PAYMENT_PENDING'
    if status=='PLACED': return 'RESTAURANT_ACCEPTANCE_PENDING'
    if status=='ACCEPTED': return 'PREPARATION_PENDING'
    if status=='READY' and not d['rider_id']: return 'OFFER_TIMEOUT' if d.get('last_offer')=='EXPIRED' else 'AWAITING_RIDER'
    if d['rider_id'] and not d['rider_online']: return 'RIDER_LOCATION_STALE'
    if status=='READY': return 'AWAITING_PICKUP'
    if status=='PICKED_UP': return 'IN_TRANSIT_CAUSE_UNVERIFIED' if elapsed>1800 else 'IN_TRANSIT'
    return 'UNKNOWN'

TOOL={'type':'function','function':{'name':'get_order_context','description':'Fetch authorized live order data for the current support request.','parameters':{'type':'object','properties':{'intent':{'type':'string','enum':['where','late']}},'required':['intent'],'additionalProperties':False}}}

def ask(actor,order_id,question):
    # Always authorize before any external call; no order/customer data leaves the service.
    data=get_order_context(actor,order_id)
    intent='late' if any(x in question.lower() for x in ('late','delay','slow','taking','why')) else 'where'
    mode='deterministic_tool'
    if os.getenv('OPENAI_API_KEY'):
        try:
            resp=httpx.post((os.getenv('AI_BASE_URL') or os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1')).rstrip('/')+'/chat/completions',headers={'Authorization':'Bearer '+os.environ['OPENAI_API_KEY']},json={'model':os.getenv('AI_MODEL') or os.getenv('SUPPORT_MODEL','gpt-4.1-mini'),'messages':[{'role':'system','content':'Choose the get_order_context tool intent: where or late. Do not answer directly.'},{'role':'user','content':question}],'tools':[TOOL],'tool_choice':{'type':'function','function':{'name':'get_order_context'}}},timeout=8)
            resp.raise_for_status(); call=resp.json()['choices'][0]['message']['tool_calls'][0]['function']
            if call['name']=='get_order_context':
                selected=json.loads(call['arguments'])['intent']
                if selected in {'where','late'}: intent=selected; mode='llm_tool_call'; data=get_order_context(actor,order_id)
        except Exception: log.warning('Support intent model unavailable; using grounded fallback')
    reason=classify_delay(data)
    descriptions={'OFFER_TIMEOUT':'The latest offer expired. Dispatch is retrying.','NONE':'The order is no longer in progress.','PAYMENT_PENDING':'Payment has not yet been confirmed.','RESTAURANT_ACCEPTANCE_PENDING':'The restaurant has not accepted the order yet.','PREPARATION_PENDING':'The restaurant is preparing the order or has not marked it ready.','AWAITING_RIDER':'The food is ready and dispatch is looking for a rider.','RIDER_LOCATION_STALE':'The assigned rider has not sent a recent location; the exact cause is unknown.','AWAITING_PICKUP':'A rider is assigned but pickup has not been confirmed.','IN_TRANSIT':'The rider has picked up the order and is on the way.','IN_TRANSIT_CAUSE_UNVERIFIED':'The order is in transit; we cannot verify the reason for the elapsed time.','UNKNOWN':'The reason is not known from current records.'}
    answer=f"Your order status is {data['status'].replace('_',' ').lower()}. {descriptions[reason]}"
    if intent=='late': answer+=' We cannot confirm that the order is late without a promised delivery time.'
    if data['eta_minutes'] is not None: answer+=f" Estimated remaining time: {data['eta_minutes']} minutes (approximate)."
    else: answer+=' A live ETA is not currently available.'
    return {'answer':answer,'order_id':order_id,'status':data['status'],'rider_location':data['location'],'delay_reason':reason,'eta_minutes':data['eta_minutes'],'tool_calls':[{'name':'get_order_context','order_id':order_id},{'name':'classify_delay','result':reason}],'mode':mode}
