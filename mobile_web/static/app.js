'use strict';
const $ = (id)=>document.getElementById(id);
const escapeHtml = (s)=>String(s??'').replace(/[&<>"']/g, ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
let token=sessionStorage.getItem('khoqr_token')||'', user=null, locations=[], scanned=null, html5scanner=null, nativeStream=null, nativeTimer=null, activeCountId=null, activeCountDetail=null, scanBusy=false, scanStarting=false, scanGeneration=0, scannerStatusNode=null;
async function api(path,method='GET',body){
 const response=await fetch(path,{method,headers:{'Authorization':'Bearer '+token,...(body?{'Content-Type':'application/json'}:{})},body:body?JSON.stringify(body):undefined});
 let out;try{out=await response.json()}catch{out={detail:'Không đọc được phản hồi'}}
 if(!response.ok){if(response.status===401){logout(false)}throw Error(out.detail||'Lỗi kết nối API')}
 return out;
}
function notify(message){const e=$('toast');e.textContent=message;e.style.display='block';clearTimeout(e._h);e._h=setTimeout(()=>e.style.display='none',4000)}
function logout(message=true){clearHub();stopScanner();activeCountId=null;activeCountDetail=null;token='';user=null;sessionStorage.removeItem('khoqr_token');$('appSection').hidden=true;$('loginSection').hidden=false;$('currentUser').textContent='';if(message)notify('Đã đăng xuất')}
async function signIn(name,pw){const res=await fetch('/api/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:name,password:pw})});const data=await res.json();if(!res.ok)throw Error(data.detail||'Đăng nhập thất bại');token=data.access_token;user=data.user;sessionStorage.setItem('khoqr_token',token);showApp()}
async function showApp(){if(!user){try{user=await api('/api/auth/me')}catch{return}}$('loginSection').hidden=true;$('appSection').hidden=false;$('currentUser').textContent=user.full_name+' ('+user.role+')';$('profile').textContent=$('currentUser').textContent;await loadLocations();selectTab('home')}
async function loadLocations(){locations=await api('/api/locations');for(const id of ['actionLoc','countLoc','toLoc'])$(id).innerHTML=locations.map(l=>`<option value="${l.id}">${escapeHtml(l.label)}</option>`).join('')}
function selectTab(name){pageTitle(name);if(['home','ai','tasks'].includes(name))renderHub(name).catch(e=>notify(e.message));if(name!=='scan'&&activeCountId){activeCountId=null;activeCountDetail=null;$('scanCountBox').hidden=true}for(const x of document.querySelectorAll('[data-tab]'))x.classList.toggle('selected',x.dataset.tab===name);for(const x of document.querySelectorAll('section[id^="panel-"]'))x.hidden=x.id!==`panel-${name}`;if(name!=='scan')stopScanner();if(name==='stock')loadStocks();if(name==='count')loadCounts();if(name==='history')loadHistory()}
function row(label,value){return `<div class="detail-row"><span>${escapeHtml(label)}</span><strong>${escapeHtml(value)}</strong></div>`}
function parseCode(value){let v=String(value||'').trim();if(v.startsWith('http')){try{const u=new URL(v);v=decodeURIComponent(u.pathname.split('/').pop())}catch{}}
 if(/^KHOQR:[PK]:/i.test(v))return v;
 if(v.length>0&&!v.includes(':'))return v;return v}
async function lookup(input){
 scanned=null;
 for(const id of ['scanResult','actionBox','scanCountBox'])$(id).hidden=true;
 const code=parseCode(input);
 if(!code){notify('Chưa có mã QR');return false}
 try{
  const result=await api('/api/qrs/lookup/'+encodeURIComponent(code));if(result.kind==='LOCATION'){await stopScanner();$('actionLoc').value=$('countLoc').value=result.location.id;notify(result.location.label);return true}scanned=result;
  const p=result.product, pkg=result.package, group=result.kind==='PACKAGE'?'KIỆN HÀNG':'SẢN PHẨM';
  $('scanResult').hidden=false;$('scanResult').innerHTML=`<span class="tag">${group}</span><h3>${escapeHtml(p.name)}</h3>`+row('Mã sản phẩm',p.sku)+row('Danh mục',p.category)+row('Tồn toàn kho',p.quantity+' '+p.unit)+(pkg?row('Mã kiện',pkg.code)+row('Tồn trong kiện',pkg.quantity+' '+p.unit)+row('Vị trí kiện',pkg.location||'Chưa nhập kho'):row('Tồn theo vị trí',(p.stock_by_location||[]).map(s=>s.location+': '+s.quantity).join(' • ')||'Chưa có'));
  if(activeCountId){
   const line=activeCountDetail?.lines?.find(l=>l.product_id===p.id&&(l.package_id||null)===(pkg?.id||null));
   $('actionBox').hidden=true;$('scanCountBox').hidden=false;
   $('scanCountActual').value=String(line?.actual??line?.expected??pkg?.quantity??0);
   $('scanCountInfo').textContent=line?'Đã tìm thấy dòng kiểm kê • Theo máy: '+line.expected:'Không có trong tồn dự kiến. Có thể bổ sung hàng phát hiện thực tế.';
  }else{
   $('scanCountBox').hidden=true;$('actionBox').hidden=user.role==='KIEM_KE';
   $('packageHint').textContent=pkg?'Thao tác chỉ tác động lên kiện '+pkg.code:'Mã sản phẩm: thao tác với hàng rời. Nếu hàng nằm trong kiện, hãy quét QR kiện.';
  }
  if(pkg&&pkg.location_id)$('actionLoc').value=String(pkg.location_id);
  await stopScanner();
  updateScannerStatus('Đã nhận diện: '+code, 'success');
  $('scanResult').scrollIntoView({behavior:'smooth',block:'start'});
  return true;
 }catch(err){
  console.warn('KhoQR QR lookup:',err);
  updateScannerStatus('Đã đọc mã '+code+' nhưng tra cứu thất bại: '+err.message, 'error');
  notify('Đọc được QR nhưng không tra cứu được: '+err.message);
  return false;
 }
}
async function commitAction(){if(!scanned){notify('Hãy quét mã trước');return}const p=scanned.product,pkg=scanned.package;
 const qty=Number($('actionQty').value),loc=Number($('actionLoc').value);if(!Number.isInteger(qty)||qty<=0||!loc){notify('Số lượng hoặc vị trí không hợp lệ');return}
 try{const out=$('actionKind').value==='MOVE'?await api('/api/transfers','POST',{note:$('actionNote').value,items:[{product_id:p.id,from_location_id:loc,to_location_id:Number($('toLoc').value),package_id:pkg?.id||null,quantity:qty}]}):await api('/api/receipts/'+$('actionKind').value,'POST',{note:$('actionNote').value,items:[{product_id:p.id,location_id:loc,package_id:pkg?.id||null,quantity:qty}]});
 notify('Đã lưu phiếu '+out.code);await lookup(scanned.code)}catch(err){notify(err.message)}}
async function loadStocks(){try{const q=$('stockSearch').value.trim(),rows=await api('/api/stocks'+(q?'?q='+encodeURIComponent(q):''));$('stockList').innerHTML=rows.length?rows.map(s=>`<div class="list-item"><strong>${escapeHtml(s.sku)} – ${escapeHtml(s.name)}</strong><small>${escapeHtml(s.location)} • ${escapeHtml(s.package_code||'Hàng rời')}</small><div class="mini">Tồn: <b>${s.quantity} ${escapeHtml(s.unit)}</b></div></div>`).join(''):'<div class="list-item">Không có hàng tồn phù hợp.</div>'}catch(err){notify(err.message)}}
async function loadHistory(){try{const rows=await api('/api/movements?limit=60');$('historyList').innerHTML=rows.map(r=>`<div class="list-item"><strong>${escapeHtml(r.action)} • ${escapeHtml(r.sku)} <span class="badge">${r.delta>0?'+':''}${r.delta}</span></strong><small>${escapeHtml(r.reference)} • ${escapeHtml(r.created_at.replace('T',' ').slice(0,16))}</small></div>`).join('')||'<div class="list-item">Chưa có lịch sử.</div>'}catch(err){notify(err.message)}}
async function loadCounts(){try{const counts=await api('/api/counts');$('countList').innerHTML=counts.map(c=>`<div class="list-item"><strong>${escapeHtml(c.code)} <span class="badge">${escapeHtml(c.status)}</span></strong><small>Vị trí #${c.location_id}</small><button class="secondary" data-count="${c.id}">Xem phiếu</button></div>`).join('')||'<div class="list-item">Chưa có phiếu kiểm kê.</div>';
 document.querySelectorAll('[data-count]').forEach(b=>b.onclick=()=>showCount(+b.dataset.count))}catch(err){notify(err.message)}}
async function showCount(id){try{const c=await api('/api/counts/'+id);const root=$('countDetail');root.hidden=false;root.innerHTML=`<h3>${escapeHtml(c.code)} – ${escapeHtml(c.status)}</h3>`+c.lines.map(l=>`<div class="list-item"><strong>${escapeHtml(l.sku)} – ${escapeHtml(l.name)}</strong><small>Kiện: ${escapeHtml(l.package_id??'Hàng rời')} • Hệ thống: ${l.expected}</small><div class="inline"><input type="number" min="0" value="${l.actual??l.expected}" id="actual-${l.id}" ${c.status!=='OPEN'?'disabled':''}><button class="secondary" data-line="${l.id}" ${c.status!=='OPEN'?'disabled':''}>Lưu</button></div></div>`).join('');
 if(c.status==='OPEN')root.innerHTML+='<button class="secondary wide" id="scanForCount">⌗ Quét QR để kiểm kê</button>';
 if(c.status==='OPEN'&&isLead())root.innerHTML+='<button class="primary wide" id="approveCount">Duyệt và cập nhật tồn</button>';
 root.querySelectorAll('[data-line]').forEach(b=>b.onclick=async()=>{const actual=$('actual-'+b.dataset.line).valueAsNumber;if(!Number.isInteger(actual)||actual<0){notify('Số lượng không hợp lệ');return}try{await api(`/api/counts/${id}/lines/${b.dataset.line}`,'PATCH',{actual});notify('Đã lưu số lượng kiểm kê')}catch(err){notify(err.message)}});
 const countScan=$('scanForCount');if(countScan)countScan.onclick=()=>{activeCountId=id;activeCountDetail=c;selectTab('scan');$('scanResult').hidden=true;$('actionBox').hidden=true;$('scanCountBox').hidden=true;startScanner()};
 if(c.status==='OPEN' && isLead()){
   const cancel=document.createElement('button');
   cancel.className='secondary wide';
   cancel.textContent='Hủy phiếu kiểm kê';
   root.append(cancel);
   cancel.onclick=async()=>{
     if(!confirm('Hủy phiếu này và giữ nguyên tồn kho?'))return;
     try{
       await api('/api/counts/'+id+'/cancel','POST');
       notify('Đã hủy phiếu kiểm kê');
       await loadCounts();
       await showCount(id);
     }catch(err){notify(err.message)}
   };
 }
 const approve=$('approveCount');if(approve)approve.onclick=async()=>{if(!confirm('Xác nhận duyệt và điều chỉnh tồn kho?'))return;try{await api('/api/counts/'+id+'/approve','POST');notify('Đã duyệt');loadCounts();showCount(id)}catch(err){notify(err.message)}};
 }catch(err){notify(err.message)}}
// Trạng thái hiện dưới camera giúp phân biệt lỗi đọc ảnh và lỗi API.
function updateScannerStatus(message,kind='info'){
 if(!scannerStatusNode){
  scannerStatusNode=document.getElementById('scanStatus');
 }
 if(!scannerStatusNode)return;
 scannerStatusNode.textContent=message;
 scannerStatusNode.style.color=kind==='error'?'#B42336':kind==='success'?'#087F5B':'#4E6382';
}

// Chỉ xử lý một QR mỗi lần, tránh Safari gọi callback nhiều lần trong một khung hình.
function handleDetectedCode(raw){
 if(scanBusy||!raw)return;
 scanBusy=true;
 const code=parseCode(raw);
 updateScannerStatus('Đã đọc QR: '+code+' • Đang tra cứu...', 'info');
 // Tách khỏi callback thư viện quét để không dừng camera ngay trong vòng lặp nhận diện.
 setTimeout(async()=>{
  const ok=await lookup(code);
  if(!ok){
   // Giữ camera hoạt động để quét lại nếu mã bị sai hoặc API chưa phản hồi.
   scanBusy=false;
  }
 },0);
}

async function loadQrLibrary(){
 if(window.Html5Qrcode)return;
 // Chỉ tải một lần; nếu thất bại cho phép thử lại ở lần bấm sau.
 if(!window.khoqrQrLoader){
  window.khoqrQrLoader=new Promise((resolve,reject)=>{
   const s=document.createElement('script');
   s.src='https://cdn.jsdelivr.net/npm/html5-qrcode@2.3.8/html5-qrcode.min.js';
   s.onload=()=>window.Html5Qrcode?resolve():reject(Error('Thư viện QR không khởi tạo'));
   s.onerror=()=>reject(Error('Không tải được thư viện QR từ CDN'));
   document.head.appendChild(s);
  }).catch(e=>{window.khoqrQrLoader=null;throw e});
 }
 return window.khoqrQrLoader;
}

async function startScanner(){
 if(scanStarting)return;
 scanStarting=true;
 try{
  await stopScanner();
  scanBusy=false;
  const placeholder=$('scanPlaceholder');if(placeholder)placeholder.hidden=true;
  $('scanResult').hidden=true;
  updateScannerStatus('Đang khởi động camera...');
  if(!window.isSecureContext){
   throw Error('Camera trên iPhone cần mở bằng HTTPS');
  }
  let html5Error=null;
  try{
   await loadQrLibrary();
   const scanner=new Html5Qrcode('reader',{verbose:false});
   html5scanner=scanner;
   // Quét toàn bộ khung hình: tránh qrbox cắt mất QR trên Safari khi màn hình co giãn.
   await scanner.start(
    {facingMode:'environment'},
    {
     // 12 lan giai ma moi giay la muc can bang tot tren iPhone.
     fps:12,
     aspectRatio:1.3333333,
     // Gioi han vung giai ma o trung tam: it pixel hon, nhan dien nhanh hon.
     qrbox:(width,height)=>{
      const side=Math.max(140,Math.min(260,Math.floor(Math.min(width,height)*0.82)));
      return {width:side,height:side};
     },
     disableFlip:true
    },
    handleDetectedCode,
    ()=>{}
   );
   updateScannerStatus('Camera đang quét nhanh • Canh QR ngay giữa khung hình');
   return;
  }catch(err){
   html5Error=err;console.warn('html5-qrcode:',err);
   if(html5scanner){try{await html5scanner.stop()}catch{}try{html5scanner.clear()}catch{}html5scanner=null}
  }
  // BarcodeDetector là phương án dự phòng khi thư viện chính không tải/không khởi động.
  if('BarcodeDetector' in window&&navigator.mediaDevices?.getUserMedia){
   try{
    const detector=new BarcodeDetector({formats:['qr_code']});
    nativeStream=await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'}},audio:false});
    const video=$('scanVideo');video.srcObject=nativeStream;
    $('nativeVideoContainer').hidden=false;
    await video.play();
    let detecting=false;
    nativeTimer=setInterval(async()=>{
     if(detecting||scanBusy||video.readyState<2)return;
     detecting=true;
     try{const codes=await detector.detect(video);if(codes.length)handleDetectedCode(codes[0].rawValue)}
     catch(err){console.warn('BarcodeDetector:',err)}finally{detecting=false}
    },220);
    updateScannerStatus('Camera đang quét (chế độ dự phòng) • Đưa QR vào giữa hình');
    return;
   }catch(err){console.warn('Native camera:',err)}
  }
  throw Error('Không thể mở bộ quét. '+(html5Error?.message||'Kiểm tra quyền camera, HTTPS và kết nối Internet'));
 }catch(err){
  if($('scanPlaceholder'))$('scanPlaceholder').hidden=false;
  updateScannerStatus(err.message,'error');notify(err.message);
 }finally{scanStarting=false}
}

async function stopScanner(){
 if(nativeTimer){clearInterval(nativeTimer);nativeTimer=null}
 if(nativeStream){nativeStream.getTracks().forEach(t=>t.stop());nativeStream=null}
 if($('nativeVideoContainer'))$('nativeVideoContainer').hidden=true;
 if(html5scanner){const scanner=html5scanner;html5scanner=null;
  try{await scanner.stop()}catch(err){console.debug('stop scanner:',err)}
  try{scanner.clear()}catch(err){console.debug('clear scanner:',err)}
 }
 if($('scanPlaceholder'))$('scanPlaceholder').hidden=false;
}
$('loginForm').addEventListener('submit',async e=>{e.preventDefault();try{await signIn($('username').value,$('password').value);$('password').value='';$('loginError').textContent=''}catch(err){$('loginError').textContent=err.message}});
document.querySelectorAll('[data-tab]').forEach(b=>b.addEventListener('click',()=>selectTab(b.dataset.tab)));
$('logoutBtn').onclick=()=>logout();$('startScan').onclick=startScanner;$('stopScan').onclick=stopScanner;$('lookupBtn').onclick=()=>lookup($('manualCode').value);$('commitAction').onclick=commitAction;
$('commitScanCount').onclick=async()=>{
 if(!activeCountId||!scanned)return;
 const actual=$('scanCountActual').valueAsNumber;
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
$('actionKind').onchange=()=>{$('destination').hidden=$('actionKind').value!=='MOVE'};
