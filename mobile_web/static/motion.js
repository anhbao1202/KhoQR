// Enhancement only: authentication, scanning and stock changes work without GSAP.
window.khoMotion = (() => {
 const g=window.gsap, flip=window.Flip;
 const media=matchMedia('(prefers-reduced-motion: reduce)');
 const enabled=()=>g && !media.matches;
 const get=id=>document.getElementById(id);
 if(g && flip)g.registerPlugin(flip);
 const active=new Set();
 function track(tween){
  active.add(tween);
  const done=()=>active.delete(tween);
  tween.eventCallback('onComplete',done);
  tween.eventCallback('onInterrupt',done);
 }
 function enter(el,dy=10){
  if(!enabled()||!el||el.hidden)return;
  track(g.fromTo(el,{y:dy,opacity:0.45},{y:0,opacity:1,duration:.21,ease:'power2.out',overwrite:true,clearProps:'transform,opacity'}));
 }
 const marker=document.createElement('i');
 marker.className='tab-marker';
 marker.setAttribute('aria-hidden','true');
 function tab(name){
  const tab=document.querySelector('.tabs .selected');
  if(!tab)return;
  const state=enabled() && flip && marker.offsetWidth?flip.getState(marker):null;
  tab.append(marker);
  if(state)track(flip.from(state,{duration:.24,ease:'power2.out',absolute:true}));
  enter(get('panel-'+name));
 }
 function scan(on){
  get('scanner').classList.toggle('scanning',on);
 }
 function success(){
  const result=get('scanResult');
  enter(result,20);
  if(enabled())track(g.fromTo(result,{borderColor:'#059669'},{borderColor:'#d9e2ee',duration:.85,overwrite:'auto',clearProps:'borderColor'}));
 }
 function error(){
  if(enabled())track(g.to(get('password'),{keyframes:{x:[0,-5,4,-3,0]},duration:.26,overwrite:true,clearProps:'transform'}));
 }
 media.addEventListener?.('change',()=>{if(media.matches)for(const t of [...active])t.progress(1)});
 if(enabled()){
  const tl=g.timeline({defaults:{duration:.28,ease:'power2.out',clearProps:'transform,opacity'}});
  tl.from('.brand',{opacity:0,y:-7}).from('.login-art img',{opacity:0,y:-12},.04)
    .from('.login-form-card',{opacity:.4,y:10},.1);
  track(tl);
 }
 return {enter,tab,scan,success,error};
})();
