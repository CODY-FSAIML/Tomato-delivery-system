from pydantic import BaseModel, Field, AliasChoices, model_validator, ConfigDict
from decimal import Decimal
from typing import Literal

class Point(BaseModel):
    lat: float=Field(ge=-90,le=90,validation_alias=AliasChoices('lat','latitude'))
    lng: float=Field(ge=-180,le=180,validation_alias=AliasChoices('lng','lon','longitude'))
class EvalActors(BaseModel):
    riders:int=Field(ge=0,le=1000)
    restaurants:int=Field(ge=0,le=1000)
    customers:int=Field(ge=0,le=1000)
    near:Point
    rider_capacity:int=Field(default=2,ge=1,le=20)
class Item(BaseModel):
    model_config=ConfigDict(extra='allow')
    quantity:int=Field(default=1,ge=1,le=1000,validation_alias=AliasChoices('quantity','qty'))
    price:Decimal|None=Field(default=None,ge=0,max_digits=12,decimal_places=2,validation_alias=AliasChoices('price','unit_price','unitPrice'))
class OrderCreate(BaseModel):
    restaurant_id:str=Field(min_length=1,max_length=100,validation_alias=AliasChoices('restaurant_id','restaurantId'))
    items:list[Item]=Field(default_factory=list,max_length=100)
    total:Decimal|None=Field(default=None,gt=0,max_digits=14,decimal_places=2,validation_alias=AliasChoices('total','amount','total_amount'))
    pickup:Point|None=None
    delivery:Point|None=Field(default=None,validation_alias=AliasChoices('delivery','dropoff','drop_off','delivery_location','customer_location','dropoff_location','delivery_address'))
    @model_validator(mode='before')
    @classmethod
    def coordinates(cls,v):
        if not isinstance(v,dict): return v
        v=dict(v)
        for field,prefixes in [('pickup',['pickup','restaurant']),('delivery',['delivery','dropoff','drop_off','customer'])]:
            for p in prefixes:
                if p+'_lat' in v and p+'_lng' in v:
                    v.setdefault(field,{'lat':v[p+'_lat'],'lng':v[p+'_lng']})
        if not any(k in v for k in ('delivery','dropoff','drop_off','delivery_location','customer_location','dropoff_location','delivery_address')) and 'lat' in v and 'lng' in v: v['delivery']={'lat':v['lat'],'lng':v['lng']}
        if isinstance(v.get('delivery_address'),str): v.pop('delivery_address')
        return v
class StatusChange(BaseModel):
    status:Literal['PLACED','ACCEPTED','READY','PICKED_UP','DELIVERED','CANCELLED'] = Field(validation_alias=AliasChoices('status','new_status'))
class Credentials(BaseModel):
    email:str=Field(min_length=3,max_length=250,pattern=r'^\S+@\S+\.\S+$')
    password:str=Field(min_length=8,max_length=128)
class Provision(Credentials):
    role:Literal['rider','restaurant','customer','admin']
    capacity:int=Field(default=2,ge=1,le=20)
    location:Point|None=None
class PaymentData(BaseModel):
    order_id:str=Field(min_length=1,max_length=100)
    amount:Decimal=Field(gt=0,max_digits=14,decimal_places=2)
class Payment(BaseModel):
    id:str=Field(min_length=1,max_length=200)
    type:Literal['payment.succeeded']
    data:PaymentData
class SupportAsk(BaseModel):
    order_id:str=Field(min_length=1,max_length=100)
    question:str=Field(min_length=1,max_length=1000,validation_alias=AliasChoices('question','message','query'))
