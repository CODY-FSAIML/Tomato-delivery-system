"""Opt-in provider smoke with synthetic data only. May incur provider fees."""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))


def check():
    os.environ['AI_PROVIDER']='gemini'
    if not os.environ.get('GEMINI_API_KEY'):
        raise SystemExit('Set GEMINI_API_KEY in the process environment first.')
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(DATABASE_URL='sqlite:///'+(Path(tmp)/'model.db').as_posix(),
                          RUN_WORKER='false', ENABLE_EVAL='true', ADMIN_EMAIL='')
        from fastapi.testclient import TestClient
        from app.main import app
        from app.db import engine
        from app.support import GEMINI_URL, gemini_model
        import httpx
        model=gemini_model()
        result=httpx.get(GEMINI_URL+model,headers={'x-goog-api-key':os.environ['GEMINI_API_KEY']},timeout=10)
        if result.status_code!=200 or 'generateContent' not in result.json().get('supportedGenerationMethods',[]):
            raise SystemExit(f'Gemini model unavailable (HTTP {result.status_code})')
        print('Gemini generateContent available for',model)
        try:
            with TestClient(app) as client:
                actors=client.post('/api/eval/actors',json=dict(customers=1,riders=0,restaurants=1,
                                   near=dict(lat=21,lng=81))).raise_for_status().json()
                auth={'Authorization':'Bearer '+actors['customers'][0]['token']}
                order=client.post('/api/orders',headers={**auth,'Idempotency-Key':'smoke'},
                    json=dict(restaurant_id=actors['restaurants'][0]['id'],total=1)).raise_for_status().json()
                for question in ['Where is my order?', 'Why is my order late?']:
                    data=client.post('/api/support/ask',headers=auth,
                        json=dict(order_id=order['id'],question=question)).raise_for_status().json()
                    if ('cannot confirm' in data['answer']) != question.startswith('Why'):
                        raise SystemExit('Incorrect intent')
                    if (data['mode'],data['status'],data['delay_reason']) != ('llm_tool_call','PLACED','PAYMENT_PENDING'):
                        raise SystemExit('Provider selection or grounding failed')
                print('Provider tool calls and grounded status passed')
        finally:
            engine.dispose()


if __name__=='__main__':
    check()
