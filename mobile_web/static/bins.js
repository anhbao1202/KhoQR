'use strict';
const mobileBins = (() => {
  const el = id => document.getElementById(id);
  const sheet = el('binSheet');
  let version=0, bins=[], inventory=[], byBin=new Map(), list=false, selected=null, source=null, busy=false;
  const admin=()=>user?.role==='ADMIN';
  const place=id=>bins.find(b=>b.id===id);
  const contents=id=>byBin.get(id)||[];
  const esc=value=>escapeHtml(value);

  function reset(){
    ++version;
    sheet.close();
    bins=[];inventory=[];byBin.clear();
    selected=source=null;
    for(const id of ['binSheet','binPlan','binGrid','binSummary','binKey','binZone'])el(id).replaceChildren();
    el('binPlan').hidden=el('binAdd').hidden=true;
    el('binQuery').value=el('binState').value='';
  }

  function link(parent,hint){
    const button=document.createElement('button');
    button.className='trace';
    button.textContent='Định vị trên sơ đồ';
    button.onclick=()=>selectTab('bins',hint);
    parent.append(button);
  }

  async function load(hint=null){
    reset();
    const request=version;
    el('binSummary').textContent='Đang tải vị trí…';
    try{
      const [places,rows]=await Promise.all([api('/api/locations'),api('/api/stocks')]);
      if(request!==version)return;
      bins=places;
      inventory=rows.filter(r=>r.quantity>0);
      for(const row of inventory){
        if(!byBin.has(row.location_id))byBin.set(row.location_id,[]);
        byBin.get(row.location_id).push(row);
      }
      el('binZone').add(new Option('Tất cả khu',''));
      for(const zone of new Set(bins.map(b=>b.zone)))el('binZone').add(new Option([bins.find(x=>x.zone===zone)?.site,zone].filter(Boolean).join(' · '),zone));
      el('binAdd').hidden=!admin();
      el('binQuery').value=hint?.query||'';
      if(hint?.free)el('binState').value='free';
      selected=hint?.id||null;
      render();
      if(place(selected))details(selected);
    }catch(error){
      if(request===version)el('binSummary').textContent='Không tải được kho. Hãy làm mới.';
    }
  }

  function parcel(full){
    return `<svg viewBox="0 0 72 59" aria-hidden="true">
      <path fill="#071829" opacity=".55" d="M2 42 38 27 71 43 36 59Z"/>
      <path fill="#507395" d="M2 37 36 21 70 37 70 42 36 58 2 42Z"/>
      <path fill="#bfd3e6" d="M2 37 36 21 70 37 36 53Z"/>
      ${full?`<path fill="currentColor" d="M6 15 36 1 66 15 66 36 36 51 6 36Z"/>
      <path fill="#061a33" opacity=".21" d="M6 15 36 29 36 51 6 36Z"/>
      <path fill="#061a33" opacity=".43" d="M66 15 36 29 36 51 66 36Z"/>
      <path fill="#fff" opacity=".6" d="M18 21 48 7 55 10 25 24 25 31 18 28Z"/>
      <path fill="#fff" d="M44 30 57 24V32L44 38Z"/>
      <path stroke="#1d4054" stroke-width="1.4" d="M47 30v5m3-6v5m4-7v5"/>`:
      '<path fill="none" stroke="#33536d" stroke-dasharray="4 2" d="M10 37 36 25 62 37 36 49Z"/>'}
      </svg>`;
  }

  function render(){
    const q=normalizeSearch(el('binQuery').value.trim()), zone=el('binZone').value, state=el('binState').value;
    const visible=bins.filter(b=>{
      const rows=contents(b.id);
      return (!zone||b.zone===zone)&&(!state||(state==='full')===!!rows.length)&&
        (!q||normalizeSearch([b.label,...rows.flatMap(r=>[r.name,r.sku,r.package_code])].join(' ')).includes(q));
    });
    const used=visible.filter(b=>contents(b.id).length).length;
    el('binSummary').textContent=visible.length+' ô · '+(visible.length-used)+' trống';
    el('binMode').textContent=list?'Sơ đồ 3D':'Danh sách';
    el('binKey').innerHTML=source?'<span>Ô đi</span><span>Chọn ô nhận</span>':'<span>Có hàng</span><span>Trống</span><span>Đang chọn</span>';
    const groups=new Map();
    for(const b of visible){
      const name=JSON.stringify([b.zone,b.shelf]);
      if(!groups.has(name))groups.set(name,[]);
      groups.get(name).push(b);
    }
    el('binGrid').classList.toggle('flat',list);
    el('binGrid').innerHTML=Array.from(groups.values(),group=>{
      const buttons=group.map(b=>{
        const full=contents(b.id).length>0, origin=b.id===source?.location_id;
        const status=origin?'Ô đi':full?'Có hàng':'Trống';
        return `<button data-bin="${b.id}" aria-label="${esc(b.label)} · ${status}" aria-pressed="${b.id===selected}" class="${origin?'origin':full?'full':'free'}">
          ${parcel(full)}${b.rule?'<small style="color:'+(b.rule.used>=b.rule.limit?'#ffba55':'inherit')+'">'+Math.round(100*b.rule.used/Math.max(1,b.rule.limit))+'%</small>':''}<b>${esc(b.bin)}</b>${list?'<small>'+status+'</small>':''}</button>`;
      }).join('');
      return `<div class="bin-rack"><h3>${esc(group[0].zone)} · ${esc(group[0].shelf)}</h3><div>${buttons}</div></div>`;
    }).join('')||'<p>Không có ô phù hợp.</p>';
  }

  function open(title,html){
    sheet.innerHTML=`<div class="bin-title"><h3 id="binHeading">${esc(title)}</h3><button id="binClose" aria-label="Đóng">×</button></div>${html}<p id="binError" role="alert"></p>`;
    el('binClose').onclick=()=>sheet.close();
    if(!sheet.open)sheet.showModal();
    sheet.scrollTop=0;
  }

  function details(id){
    const b=place(id), rows=contents(id);
    if(!b)return;
    open(b.label,`<div id="binProducts"></div>`+(admin()?'<div class="bin-actions"><button id="binEdit">Sửa vị trí</button><button id="binDelete">Xóa vị trí</button></div>':''));
    if(!rows.length)el('binProducts').textContent='Ô trống · Chưa có hàng';
    if(b.rule)el('binProducts').insertAdjacentText('afterbegin',b.rule.sku+' · '+b.rule.used+'/'+b.rule.limit+' '+b.rule.unit+' ');
    for(const row of rows){
      const card=document.createElement('article');
      card.className='bin-product';
      card.innerHTML=`<div><strong>${esc(row.name)}</strong><small>${esc(row.sku)} · ${esc(row.package_code||'Hàng rời')}</small><b>${row.quantity} ${esc(row.unit)}</b></div>`;
      card.prepend(productPhoto(row));
      if(can('transfer')){
        const move=document.createElement('button');
        move.className='primary move-item';
        move.textContent='Điều chuyển';
        move.onclick=()=>{
          source=row;selected=null;
          sheet.close();
          el('binState').value=el('binQuery').value=el('binZone').value='';
          el('binAdd').hidden=true;
          el('binPlan').hidden=false;
          el('binPlan').innerHTML=`<strong>${esc(row.sku)} · ${esc(row.name)}</strong><small>Từ ${esc(b.label)} · ${row.quantity} ${esc(row.unit)}</small><div class="bin-actions"><select id="binTarget" aria-label="Ô nhận"><option value="">Chọn ô nhận</option></select><button id="binQR">Quét ô</button><button id="binCancel">Hủy</button></div>`;
          for(const target of bins)if(target.id!==id)el('binTarget').add(new Option(target.label,target.id));
          el('binTarget').onchange=e=>{if(e.target.value)choose(Number(e.target.value));e.target.value=''};
          el('binQR').onclick=()=>{
            selectTab('scan');pendingMove=row;startScanner();
          };
          el('binCancel').onclick=()=>{source=null;selected=id;el('binPlan').hidden=true;el('binAdd').hidden=!admin();render()};
          render();window.scrollTo(0,0);
        };
        card.append(move);
      }
      el('binProducts').append(card);
    }
    if(admin()){
      el('binEdit').onclick=()=>edit(b);
      el('binDelete').onclick=()=>{
        open('Xóa vị trí?',`<p>${esc(b.label)}</p><button id="binSave">Xác nhận xóa</button>`);
        el('binSave').onclick=()=>submit('/api/locations/'+id,'DELETE');
      };
    }
  }

  function edit(b){
    if(!admin())return;
    const fields={zone:'Khu vực',shelf:'Kệ',bin:'Ô'};
    open(b?'Sửa vị trí':'Thêm vị trí',Object.entries(fields).map(([key,label])=>
      '<label>'+label+'<input required maxlength="60" name="'+key+'" value="'+esc(b?.[key])+'"></label>'
    ).join('')+'<button class="primary" id="binSave">Lưu vị trí</button>');
    el('binSave').onclick=()=>{
      const body={};
      for(const field of sheet.querySelectorAll('input')){
        if(!field.value.trim()){field.focus();el('binError').textContent='Nhập đủ khu, kệ và ô.';return}
        body[field.name]=field.value.trim();
      }
      submit(b?'/api/locations/'+b.id:'/api/locations',b?'PUT':'POST',body);
    };
  }

  function choose(id){
    if(busy||!place(id))return;
    if(source?.location_id===id)return notify('Chọn ô nhận khác ô đi.');
    selected=id;
    render();
    if(!source)return details(id);
    const r=source;
    const current=contents(id).filter(x=>x.product_id===r.product_id).reduce((n,x)=>n+x.quantity,0);
    open('Kiểm tra điều chuyển',`
      <strong>${esc(r.sku)} · ${esc(r.name)}</strong>
      <p>Đi · ${esc(place(r.location_id).label)}<br>Đến · ${esc(place(id).label)}</p>
      <label>${r.package_id?'Nguyên kiện '+esc(r.package_code):'Số lượng'} (${esc(r.unit)})
      <input id="binQty" type="number" inputmode="numeric" min="1" max="${r.quantity}" step="1" value="${r.package_id?r.quantity:1}" ${r.package_id?'disabled':''}></label>
      <p id="binPreview" aria-live="polite"></p>
      <button id="binSave" class="primary">Xác nhận điều chuyển</button>`);
    const qty=el('binQty');
    function preview(){
      const n=qty.valueAsNumber;
      const valid=Number.isInteger(n)&&n>0&&n<=r.quantity&&(!r.package_id||n===r.quantity);
      el('binSave').disabled=!valid||busy;
      el('binPreview').textContent=valid?
        'Sau chuyển · Nguồn còn '+(r.quantity-n)+' · Tổng mã tại ô nhận '+(current+n)+' '+r.unit:
        'Nhập số nguyên từ 1 đến '+r.quantity+'.';
      return valid;
    }
    qty.oninput=preview;
    preview();
    el('binSave').onclick=()=>{
      if(!preview()||!can('transfer'))return;
      submit('/api/transfers','POST',{note:'Điều chuyển từ mobile',items:[{
        product_id:r.product_id,package_id:r.package_id||null,from_location_id:r.location_id,
        to_location_id:id,quantity:qty.valueAsNumber
      }]});
    };
  }

  async function submit(path,method,body){
    if(busy)return;
    const request=version, row=source, target=selected;
    const route=row?place(row.location_id).label+' → '+place(target).label:'';
    busy=true;
    const controls=Array.from(sheet.querySelectorAll('button:enabled,input:enabled'));
    controls.forEach(c=>c.disabled=true);
    el('binError').textContent='Đang lưu…';
    let result;
    try{
      result=await api(path,method,body);
    }catch(error){
      if(request===version){
        controls.forEach(c=>c.disabled=false);
        el('binError').textContent=error.message;
      }
      return;
    }finally{busy=false}
    if(request!==version)return;
    clearScanResult();
    const refresh=load();
    const next=version;
    await refresh;
    if(next!==version)return;
    if(!row){
      notify('Đã cập nhật vị trí.');
      try{await loadLocations()}catch{notify('Đã lưu. Hãy tải lại danh sách vị trí.')}
      return;
    }
    open('Đã điều chuyển',`
      <strong>${esc(result.code)} · ${esc(row.sku)}</strong>
      <p>${body.items[0].quantity} ${esc(row.unit)} · ${esc(row.name)}</p>
      <div class="bin-flight" aria-hidden="true">${parcel(true)}</div>
      <p>${esc(route)}</p>
      <button class="primary" id="binDone">${place(target)?'Xem ô nhận':'Tải lại sơ đồ'}</button>`);
    el('binDone').onclick=()=>place(target)?choose(target):load({id:target});
  }

  sheet.oncancel=e=>{if(busy)e.preventDefault()};
  el('binGrid').onclick=e=>{
    const cell=e.target.closest('[data-bin]');
    if(cell)choose(Number(cell.dataset.bin));
  };
  el('binQuery').oninput=render;
  el('binZone').onchange=el('binState').onchange=render;
  el('binMode').onclick=()=>{list=!list;render()};
  el('binRefresh').onclick=()=>load();
  el('binAdd').onclick=()=>edit(null);
  return {reset,link,load};
})();
