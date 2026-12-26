"""Grounded tool-backed support; the model only selects an intent, not factual content."""
import os, json, logging, re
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

GEMINI_MODEL = 'gemini-3.1-flash-lite'
GEMINI_URL = 'https://generativelanguage.googleapis.com/v1beta/models/'


def provider():
    configured = os.getenv('AI_PROVIDER', '').strip().lower()
    return configured or ('gemini' if os.getenv('GEMINI_API_KEY') else 'openai')


def gemini_model():
    model = os.getenv('AI_MODEL') or GEMINI_MODEL
    if not re.fullmatch(r'gemini-[a-z0-9.-]+', model):
        raise ValueError('Invalid Gemini model')
    return model


def select_intent(name, question):
    # Only send vocabulary from this closed set. Exclude free text and all identifiers.
    cues = re.findall(r'\b(?:where|when|location|eta|why|late|delay|delayed|slow|taking)\b',
                      question.lower())
    prompt = 'Select the order support tool intent from these keywords: ' + ' '.join(dict.fromkeys(cues))
    if name == 'gemini':
        declaration = TOOL['function']
        response = httpx.post(
            GEMINI_URL + gemini_model() + ':generateContent',
            headers={'x-goog-api-key': os.environ['GEMINI_API_KEY']},
            json={'contents': [{'role':'user','parts':[{'text':prompt}]}],
                  'tools': [{'functionDeclarations':[{
                      'name':declaration['name'], 'description':declaration['description'],
                      'parametersJsonSchema':declaration['parameters']}]}],
                  'toolConfig': {'functionCallingConfig': {
                      'mode':'ANY','allowedFunctionNames':['get_order_context']}}},
            timeout=8)
        parts = response.raise_for_status().json()['candidates'][0]['content']['parts']
        call, = [part['functionCall'] for part in parts if 'functionCall' in part]
        args = call['args']
    else:
        base = os.getenv('AI_BASE_URL') or os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1')
        response = httpx.post(base.rstrip('/')+'/chat/completions',
            headers={'Authorization':'Bearer '+os.environ['OPENAI_API_KEY']},
            json={'model':os.getenv('AI_MODEL') or os.getenv('SUPPORT_MODEL','gpt-4.1-mini'),
                  'messages':[{'role':'user','content':prompt}], 'tools':[TOOL],
                  'tool_choice':{'type':'function','function':{'name':'get_order_context'}}},
            timeout=8)
        item, = response.raise_for_status().json()['choices'][0]['message']['tool_calls']
        call = item['function']
        args = json.loads(call['arguments'])
    if call['name'] != 'get_order_context' or args not in ({'intent':'where'}, {'intent':'late'}):
        raise ValueError('Unexpected tool response')
    return args['intent']


def order_facts(data, question):
    """Answer receipt questions locally. Never send item labels or prices to a model."""
    q = ' '.join(question.casefold().split())
    if re.search(r'\b(eta|where|arrive|delivery|late|delay|how much longer|how much time)\b', q):
        return None
    if re.search(r'\b(ordered|items?|contents?|quantit(?:y|ies)|dishes|portions?|receipt|cost|price|total|amount|bill)\b|how (many|much)|what (did i|is in my) order', q):
        lines = []
        for item in data.get('items', []):
            name = item.get('name')
            if not isinstance(name, str) or not name.strip():
                name = 'Unnamed item'
            label = f"{item['quantity']} × {name[:100]}"
            if item.get('price') is not None:
                label += f" at ₹{float(item['price']):,.2f} each"
            lines.append(label)
        receipt = '\n'.join(lines) or 'Item details unavailable.'
        return f"{receipt}\nTotal: ₹{data['total']:,.2f}. Payment: {data['payment_status'].lower()}."
    if re.search(r'\b(payment|paid|pay|unpaid|charged)\b', q):
        return f"Payment is {data['payment_status'].lower()}. Order total: ₹{data['total']:,.2f}."
    if re.search(r'\b(assigned|assignment|who is my rider|do i have a rider)\b', q):
        if data['status'] in ('CANCELLED', 'DELIVERED'):
            return f"This order is {data['status'].lower()}."
        return 'A rider is assigned.' if data['rider_id'] else 'No rider has been assigned yet.'
    return None


def ask(actor,order_id,question):
    data=get_order_context(actor,order_id)
    facts=order_facts(data,question)
    intent='late' if any(x in question.lower() for x in ('late','delay','slow','taking','why')) else 'where'
    mode='deterministic_tool'
    name = provider()
    if facts is None and ((name == 'gemini' and os.getenv('GEMINI_API_KEY')) or (name == 'openai' and os.getenv('OPENAI_API_KEY'))):
        try:
            selected = select_intent(name, question)
        except Exception:
            log.warning('Support intent model unavailable, using grounded fallback')
        else:
            data=get_order_context(actor,order_id)
            intent=selected
            mode='llm_tool_call'
    reason=classify_delay(data)
    descriptions={'OFFER_TIMEOUT':'The latest offer expired. Dispatch is retrying.','NONE':'The order is no longer in progress.','PAYMENT_PENDING':'Payment has not yet been confirmed.','RESTAURANT_ACCEPTANCE_PENDING':'The restaurant has not accepted the order yet.','PREPARATION_PENDING':'The restaurant is preparing the order or has not marked it ready.','AWAITING_RIDER':'The food is ready and dispatch is looking for a rider.','RIDER_LOCATION_STALE':'The assigned rider has not sent a recent location; the exact cause is unknown.','AWAITING_PICKUP':'A rider is assigned but pickup has not been confirmed.','IN_TRANSIT':'The rider has picked up the order and is on the way.','IN_TRANSIT_CAUSE_UNVERIFIED':'The order is in transit; we cannot verify the reason for the elapsed time.','UNKNOWN':'The reason is not known from current records.'}
    answer=f"Your order status is {data['status'].replace('_',' ').lower()}. {descriptions[reason]}"
    if intent=='late': answer+=' We cannot confirm that the order is late without a promised delivery time.'
    if data['eta_minutes'] is not None: answer+=f" Estimated remaining time: {data['eta_minutes']} minutes (approximate)."
    else: answer+=' A live ETA is not currently available.'
    if facts is not None:
        answer=facts
    return {'answer':answer,'order_id':order_id,'status':data['status'],'rider_location':data['location'],'delay_reason':reason,'eta_minutes':data['eta_minutes'],'tool_calls':[{'name':'get_order_context','order_id':order_id},{'name':'classify_delay','result':reason}],'mode':mode}
