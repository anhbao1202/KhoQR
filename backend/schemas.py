from typing import Optional
from pydantic import BaseModel,Field

class LoginIn(BaseModel):
    username:str
    password:str

class UserCreate(BaseModel):
    username:str=Field(min_length=3,max_length=60)
    full_name:str=Field(min_length=2,max_length=150)
    password:str=Field(min_length=8)
    role:str='NHAN_VIEN'

class NamedIn(BaseModel):
    name:str=Field(min_length=1,max_length=120)

class LocationIn(BaseModel):
    zone:str=Field(min_length=1,max_length=60)
    shelf:str=Field(min_length=1,max_length=60)
    bin:str=Field(min_length=1,max_length=60)

class ProductIn(BaseModel):
    sku:str=Field(min_length=2,max_length=60)
    name:str=Field(min_length=2,max_length=200)
    category_id:int
    unit_id:int
    min_stock:int=Field(default=5,ge=0)
    price_vnd:int=Field(default=0,ge=0)
    description:str=''

class ProductEdit(BaseModel):
    name:Optional[str]=None
    category_id:Optional[int]=None
    unit_id:Optional[int]=None
    min_stock:Optional[int]=Field(default=None,ge=0)
    price_vnd:Optional[int]=Field(default=None,ge=0)
    description:Optional[str]=None
    active:Optional[bool]=None

class PackageIn(BaseModel):
    code:str=Field(min_length=2,max_length=60)
    product_id:int
    description:str=''

class ItemIn(BaseModel):
    product_id:int
    location_id:int
    quantity:int=Field(gt=0)
    package_id:Optional[int]=None

class ReceiptIn(BaseModel):
    note:str=''
    items:list[ItemIn]=Field(min_length=1)

class TransferItemIn(BaseModel):
    product_id:int
    from_location_id:int
    to_location_id:int
    quantity:int=Field(gt=0)
    package_id:Optional[int]=None

class TransferIn(BaseModel):
    note:str=''
    items:list[TransferItemIn]=Field(min_length=1)

class CountLineUpdate(BaseModel):
    actual:int=Field(ge=0)

class BatchQR(BaseModel):
    product_ids:list[int]=Field(default_factory=list)
    package_ids:list[int]=Field(default_factory=list)
