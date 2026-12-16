'use strict';
let pendingBin=null,pendingMove=null,scanAudio=null;
const $ = (id)=>document.getElementById(id);
const escapeHtml = (s)=>String(s??'').replace(/[&<>"']/g, ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
function sessionToken(value){
 try{
  if(value===undefined)return sessionStorage.getItem('khoqr_token')||'';
  if(value)sessionStorage.setItem('khoqr_token',value);
  else sessionStorage.removeItem('khoqr_token');
 }catch{return ''}
}
let token=sessionToken(), user=null, locations=[], scanned=null, nativeStream=null, nativeTimer=null, activeCountId=null, activeCountDetail=null, scanBusy=false, scanStarting=false, scanGeneration=0, scannerStatusNode=null;
async function api(path,method='GET',body){
 const tracked=method==='POST'&&body&&!body.request_id&&(path.startsWith('/api/receipts/')||path==='/api/transfers');
 const retryKey=tracked?'khoqr-retry-'+user.id+'-'+path:null;
 if(tracked){
  const snapshot=JSON.stringify(body),old=JSON.parse(sessionStorage.getItem(retryKey)||'null');
  const request_id=old?.snapshot===snapshot?old.request_id:newId();
  sessionStorage.setItem(retryKey,JSON.stringify({snapshot,request_id}));body={...body,request_id};
 }
 const response=await fetch(path,{method,headers:{'Authorization':'Bearer '+token,...(body?{'Content-Type':'application/json'}:{})},body:body?JSON.stringify(body):undefined});
 let out;try{out=await response.json()}catch{out={detail:'Không đọc được phản hồi'}}
 if(tracked&&response.ok)sessionStorage.removeItem(retryKey);
 if(!response.ok){if(response.status===401){logout(false)}throw Error(out.detail||'Lỗi kết nối API')}
 return out;
}
function notify(message){const e=$('toast');e.textContent=message;e.style.display='block';window.khoMotion?.enter(e);clearTimeout(e._h);e._h=setTimeout(()=>e.style.display='none',4000)}
function logout(message=true){
 if(message&&token)fetch('/api/auth/logout',{method:'POST',headers:{Authorization:'Bearer '+token}}).catch(()=>{});
 $('workDialog').close();$('workDialog').querySelector('iframe').src='about:blank';$('draft').hidden=true;pendingBin=null;pendingMove=null;
 document.querySelectorAll('.zoom-dialog').forEach(d=>d.close());
 mobileBins.reset();resetAssistant();clearScanResult();
 $('profileDialog').close();
 for(const id of ['profileBtn','profileName','profileAccount','profileAvatar','profileTasks'])$(id).textContent='';
 ++jobRequest;
 $('jobHome').hidden=true;
 $('jobStats').replaceChildren();
 $('jobExtra').replaceChildren();
 $('staffRights').open=false;
 $('staffScope').textContent=$('staffLabel').textContent='';
 stockRows=[];movementRows=[];
 $('stockSearch').value=$('historyQuery').value=$('historyKind').value='';
 $('stockZone').replaceChildren();
 $('stockSummary').textContent='';
 document.body.classList.remove('working');
 $('loginForm').reset();$('password').type='password';stopScanner();activeCountId=null;activeCountDetail=null;token='';user=null;sessionToken('');$('appSection').hidden=true;$('loginSection').hidden=false;$('currentUser').textContent='';if(message)notify('Đã đăng xuất')}
async function signIn(name,pw){const res=await fetch('/api/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:name,password:pw})});const data=await res.json();if(!res.ok)throw Error(data.detail||'Đăng nhập thất bại');token=data.access_token;user=data.user;sessionToken(token);await showApp()}
function can(key){return user?.role==='ADMIN'||user?.permissions?.includes(key)}
const staffTasks={
 in:'Nhập kho',out:'Xuất kho',transfer:'Điều chuyển',count:'Kiểm kê',reports:'Báo cáo'
};
let jobRequest=0;
async function jobHome(){
 renderDraft();
 const version=++jobRequest;
 const p=user?.profile,box=$('jobHome');
 box.hidden=!p||p.key==='admin'||!!activeCountId;
 if(box.hidden)return;
 const jobs={
  keeper:['Điều phối kho','Sơ đồ kho','bins'],
  receiving:['Tiếp nhận hàng','Xem ô trống','free'],
  shipping:['Chuẩn bị xuất hàng','Tìm hàng','stock'],
  audit:['Đối soát tồn kho','Mở kiểm kê','count'],
  lookup:['Tra cứu hàng hóa','Tìm sản phẩm','stock']
 };
 const [title,action,tab]=jobs[p.key];
 const allowed=tab!=='count'||can('count');
 box.style.setProperty('--job',p.accent);
 $('jobName').textContent=p.title;
 $('jobScan').onclick=()=>{
   startScanner();
   $('scanner').scrollIntoView({block:'center'});
 };
 $('jobTitle').textContent=title;
 $('jobAction').textContent=allowed?action:'Sơ đồ kho';
 $('jobAction').onclick=()=>tab==='free'?selectTab('bins',{free:true}):selectTab(allowed?tab:'bins');
 $('jobStats').textContent='Đang tải…';
 $('jobExtra').replaceChildren();
 try{
  const d=await api('/api/dashboard');
  if(version!==jobRequest||!d.staff_stats)return;
  $('jobStats').innerHTML=d.staff_stats.map(([label,n])=>'<div><strong>'+escapeHtml(n)+'</strong>'+escapeHtml(label)+'</div>').join('');
  if(p.key==='audit'&&can('count')&&d.progress){
   const {done,total}=d.progress;
   const meter=document.createElement('progress');
   meter.max=total||1;meter.value=done;
   meter.setAttribute('aria-label','Dòng đã kiểm đếm');
   $('jobExtra').append(meter);
  }
  if(p.key==='keeper'||p.key==='receiving'){
   const first=d.cells.find(c=>!c.items.length);
   $('jobExtra').textContent=first?'Ô trống · '+first.label:'Chưa có ô trống';
  }
  if(p.key==='shipping'&&d.low_stock.length){
   const x=d.low_stock[0];
   $('jobExtra').textContent='Tồn thấp · '+x.sku+' · '+x.name;
  }
 }catch{
  if(version===jobRequest)$('jobStats').textContent='Chưa tải được thống kê';
 }
}
function applyPermissions(){
 clearTimeout($('toast')._h);
 $('toast').style.display='none';
 const tasks=Object.keys(staffTasks).filter(can);
 const initials=(user.full_name||user.username).trim().split(/\s+/).slice(-2).map(part=>part[0]).join('').toUpperCase();
 $('profileBtn').textContent=$('profileAvatar').textContent=initials;
 $('profileName').textContent=user.full_name;
 $('profileAccount').textContent=(user.profile?.title||(user.role==='ADMIN'?'Quản trị viên':'Nhân viên'))+' · @'+user.username;
 $('profileTasks').textContent=user.role==='ADMIN'?'Toàn quyền quản lý kho':tasks.map(k=>staffTasks[k]).join(' · ')||'Chỉ tra cứu';
 $('staffRights').hidden=user.role==='ADMIN';
 $('staffLabel').textContent='Nhân viên · '+(tasks.length?tasks.map(k=>staffTasks[k]).join(' · '):'Chỉ tra cứu');
 $('staffScope').textContent=[user.full_name+' (@'+user.username+')','Quét QR, xem tồn và vị trí kho.',
   can('in')||can('out')?'Quét mã để lập phiếu.':'',
   can('transfer')?'Chọn ô có hàng trong Vị trí để điều chuyển.':'',
   can('count')?'Mở Kiểm kê để ghi số lượng. Quản trị viên duyệt phiếu.':'',
   can('reports')?'Xuất báo cáo trên máy tính.':''].filter(Boolean).join(' ');
 const history=document.querySelector('[data-tab="history"]');
 history.hidden=!tasks.length;
 $('historyKind').value='';
 for(const option of $('historyKind').options){
   const key=option.value==='ADJUST'?'count':option.value.toLowerCase();
   option.hidden=option.disabled=!!key&&!can('reports')&&!can(key);
 }
 document.body.classList.add('working');
 const prompts=document.querySelectorAll('.prompts button');
 const suggested=user.profile?.prompts||['Sắp hết hàng',can('reports')?'Nhập xuất tháng này':'Quyền của tôi','Phân tích tồn kho'];
 prompts.forEach((b,i)=>{if(suggested[i])b.textContent=suggested[i]});
 document.body.style.setProperty('--role-accent',user.profile?.accent||'#a4580b');
 const count=document.querySelector('[data-tab="count"]');
 count.hidden=!can('count');
 count.parentElement.style.gridTemplateColumns='repeat('+count.parentElement.querySelectorAll('[data-tab]:not([hidden])').length+',minmax(0,1fr))';
 const choices=$('actionKind');
 for(const opt of choices.options){
   opt.hidden=opt.disabled=!can(opt.value.toLowerCase());
 }
 choices.selectedIndex=Array.from(choices.options).findIndex(opt=>!opt.disabled);
 if(user.profile?.key==='shipping'&&can('out'))choices.value='OUT';
 scanned=null;
 for(const id of ['scanResult','actionBox','scanCountBox','countDetail'])$(id).hidden=true;
 for(const id of ['countDetail','countList','historyList','stockList'])$(id).replaceChildren();
 selectTab('scan');
}
async function showApp(){if(!user){try{user=await api('/api/auth/me')}catch{return}}$('loginSection').hidden=true;$('appSection').hidden=false;$('currentUser').textContent=user.full_name;applyPermissions();await loadLocations()}
async function loadLocations(){locations=await api('/api/locations');for(const id of ['actionLoc','countLoc'])$(id).innerHTML=locations.map(l=>`<option value="${l.id}">${escapeHtml(l.label)}</option>`).join('')}
async function syncRights(manual=false){
 const previous=user;
 if(!previous||!token)return;
 try{
   const current=await api('/api/auth/me');
   if(previous!==user)return;
   if(current.id!==previous.id)return logout(false);
   if(current.job===previous.job&&current.role===previous.role&&JSON.stringify(current.permissions)===JSON.stringify(previous.permissions)){
     if(manual)notify('Quyền hiện tại đã được cập nhật.');
     return;
   }
   user=current;
   activeCountId=activeCountDetail=null;
   stockRows=[];movementRows=[];
   resetAssistant();clearScanResult();
   document.querySelectorAll('.zoom-dialog').forEach(d=>d.close());
   applyPermissions();
   notify('Quyền đã thay đổi. Hãy chọn lại nghiệp vụ.');
 }catch(error){if(manual&&user===previous)notify(error.message)}
}
$('profileBtn').onclick=()=>$('profileDialog').showModal();
$('profileClose').onclick=()=>$('profileDialog').close();
$('profileSync').onclick=()=>{$('profileDialog').close();syncRights(true)};
$('syncRights').onclick=()=>syncRights(true);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)syncRights()});
function selectTab(name,locationHint=null){
 if(name==='history'&&document.querySelector('[data-tab="history"]').hidden)return;
 if(name==='count'&&!can('count'))return;
 if(name!=='scan'&&activeCountId){
   activeCountId=null;
   activeCountDetail=null;
   $('scanCountBox').hidden=true;
 }
 for(const tab of document.querySelectorAll('[data-tab]')){
   const active=tab.dataset.tab===name;
   tab.classList.toggle('selected',active);
   if(active)tab.setAttribute('aria-current','page');
   else tab.removeAttribute('aria-current');
 }
 for(const panel of document.querySelectorAll('section[id^="panel-"]')){
   panel.hidden=panel.id!=='panel-'+name;
 }
 if(name==='bins')mobileBins.load(locationHint);else mobileBins.reset();
 window.khoMotion?.tab(name);
 window.scrollTo(0,0);
 if(name!=='scan')stopScanner();
 if(name==='scan')jobHome();
 if(name==='stock')loadStocks();
 if(name==='count')loadCounts();
 if(name==='history')loadHistory();
}
function row(label,value){return `<div class="detail-row"><span>${escapeHtml(label)}</span><strong>${escapeHtml(value)}</strong></div>`}
function parseCode(value){let v=String(value||'').trim();if(v.startsWith('http')){try{const u=new URL(v);v=decodeURIComponent(u.pathname.split('/').pop())}catch{}}
 if(/^KHOQR:[PK]:/i.test(v))return v;
 if(v.length>0&&!v.includes(':'))return v;return v}
let lookupId=0;
function clearScanResult(){
 ++lookupId;
 scanned=null;
 $('scanResult').replaceChildren();
 for(const id of ['scanResult','scanCountBox','actionBox'])$(id).hidden=true;
}
function enableZoom(image){
 image.classList.add('zoom-product');
 image.tabIndex=0;
 image.setAttribute('role','button');
 image.setAttribute('aria-label','Phóng to ảnh '+image.alt);
 const open=()=>{
  const dialog=document.createElement('dialog');
  dialog.className='zoom-dialog';
  const picture=document.createElement('img');
  picture.alt=image.alt;
  picture.src=image.src;
  const close=document.createElement('button');
  close.type='button';close.textContent='Đóng ảnh';
  dialog.append(picture,close);
  document.body.append(dialog);
  dialog.onclose=()=>dialog.remove();
  dialog.onclick=()=>dialog.close();
  dialog.showModal();
 };
 image.onclick=open;
 image.onkeydown=event=>{
  if(['Enter',' '].includes(event.key)){event.preventDefault();open()}
 };
}
function rowPhoto(item,host){
 if(!item.image_url?.startsWith('/media/'))return;
 const image=document.createElement('img');
 image.alt=item.name||item.sku;
 image.loading='lazy';
 image.className='row-photo';
 image.onerror=()=>image.remove();
 image.src=item.image_url;
 enableZoom(image);
 host.prepend(image);
}
function productPhoto(product){
 const frame=document.createElement('div');
 frame.className='scan-photo';
 const missing=()=>{
  frame.replaceChildren();
  const icon=document.createElement('img');
  icon.src='/static/icons/brand.svg';icon.alt='';
  frame.append(icon,'Chưa có ảnh');
  frame.classList.add('missing');
 };
 if(!product.image_url?.startsWith('/media/'))missing();
 else{
  const image=document.createElement('img');
  image.alt=product.name;image.onerror=missing;
  image.onload=()=>window.khoMotion?.enter(image);
  enableZoom(image);
  image.src=product.image_url;
  frame.append(image);
 }
 return frame;
}
async function lookup(input,generation=scanGeneration){
 if(generation!==scanGeneration)return false;
 clearScanResult();
 const id=lookupId;
 const code=parseCode(input);
 if(!code){notify('Chưa có mã QR');return false}
 try{
  const result=await api('/api/qrs/lookup/'+encodeURIComponent(code));
  if(generation!==scanGeneration||id!==lookupId)return false;
  navigator.vibrate?.(55);
  if(scanAudio?.state==='running'){
   const oscillator=scanAudio.createOscillator(),gain=scanAudio.createGain();
   gain.gain.value=.035;oscillator.frequency.value=860;oscillator.connect(gain).connect(scanAudio.destination);
   oscillator.start();oscillator.stop(scanAudio.currentTime+.07);
  }
  if(result.kind==='LOCATION'){
   const loc=result.location;
   if(pendingMove){
    const row=pendingMove;pendingMove=null;
    await stopScanner();
    if(row.location_id===loc.id){notify('Ô đi và ô nhận phải khác nhau.');return true}
    const quantity=row.package_id?row.quantity:Number(prompt('Số lượng chuyển, tối đa '+row.quantity,'1'));
    if(!Number.isInteger(quantity)||quantity<1||quantity>row.quantity){notify('Đã hủy chuyển.');return true}
    if(confirm(row.sku+' × '+quantity+' · '+row.location+' → '+loc.label+'?')){
     const x=await api('/api/transfers','POST',{items:[{from_location_id:row.location_id,to_location_id:loc.id,product_id:row.product_id,package_id:row.package_id,quantity}]});
     notify('Đã chuyển '+x.code);selectTab('bins',{id:loc.id});
    }
    return true;
   }
   if(pendingBin){
    const saved=pendingBin;pendingBin=null;
    if(!await lookup(saved.code,generation))return false;
    $('actionKind').value=saved.kind;$('actionQty').value=saved.quantity;$('actionLoc').value=loc.id;previewAction();
    notify('Đã chọn '+loc.label);return true;
   }
   $('scanResult').hidden=false;$('scanResult').textContent=loc.label;
   mobileBins.link($('scanResult'),{id:loc.id});await stopScanner();return true;
  }
  pendingBin=null;pendingMove=null;scanned=result;
  const p=result.product, pkg=result.package, group=result.kind==='PACKAGE'?'KIỆN HÀNG':'SẢN PHẨM';
  $('scanResult').hidden=false;$('scanResult').innerHTML=`<div class="scan-heading"><div><span class="tag">${group}</span><h3>${escapeHtml(p.name)}</h3></div></div>`+row('Mã sản phẩm',p.sku)+row('Danh mục',p.category)+row('Tồn toàn kho',p.quantity+' '+p.unit)+(pkg?row('Mã kiện',pkg.code)+row('Tồn trong kiện',pkg.quantity+' '+p.unit)+row('Vị trí kiện',pkg.location||'Chưa nhập kho'):row('Tồn theo vị trí',(p.stock_by_location||[]).map(s=>s.location+': '+s.quantity).join(' • ')||'Chưa có'));
  $('scanResult').firstElementChild.prepend(productPhoto(p));
  $('scanResult').insertAdjacentHTML('beforeend','<button class="trace" data-trace="'+escapeHtml(pkg?.code||p.sku)+'">Hỏi AI về lịch sử →</button>');
  if(user.role==='ADMIN'&&!activeCountId){
   const label=document.createElement('label');label.textContent='Chụp hoặc tải ảnh sản phẩm';
   const input=document.createElement('input');input.type='file';input.accept='image/*';input.capture='environment';
   input.onchange=async()=>{if(!input.files.length)return;const fd=new FormData();fd.append('image',input.files[0]);
    try{const r=await fetch('/api/products/'+p.id+'/image',{method:'POST',headers:{Authorization:'Bearer '+token},body:fd});if(!r.ok)throw Error('Không lưu được ảnh');await lookup(result.code)}catch(e){notify(e.message)}};
   label.append(input);$('scanResult').append(label);
  }
  if(!activeCountId)mobileBins.link($('scanResult'),{query:pkg?.code||p.sku,id:pkg?.location_id});
  if(activeCountId){
   const line=activeCountDetail?.lines?.find(l=>l.product_id===p.id&&(l.package_id||null)===(pkg?.id||null));
   $('actionBox').hidden=true;$('scanCountBox').hidden=false;
   $('scanCountActual').value=String(line?.actual??line?.expected??pkg?.quantity??0);
   $('scanCountInfo').textContent=line?'Đã tìm thấy dòng kiểm kê • Theo máy: '+line.expected:'Không có trong tồn dự kiến. Có thể bổ sung hàng phát hiện thực tế.';
  }else{
   $('scanCountBox').hidden=true;$('actionBox').hidden=!can('in')&&!can('out');
   $('packageHint').textContent=pkg?'Thao tác chỉ tác động lên kiện '+pkg.code:'Mã sản phẩm: thao tác với hàng rời. Nếu hàng nằm trong kiện, hãy quét QR kiện.';
  }
  if(pkg&&pkg.location_id)$('actionLoc').value=String(pkg.location_id);
  previewAction();
  await stopScanner();
  updateScannerStatus('Đã nhận diện: '+code, 'success');
  window.khoMotion?.success();
  $('scanResult').scrollIntoView({behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth',block:'start'});
  return true;
 }catch(err){
  if(id!==lookupId||generation!==scanGeneration)return false;
  console.warn('KhoQR QR lookup:',err);
  updateScannerStatus('Đã đọc mã '+code+' nhưng tra cứu thất bại: '+err.message, 'error');
  notify('Đọc được QR nhưng không tra cứu được: '+err.message);
  return false;
 }
}
async function commitAction(){if($('commitAction').disabled)return;if(!scanned){notify('Hãy quét mã trước');return}const p=scanned.product,pkg=scanned.package;
 const qty=Number($('actionQty').value),loc=Number($('actionLoc').value);if(!Number.isInteger(qty)||qty<=0||!loc){notify('Số lượng hoặc vị trí không hợp lệ');return}
 $('commitAction').disabled=true;
 try{const out=await api('/api/receipts/'+$('actionKind').value,'POST',{note:$('actionNote').value,items:[{product_id:p.id,location_id:loc,package_id:pkg?.id||null,quantity:qty}]});
 notify('Đã lưu phiếu '+out.code);jobHome();await lookup(scanned.code)}catch(err){notify(err.message);previewAction()}}
function normalizeSearch(text){
 return String(text).toLowerCase().replaceAll('đ','d').normalize('NFD').replace(/[\u0300-\u036f]/g,'');
}
let stockRows=[],movementRows=[];
function showStocks(){
 const q=normalizeSearch($('stockSearch').value.trim()), zone=$('stockZone').value;
 const matches=stockRows.filter(s=>(!zone||s.location.split(' / ')[0]===zone)&&
  normalizeSearch([s.sku,s.name,s.package_code||'Hàng rời',s.location].join(' ')).includes(q));
 $('stockSummary').textContent=new Set(matches.map(s=>s.sku)).size+' mã hàng   ·   '+matches.length+' dòng tồn';
 $('stockList').innerHTML=matches.map(s=>`<article class="list-item inventory">
  <div class="item-head"><b>${escapeHtml(s.sku)}</b><strong>${s.quantity} ${escapeHtml(s.unit)}</strong></div>
  <strong>${escapeHtml(s.name)}</strong><small>${escapeHtml(s.location)} · ${escapeHtml(s.package_code||'Hàng rời')}</small>
  <button class="trace" data-trace="${escapeHtml(s.package_code||s.sku)}">Xem hành trình →</button></article>`).join('')||'<div class="list-item">Không có hàng tồn phù hợp.</div>';
 $('stockList').querySelectorAll('.inventory').forEach((el,i)=>{
  rowPhoto(matches[i],el);
  mobileBins.link(el,{id:matches[i].location_id});
 });
}
async function loadStocks(){
 const session=chatSession;
 try{
  const rows=await api('/api/stocks');
  if(session!==chatSession)return;
  stockRows=rows;
  const zone=$('stockZone'),last=zone.value;
  zone.replaceChildren(new Option('Tất cả khu',''));
  for(const name of [...new Set(rows.map(s=>s.location.split(' / ')[0]))].sort())zone.add(new Option(name,name));
  zone.value=last;
  showStocks();
  window.khoMotion?.enter($('stockList'));
 }catch(err){notify(err.message)}
}
$('stockZone').onchange=showStocks;
$('stockSearch').oninput=showStocks;
const actionLabels={TRANSFER:'Điều chuyển',IN:'Nhập kho',OUT:'Xuất kho',TRANSFER_IN:'Chuyển đến',TRANSFER_OUT:'Chuyển đi',ADJUST:'Điều chỉnh'};
function showHistory(){
 const query=normalizeSearch($('historyQuery').value), kind=$('historyKind').value;
 const visible=movementRows.filter(r=>(!kind||r.action.startsWith(kind))&&
  normalizeSearch([r.sku,r.reference,r.location,r.actor,r.date].join(' ')).includes(query));
 $('historyList').innerHTML=visible.map(r=>`<article class="list-item inventory">
  <div class="item-head"><b>${escapeHtml(actionLabels[r.action]||r.action)}</b><strong class="${r.delta<0?'minus':''}">${r.delta>0&&r.action!=='TRANSFER'?'+':''}${r.delta}</strong></div>
  <strong>${escapeHtml(r.sku)} · ${escapeHtml(r.location)}</strong>
  <small>${escapeHtml(r.date)} ${escapeHtml(r.actor)}</small><small>${escapeHtml(r.reference)}</small>
  <button class="trace" data-trace="${escapeHtml(r.sku)}">Truy vết sản phẩm →</button></article>`).join('')||
  '<div class="list-item">Chưa có giao dịch phù hợp trong phạm vi được xem.</div>';
 $('historyList').querySelectorAll('.inventory').forEach((el,i)=>rowPhoto(visible[i],el));
}
async function loadHistory(){
 const session=chatSession;
 try{
  const rows=await api('/api/movements?limit=200&timeline=true');
  if(session!==chatSession)return;
  movementRows=rows.map(r=>({...r,date:new Date(r.created_at).toLocaleString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh'})}));
  showHistory();
  window.khoMotion?.enter($('historyList'));
 }catch(err){notify(err.message)}
}
$('historyQuery').oninput=showHistory;
$('historyKind').onchange=showHistory;
$('appSection').addEventListener('click',e=>{
 const target=e.target.closest('[data-trace]');
 if(target){$('askWarehouse').click();ask('Lịch sử '+target.dataset.trace)}
});
function previewAction(){
 if(!scanned)return;
 const pkg=scanned.package,loc=Number($('actionLoc').value), qty=Number($('actionQty').value);
 const current=pkg?(loc===pkg.location_id?pkg.quantity:0):
 (scanned.product.stock_by_location||[]).filter(s=>s.location_id===loc&&!s.package_id).reduce((sum,s)=>sum+s.quantity,0);
 const after=current+($('actionKind').value==='IN'?qty:-qty);
 const wrongBin=pkg&&pkg.quantity>0&&pkg.location_id!==loc;
 const valid=Number.isInteger(qty)&&qty>0&&after>=0&&!wrongBin&&loc;
 $('balanceHint').textContent=wrongBin?'Kiện đang ở vị trí khác.':after<0?'Vượt số lượng tồn tại ô.':
 valid?'Tồn tại ô   '+current+' → '+after+' '+scanned.product.unit:'Chọn vị trí và nhập số lượng hợp lệ.';
 $('balanceHint').classList.toggle('minus',!valid);
 $('commitAction').disabled=!valid;
}
for(const id of ['actionKind','actionQty','actionLoc'])$(id).addEventListener('input',previewAction);
async function loadCounts(){const session=chatSession;try{const counts=await api('/api/counts');if(session!==chatSession||!can('count'))return;$('countList').innerHTML=counts.map(c=>`<div class="list-item"><strong>${escapeHtml(c.code)} <span class="badge">${c.status==='CANCELLED'?'Đã hủy':c.status==='APPROVED'?'Đã duyệt':c.done===c.total?'Chờ duyệt':'Đang đếm'}</span></strong><small>${escapeHtml(locations.find(l=>l.id===c.location_id)?.label||('Vị trí #'+c.location_id))}</small><progress max="${c.total||1}" value="${c.done||0}"></progress><small>${c.done}/${c.total} dòng · ${c.diff} chênh lệch</small><button class="secondary" data-count="${c.id}">Xem phiếu</button></div>`).join('')||'<div class="list-item">Chưa có phiếu kiểm kê.</div>';
 document.querySelectorAll('[data-count]').forEach(b=>b.onclick=()=>showCount(+b.dataset.count))}catch(err){notify(err.message)}}
async function showCount(id){const session=chatSession;try{const c=await api('/api/counts/'+id);if(session!==chatSession||!can('count'))return;const root=$('countDetail');root.hidden=false;root.innerHTML=`<h3>${escapeHtml(c.code)} – ${c.status==='OPEN'?'Đang kiểm':c.status==='CANCELLED'?'Đã hủy':'Đã duyệt'}</h3>`+c.lines.map(l=>`<div class="list-item"><strong>${escapeHtml(l.sku)} – ${escapeHtml(l.name)}</strong><small>Kiện: ${escapeHtml(l.package_id??'Hàng rời')} • Hệ thống: ${l.expected}</small><div class="inline"><input type="number" min="0" value="${l.actual??l.expected}" aria-label="Số thực tế ${escapeHtml(l.sku)}" id="actual-${l.id}" ${c.status!=='OPEN'?'disabled':''}><button class="secondary" data-line="${l.id}" ${c.status!=='OPEN'?'disabled':''}>Lưu</button></div></div>`).join('');
 if(c.status==='OPEN')root.innerHTML+='<button class="secondary wide" id="scanForCount">Quét QR để kiểm kê</button>';
 if(c.status==='OPEN'&&user.role==='ADMIN')root.innerHTML+='<button class="primary wide" id="approveCount">Duyệt và cập nhật tồn</button>';
 root.querySelectorAll('[data-line]').forEach(b=>b.onclick=async()=>{const actual=Number($('actual-'+b.dataset.line).value);if(!Number.isInteger(actual)||actual<0){notify('Số lượng không hợp lệ');return}try{await api(`/api/counts/${id}/lines/${b.dataset.line}`,'PATCH',{actual});notify('Đã lưu số lượng kiểm kê')}catch(err){notify(err.message)}});
 root.querySelectorAll('.list-item').forEach((el,i)=>{if(c.lines[i])rowPhoto(c.lines[i],el)});
 const countScan=$('scanForCount');if(countScan)countScan.onclick=()=>{activeCountId=id;activeCountDetail=c;selectTab('scan');$('scanResult').hidden=true;$('actionBox').hidden=true;$('scanCountBox').hidden=true;startScanner()};
 if(c.status==='OPEN'&&user.role==='ADMIN'){
  const cancel=document.createElement('button');cancel.className='secondary wide';cancel.textContent='Hủy phiếu';
  cancel.onclick=async()=>{const reason=prompt('Lý do hủy');if(!reason)return;try{await api('/api/counts/'+id+'/cancel','POST',{reason});loadCounts();showCount(id)}catch(e){notify(e.message)}};root.append(cancel);
 }
 const approve=$('approveCount');if(approve&&!c.lines.length)approve.textContent='Xác nhận ô trống';if(approve)approve.onclick=async()=>{if(!confirm('Xác nhận duyệt và điều chỉnh tồn kho?'))return;try{await api('/api/counts/'+id+'/approve','POST');notify('Đã duyệt');loadCounts();showCount(id)}catch(err){notify(err.message)}};
 }catch(err){notify(err.message)}}
// Trạng thái hiện dưới camera giúp phân biệt lỗi đọc ảnh và lỗi API.
function updateScannerStatus(message,kind='info'){
 if(!scannerStatusNode){
  scannerStatusNode=document.getElementById('scanStatus');
 }
 if(!scannerStatusNode)return;
 scannerStatusNode.textContent=message;
 scannerStatusNode.dataset.kind=kind;
}

function stopScanner(){
 ++scanGeneration;
 clearInterval(nativeTimer);
 nativeTimer=null;
 const video=$('scanVideo');
 video.pause();
 video.srcObject=null;
 nativeStream?.getTracks().forEach(track=>track.stop());
 nativeStream=null;
 scanStarting=scanBusy=false;
 $('nativeVideoContainer').hidden=true;
 $('scanPlaceholder').hidden=false;
 $('startScan').disabled=false;
 $('stopScan').disabled=true;
 window.khoMotion?.scan(false);
 updateScannerStatus('Camera đã dừng.');
}

async function startScanner(){
 if(scanStarting||nativeStream)return;
 clearScanResult();
 const generation=++scanGeneration;
 const current=()=>generation===scanGeneration;
 scanStarting=true;
 $('startScan').disabled=true;
 $('stopScan').disabled=false;
 updateScannerStatus('Đang mở camera sau…');
 const video=$('scanVideo');
 function fail(message){
  if(!current())return;
  stopScanner();
  updateScannerStatus(message,'error');
  notify(message);
 }
 try{
  if(!isSecureContext)throw Error('Hãy mở KhoQR bằng đường dẫn HTTPS.');
  if(!navigator.mediaDevices?.getUserMedia)throw Error('Hãy mở liên kết bằng Safari hoặc Chrome để sử dụng camera.');
  if(!window.jsQR)throw Error('Chưa tải được bộ đọc QR. Hãy tải lại trang.');
  const stream=await navigator.mediaDevices.getUserMedia({
   audio:false,video:{facingMode:{ideal:'environment'},width:{ideal:1280},height:{ideal:720}}
  });
  if(!current()){stream.getTracks().forEach(t=>t.stop());return}
  nativeStream=stream;
  stream.getVideoTracks()[0].onended=()=>fail('Camera bị ngắt. Nhấn Bắt đầu quét để mở lại.');
  $('scanResult').hidden=true;
  $('actionBox').hidden=true;
  $('scanPlaceholder').hidden=true;
  $('nativeVideoContainer').hidden=false;
  video.muted=true;
  video.playsInline=true;
  video.srcObject=stream;
  const canvas=document.createElement('canvas');
  const ctx=canvas.getContext('2d',{willReadFrequently:true});
  let lastFrame=performance.now(),lastTime=-1,ready=false,retryAt=0;
  const tick=async()=>{
   if(!current()||scanBusy)return;
   const now=performance.now();
   if(now-lastFrame>7000){
    fail('Không nhận được hình từ camera. Đóng ứng dụng đang dùng camera rồi thử lại.');
    return;
   }
   if(video.readyState<2||!video.videoWidth||!video.videoHeight||video.paused||video.currentTime===lastTime)return;
   lastTime=video.currentTime;
   lastFrame=now;
   if(now<retryAt)return;
   try{
    const ratio=Math.min(1,800/Math.max(video.videoWidth,video.videoHeight));
    const w=Math.round(video.videoWidth*ratio),h=Math.round(video.videoHeight*ratio);
    if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h}
    ctx.drawImage(video,0,0,w,h);
    const frame=ctx.getImageData(0,0,w,h);
    if(!ready){
     ready=true;
     window.khoMotion?.scan(true);
     updateScannerStatus('Đang quét • Đưa mã QR vào giữa khung hình.');
    }
    const hit=jsQR(frame.data,w,h,{inversionAttempts:'dontInvert'});
    if(!hit?.data)return;
    scanBusy=true;
    updateScannerStatus('Đã đọc mã • Đang tra cứu…');
    if(!await lookup(hit.data,generation)&&current()){
     scanBusy=false;
     retryAt=performance.now()+1500;
    }
   }catch{fail('Không đọc được hình ảnh. Hãy thử mở lại camera.')}
  };
  nativeTimer=setInterval(tick,145);
  await video.play();
 }catch(error){
  const messages={
   NotAllowedError:'Hãy cho phép camera trong cài đặt trang web của Safari rồi thử lại.',
   NotFoundError:'Không tìm thấy camera.',
   NotReadableError:'Camera đang bận. Đóng ứng dụng khác đang dùng camera rồi thử lại.'
  };
  fail(messages[error.name]||error.message);
 }finally{if(current())scanStarting=false}
}
window.addEventListener('pagehide',stopScanner);
document.addEventListener('visibilitychange',()=>{
 if(document.hidden&&(nativeStream||scanStarting))stopScanner();
});

$('reveal').onchange=()=>{$('password').type=$('reveal').checked?'text':'password'};
$('loginForm').addEventListener('submit',async e=>{e.preventDefault();try{await signIn($('username').value,$('password').value);$('loginError').textContent=''}catch(err){window.khoMotion?.error();$('loginError').textContent=err.message}});
document.querySelectorAll('[data-tab]').forEach(b=>b.addEventListener('click',()=>selectTab(b.dataset.tab)));
$('logoutBtn').onclick=()=>logout();$('startScan').onclick=()=>{
 try{if($('scanSound').checked){scanAudio ||= new AudioContext();scanAudio.resume().catch(()=>{})}else scanAudio?.suspend()}catch{}
 startScanner();
};$('stopScan').onclick=stopScanner;$('lookupBtn').onclick=()=>lookup($('manualCode').value);$('commitAction').onclick=commitAction;
$('commitScanCount').onclick=async()=>{
 if(!activeCountId||!scanned)return;
 const actual=Number($('scanCountActual').value);
 if(!Number.isInteger(actual)||actual<0){notify('Số lượng kiểm kê phải là số nguyên không âm');return}
 const p=scanned.product,pkg=scanned.package;
 const line=activeCountDetail?.lines?.find(l=>l.product_id===p.id&&(l.package_id||null)===(pkg?.id||null));
 try{
   if(line)await api(`/api/counts/${activeCountId}/lines/${line.id}`,'PATCH',{actual});
   else await api(`/api/counts/${activeCountId}/lines`,'POST',{product_id:p.id,package_id:pkg?.id||null,actual});
   activeCountDetail=await api('/api/counts/'+activeCountId);notify('Đã ghi số thực tế. Tiếp tục quét mã khác.');$('scanResult').hidden=true;$('scanCountBox').hidden=true;scanned=null;await startScanner();
 }catch(err){notify(err.message)}
};
$('leaveScanCount').onclick=()=>{activeCountId=null;activeCountDetail=null;$('scanCountBox').hidden=true;$('actionBox').hidden=true;selectTab('count')};
$('refreshStock').onclick=loadStocks;$('createCount').onclick=async()=>{const loc=Number($('countLoc').value);if(!loc){notify('Chưa tạo vị trí kho');return}try{const c=await api('/api/counts/start/'+loc,'POST');notify('Đã tạo '+c.code);await loadCounts();await showCount(c.id)}catch(err){notify(err.message)}};
const chat=$('chatDialog');
const chatControls=chat.querySelectorAll('.prompts button,#askForm button,#chatInput,#freshChat');
let chatSession=0,chatHistory=[];
let waitingTimer;
function stamp(node,started){
 const now=new Date();
 const time=document.createElement('time');
 time.dateTime=now.toISOString();
 time.textContent=now.toLocaleTimeString('vi-VN',{hour:'2-digit',minute:'2-digit',hour12:false});
 if(started!==undefined){
  const seconds=(performance.now()-started)/1000;
  time.textContent+=' · '+(seconds<.1?'dưới 0,1 giây':seconds.toFixed(1).replace('.',',')+' giây');
 }
 node.append(time);
}
function resetAssistant(){
 clearInterval(waitingTimer);
 chatSession++;chatHistory=[];
 chat.close();
 $('answers').replaceChildren();
 $('askForm').reset();
 chatControls.forEach(control=>control.disabled=false);
}
$('askWarehouse').onclick=()=>{
 chat.showModal();window.khoMotion?.enter(chat,16);
 $('chatInput').focus();
};
$('freshChat').onclick=()=>{
 chatHistory=[];
 $('answers').replaceChildren();
 $('askForm').reset();
 $('chatInput').focus();
};
function presentAnswer(reply,result,question){
 reply.textContent=result.answer;
 if(result.images){
  const lines=result.answer.split('\n');
  reply.replaceChildren();
  for(const line of lines){
   const node=document.createElement('span');
   node.textContent=line;
   node.style.display='flow-root';
   const sku=line.startsWith('• ')?line.slice(2).split(' · ')[0]:'';
   if(sku)rowPhoto({sku,image_url:result.images[sku]},node);
   reply.append(node);
  }
 }
 const item=result.product;
 if(item?.image?.startsWith('/media/')){
  const image=document.createElement('img');
  image.onerror=()=>image.remove();
  image.src=item.image;
  image.alt=item.name;
  enableZoom(image);
  image.style.cssText='display:block;width:100%;height:110px;object-fit:contain;margin:10px auto';
  reply.append(image);
 }
 for(const row of result.levels||[]){
  const label=document.createElement('span');
  label.style.display='block';
  label.textContent=row.sku+' · '+row.qty+' / '+row.minimum;
  const meter=document.createElement('progress');
  meter.max=Math.max(1,row.minimum);
  meter.value=row.qty;
  meter.style.cssText='display:block;width:100%;accent-color:#ed9627';
  meter.setAttribute('aria-label',label.textContent);
  reply.append(label,meter);
 }
 function action(title,handler){
  const b=document.createElement('button');
  b.type='button';b.textContent=title;b.onclick=handler;
  b.style.cssText='display:block;margin-top:8px;min-height:44px;width:100%';
  reply.append(b);
 }
 if(item){
  action('Hành trình '+item.sku,()=>ask('Lịch sử '+item.sku));
  if(can('reports'))action('Dự báo '+item.sku,()=>ask('Dự báo '+item.sku));
 }
 const tools=document.createElement('span');
 tools.className='response-tools';
 reply.append(tools);
 function tool(icon,title,fn){
  const button=document.createElement('button');
  button.type='button';button.title=title;button.setAttribute('aria-label',title);
  const img=document.createElement('img');
  img.src='/static/icons/'+icon+'.svg';img.alt='';img.width=19;img.height=19;
  button.append(img);button.onclick=()=>fn(button);tools.append(button);
  return button;
 }
 function rate(selected){
  api('/api/feedback','POST',{question,helpful:selected.title==='Hữu ích'}).catch(()=>notify('Chưa lưu được đánh giá'));
  for(const b of tools.querySelectorAll('[aria-pressed]'))b.setAttribute('aria-pressed',String(b===selected));
 }
 tool('helpful','Hữu ích',rate).setAttribute('aria-pressed','false');
 tool('wrong','Chưa đúng',rate).setAttribute('aria-pressed','false');
 if(navigator.clipboard)tool('copy','Sao chép',async b=>{
  try{
   await navigator.clipboard.writeText(result.answer);
   b.querySelector('img').src='/static/icons/check.svg';
   setTimeout(()=>b.querySelector('img').src='/static/icons/copy.svg',1400);
  }catch{window.getSelection()?.selectAllChildren(reply)}
 });
 tool('refresh','Trả lời lại',()=>ask(question));
}
$('closeChat').onclick=()=>chat.close();
function bubble(text,kind){
 const node=document.createElement('p');
 node.className=kind;
 node.textContent=text;
 if(kind==='question')stamp(node);
 $('answers').append(node);window.khoMotion?.enter(node);
 if($('answers').childElementCount>40)$('answers').firstElementChild.remove();
 node.scrollIntoView({block:'nearest'});
 return node;
}
async function ask(question){
 const text=question.trim();
 if(!user||!text||$('chatInput').disabled)return;
 const session=chatSession;
 $('chatInput').value='';
 chatControls.forEach(control=>control.disabled=true);
 bubble(text,'question');
 const started=performance.now();
 const reply=bubble('Đang trả lời · 0 giây','answer pending');
 waitingTimer=setInterval(()=>{
  reply.textContent='Đang trả lời · '+Math.floor((performance.now()-started)/1000)+' giây';
 },1000);
 try{
  const result=await api('/api/assistant','POST',{question:text,history:chatHistory,selected:scanned?.product?.sku||null});
  if(session===chatSession){
   presentAnswer(reply,result,text);window.khoMotion?.enter(reply);
   chatHistory=[...chatHistory,{question:text,reply:result.answer.slice(0,550)}].slice(-3);
  }
 }catch{
  if(session===chatSession)reply.textContent='Chưa lấy được dữ liệu. Kiểm tra kết nối với máy chủ KhoQR.';
 }finally{
  reply.classList.remove('pending');
  if(session===chatSession){
   clearInterval(waitingTimer);
   stamp(reply,started);
   chatControls.forEach(control=>control.disabled=false);
   if(chat.open)reply.scrollIntoView({block:'nearest'});
  }
 }
}
$('askForm').onsubmit=e=>{e.preventDefault();ask($('chatInput').value)};
chat.querySelectorAll('.prompts button').forEach(button=>button.onclick=()=>ask(button.textContent));
$('loginError').textContent='';
$('loginSubmit').disabled=false;
if(token)showApp();

function newId(){return Array.from(crypto.getRandomValues(new Uint32Array(4))).join('-')}
$('workBtn').onclick=()=>{
 $('profileDialog').close();
 const d=$('workDialog'),frame=d.querySelector('iframe');
 frame.onload=()=>{if(d.open&&token)frame.contentWindow.boot?.(token)};
 d.showModal();frame.src='/static/workbench.html?v=2';
};
$('workClose').onclick=()=>$('workDialog').close();
$('workDialog').onclose=()=>{$('workDialog').querySelector('iframe').src='about:blank';if(user)jobHome()};
$('scanLoc').onclick=()=>{
 if(!scanned?.product)return;
 pendingBin={code:scanned.code,quantity:$('actionQty').value,kind:$('actionKind').value};
 notify('Quét tem ô kho');startScanner();
};
function draftKey(){return 'khoqr-draft-'+user.id+'-'+user.username}
function getDraft(){return JSON.parse(localStorage.getItem(draftKey())||'null')}
function renderDraft(){
 const panel=$('draft');if(!user||!panel)return;
 let d;try{d=getDraft()}catch{return}
 panel.hidden=!d||!can(d.kind.toLowerCase());if(panel.hidden)return;
 panel.innerHTML='<h3>Phiếu nháp · '+(d.kind==='IN'?'Nhập':'Xuất')+'</h3><small>Lưu trên thiết bị. Kiểm tra lại trước khi gửi.</small>';
 d.lines.forEach((x,i)=>{
  const line=document.createElement('p');line.textContent=x.label+' × '+x.item.quantity+' ';
  const remove=document.createElement('button');remove.className='secondary';remove.textContent='Bỏ';
  remove.onclick=()=>{d.lines.splice(i,1);d.request_id=newId();if(d.lines.length)localStorage.setItem(draftKey(),JSON.stringify(d));else localStorage.removeItem(draftKey());renderDraft()};
  line.append(remove);panel.append(line);
 });
 const send=document.createElement('button');send.className='primary wide';send.textContent='Gửi phiếu · '+d.lines.length+' dòng';panel.append(send);
 send.onclick=async()=>{
  if(!confirm('Xác nhận ghi tồn cho toàn bộ phiếu?'))return;
  const key=draftKey(),session=token;panel.querySelectorAll('button').forEach(b=>b.disabled=true);$('addDraft').disabled=true;
  try{
   const r=await api('/api/receipts/'+d.kind,'POST',{request_id:d.request_id,items:d.lines.map(l=>l.item),note:d.note});
   if(JSON.parse(localStorage.getItem(key)||'null')?.request_id===d.request_id)localStorage.removeItem(key);
   if(session===token){notify('Đã lưu '+r.code);clearScanResult();jobHome()}
  }catch(e){notify(e.message+' · Phiếu vẫn còn trên thiết bị.')}
  finally{$('addDraft').disabled=false;renderDraft()}
 };
}
$('addDraft').onclick=()=>{
 if(!scanned?.product||$('commitAction').disabled)return notify('Kiểm tra lại số lượng và vị trí.');
 const kind=$('actionKind').value,p=scanned.product,pkg=scanned.package,loc=Number($('actionLoc').value),quantity=Number($('actionQty').value);
 const d=getDraft()||{kind,note:$('actionNote').value,lines:[]};
 if(d.kind!==kind)return notify('Hoàn tất phiếu hiện tại trước khi đổi nghiệp vụ.');
 const match=x=>x.location_id===loc&&(x.package_id||null)===(pkg?.id||null);
 if(d.lines.some(l=>l.item.product_id===p.id&&match(l.item)))return notify('Dòng đã có. Bỏ dòng cũ nếu cần đổi số lượng.');
 const expected=p.stock_by_location?.find(match)?.quantity??(pkg?.location_id===loc?pkg.quantity:0);
 d.lines.push({label:[p.sku,pkg?.code,$('actionLoc').selectedOptions[0].text].filter(Boolean).join(' · '),item:{product_id:p.id,location_id:loc,quantity,package_id:pkg?.id||null,expected}});
 d.request_id=newId();localStorage.setItem(draftKey(),JSON.stringify(d));renderDraft();clearScanResult();notify('Đã thêm dòng. Quét tiếp hoặc gửi phiếu.');startScanner();
};
if('serviceWorker' in navigator&&location.protocol==='https:')navigator.serviceWorker.register('/sw.js').catch(()=>{});
