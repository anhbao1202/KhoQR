"""Run from root via python -m tests.mobile_bins_smoke with Chrome and Playwright installed."""
from playwright.sync_api import sync_playwright
from pathlib import Path
from urllib.parse import urlparse
import tempfile,os,runpy,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
tmp=tempfile.TemporaryDirectory()
os.environ.update(KHOQR_DB_PATH=tmp.name+'/db',KHOQR_STORAGE=tmp.name+'/store')
f=runpy.run_path('tests/test_chat_matrix.py')['sandbox'].__wrapped__()
grants,ask,client,headers=next(f)
grants(['count','transfer'])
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
from backend.models import Location, Stock
db.add_all([Location(id=i,zone='Khu C',shelf='Kệ C01',bin=f'Ô {i-2:02}') for i in range(3,7)])
db.flush()
db.add(Stock(product_id=3,location_id=3,quantity=4))
db.commit()
fixture.close()
def handle(route):
 req=route.request
 url=urlparse(req.url)
 if url.hostname!='localhost':
  return route.abort()
 r=client.request(req.method,url.path,headers={**headers[role],'content-type':'application/json'},content=req.post_data)
 route.fulfill(status=r.status_code,content_type=r.headers.get('content-type'),body=r.content)
with sync_playwright() as pw:
 browser=pw.chromium.launch(channel='chrome',headless=True)

 for role,width in [('staff',360),('staff',320),('admin',390)]:
  page=browser.new_page(viewport={'width':width,'height':800},is_mobile=True,has_touch=True,reduced_motion='reduce' if width==360 else 'no-preference')
  errors=[]
  page.on('pageerror',lambda e:errors.append(str(e)))
  page.route('**/*',handle)
  page.set_default_timeout(4000)
  page.add_init_script("sessionStorage.setItem('khoqr_token','test')")
  page.goto('http://localhost/')
  page.tap('[data-tab=bins]')
  page.wait_for_selector('[data-bin="2"]')
  assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
  assert page.locator('#profileBtn').bounding_box()['y'] < page.locator('#binRefresh').bounding_box()['y']
  page.select_option('#binState','free')
  assert page.locator('[data-bin]').count()==4
  page.select_option('#binState','')
  page.tap('#binMode')
  page.tap('#binMode')
  if width==360:
   page.tap('[data-tab=scan]')
   assert page.evaluate("lookup('PKG')")
   page.tap('#scanResult button:has-text("Định vị")')
   page.wait_for_selector('#binProducts img')
   assert 'K-DM002' in page.inner_text('#binProducts')
   page.tap('#binClose')
   page.tap('[data-tab=stock]')
   page.locator('.inventory').filter(has_text='K-DM002').locator('button:has-text("Định vị")').tap()
   page.wait_for_selector('#binProducts')
   assert 'K-DM002' in page.inner_text('#binProducts')
   page.tap('.move-item')
   page.tap('[data-bin="2"]')
   assert not page.is_visible('#binSave')
   page.tap('[data-bin="1"]')
   assert page.is_disabled('#binQty') and page.input_value('#binQty')=='7'
   grants([])
   page.tap('#binSave')
   page.wait_for_function("document.querySelector('#binSave')?.disabled===false")
   assert page.inner_text('#binError')
   grants(['transfer'])
   page.tap('#binSave')
   page.tap('#binDone')
   assert '7' in page.inner_text('#binProducts')
   grants([])
  elif width==320:
   page.tap('[data-bin="1"]')
   assert not page.locator('.move-item,#binEdit').count() and not page.is_visible('#binAdd')
  else:
   page.tap('[data-bin="3"]')
   page.tap('.move-item')
   page.select_option('#binTarget','4')
   page.fill('#binQty','5')
   assert page.is_disabled('#binSave')
   page.fill('#binQty','2')
   page.tap('#binSave')
   page.tap('#binDone')
   assert '2' in page.inner_text('#binProducts')
   page.tap('#binClose')
   page.tap('#binAdd')
   for key,value in [('zone','Z'),('shelf','ZZ'),('bin','99')]:
    page.fill('#binSheet input[name='+key+']',value)
   page.tap('#binSave')
   page.tap('[data-bin="7"]')
   page.tap('#binEdit')
   page.fill('#binSheet input[name=bin]','98')
   page.tap('#binSave')
   page.tap('[data-bin="7"]:has-text("98")')
   page.tap('#binDelete')
   page.tap('#binSave')
   page.wait_for_selector('[data-bin="1"]')
   assert not page.locator('[data-bin="7"]').count()
  assert not errors,errors
  page.close()
 browser.close()
f.close()
tmp.cleanup()
print('Mobile bins passed')
