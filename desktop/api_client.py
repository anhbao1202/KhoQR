"""Qt desktop accesses local SQLite only through the FastAPI HTTP API."""
import os
import json
import urllib.request
import urllib.error

class ApiError(Exception):pass

class ApiClient:
    def __init__(self,base='http://127.0.0.1:8000'):
        self.base=os.getenv('KHOQR_API_URL',base).rstrip('/')
        self.token=''
        self.user={}
    def request(self,path,method='GET',data=None,raw=False,headers=None):
        h={'Accept':'application/json'}
        if self.token:h['Authorization']='Bearer '+self.token
        if headers:h.update(headers)
        payload=None
        if data is not None:
            if isinstance(data,bytes):payload=data
            else:payload=json.dumps(data,ensure_ascii=False).encode('utf-8');h['Content-Type']='application/json'
        request=urllib.request.Request(self.base+path,data=payload,headers=h,method=method)
        try:
            with urllib.request.urlopen(request,timeout=35) as response:
                result=response.read()
                if raw:return result
                return json.loads(result.decode('utf-8')) if result else {}
        except urllib.error.HTTPError as e:
            try:
                msg=json.loads(e.read().decode('utf-8')).get('detail',str(e))
                if isinstance(msg,list):msg='; '.join(str(x.get('msg',x)) for x in msg)
            except Exception:msg=str(e)
            raise ApiError(f'{e.code}: {msg}') from e
        except (urllib.error.URLError,TimeoutError) as e:
            raise ApiError('Không kết nối được FastAPI. Hãy mở start_server.bat trước.\n'+str(e)) from e
    def login(self,name,password):
        res=self.request('/api/auth/login','POST',{'username':name,'password':password})
        self.token=res['access_token'];self.user=res['user']
        return res
    def upload_image(self,product_id,filename):
        import secrets,os
        boundary='----KhoQR'+secrets.token_hex(12)
        name=os.path.basename(filename)
        with open(filename,'rb') as f:content=f.read()
        if len(content)>5*1024*1024:raise ApiError('Ảnh tối đa 5MB')
        body=(f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="image.jpg"\r\nContent-Type: image/jpeg\r\n\r\n').encode()+content+f'\r\n--{boundary}--\r\n'.encode()
        return self.request(f'/api/products/{product_id}/image','POST',body,headers={'Content-Type':f'multipart/form-data; boundary={boundary}'})
