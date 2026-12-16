"""Run from root via python -m tests.mobile_scan_smoke with Chrome and Playwright installed."""
from playwright.sync_api import sync_playwright
from pathlib import Path
from urllib.parse import urlparse
import tempfile,os,runpy,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
tmp=tempfile.TemporaryDirectory()
os.environ.update(KHOQR_DB_PATH=tmp.name+'/db',KHOQR_STORAGE=tmp.name+'/store')
f=runpy.run_path('tests/test_chat_matrix.py')['sandbox'].__wrapped__()
grants,ask,client,headers=next(f)
grants(['count','in','out'])
from backend.database import get_db
from backend.models import Product,QRCode
fixture=client.app.dependency_overrides[get_db]()
db=next(fixture)
from backend.qr_utils import png_data
import base64
photo=Path(tmp.name)/'sample.png'
photo.write_bytes(png_data('sample'))
(Path(tmp.name)/'store/product_images'/photo.name).write_bytes(photo.read_bytes())
db.get(Product,2).image_path=photo.name
db.get(Product,3).image_path='broken.png'
db.add_all([QRCode(code='SP001',product_id=2),QRCode(code='PKG',package_id=1),QRCode(code='EMPTY',product_id=1),QRCode(code='BROKEN',product_id=3)])
db.commit()
fixture.close()
def handle(route):
 req=route.request
 url=urlparse(req.url)
 if url.hostname!='localhost':
  return route.abort()
 r=client.request(req.method,url.path,headers={**headers['staff'],'content-type':'application/json'},content=req.post_data)
 route.fulfill(status=r.status_code,content_type=r.headers.get('content-type'),body=r.content)
with sync_playwright() as pw:
 browser=pw.chromium.launch(channel='chrome',headless=True)
 for width in (360,390):
  page=browser.new_page(viewport={'width':width,'height':800},is_mobile=True,has_touch=True,reduced_motion='reduce' if width==360 else 'no-preference')
  errors=[]
  page.on('pageerror',lambda e:errors.append(str(e)))
  page.route('**/*',handle)
  page.set_default_timeout(3000)
  page.add_init_script("sessionStorage.setItem('khoqr_token','test')")
  page.goto('http://localhost/')
  for qr in ('SP001','PKG'):
   page.evaluate("""async url=>{
    const img=new Image(); img.src=url;await img.decode();
    const c=document.createElement('canvas');c.width=c.height=480;
    const ctx=c.getContext('2d');
    navigator.mediaDevices.getUserMedia=async()=>{
     const stream=c.captureStream(10);
     const timer=setInterval(()=>{ctx.drawImage(img,0,0,480,480);
      if(!stream.active)clearInterval(timer)},90);
     return stream;
    };
   }""",'data:image/png;base64,'+base64.b64encode(png_data(qr)).decode())
   page.click('#startScan')
   page.wait_for_function("()=>document.querySelector('.scan-photo img')?.naturalWidth>0")
   assert page.evaluate('scanned.code')==qr and page.evaluate('nativeStream===null')
  page.click('#scanResult .zoom-product')
  page.wait_for_selector('dialog.zoom-dialog img')
  page.click('.zoom-dialog button')
  page.evaluate('async()=>{await loadStocks();await loadHistory();await showCount(1)}')
  for root in ['stockList','historyList','countDetail']:
   n=page.locator('#'+root+' .zoom-product').count()
   print(width,root,n)
   assert n>0
  print(width,'camera QR ok')
  for code in ['SP001','PKG','EMPTY','BROKEN','SP001','BAD']:
   page.fill('#manualCode',code)
   with page.expect_response('**/lookup/'+code):
    page.click('#lookupBtn')
   if code=='BAD':
    page.wait_for_selector('#scanResult',state='hidden')
    assert not page.locator('.scan-photo').count()
   elif code in ('BROKEN','EMPTY'):
    page.wait_for_selector('.scan-photo.missing')
   else:
    page.wait_for_function("()=>document.querySelector('.scan-photo img')?.naturalWidth>0")
    assert page.locator('.scan-photo img').get_attribute('src').endswith(photo.name)
    if code=='PKG':
     page.wait_for_timeout(650)
     page.screenshot(path=f'{tmp.name}/scan{width}.png')
  page.evaluate("""async()=>{const old=window.fetch;window.fetch=async(...args)=>{const r=await old(...args);if(args[0].endsWith('/SP001'))await new Promise(ok=>setTimeout(ok,300));return r};await Promise.all([lookup('SP001'),lookup('EMPTY')]);window.fetch=old}""")
  assert page.locator('.scan-photo.missing').count()==1
  page.click('#askWarehouse')
  for question,expect in [('tk nay lm dc j','kiểm kê'),('DM002','Hành trình'),('Sắp hết hàng','13 sản phẩm')]:
   page.fill('#chatInput',question)
   page.press('#chatInput','Enter')
   page.locator('#answers .answer').last.get_by_text(expect,exact=False).first.wait_for() if expect=='Hành trình' else page.wait_for_function("v=>[...document.querySelectorAll('#answers .answer')].at(-1)?.textContent.includes(v)",arg=expect)
  print(width,errors,page.locator('progress').count(),page.locator('#chatDialog').evaluate('(d)=>[d.scrollWidth,d.clientWidth]'))
  page.screenshot(path=f'{tmp.name}/chat{width}.png')
  page.click('#freshChat')
  assert not page.locator('#answers > *').count() and not errors
  page.close()
 browser.close()
f.close()