const name='khoqr-static-1';
self.addEventListener('fetch',event=>{
 const u=new URL(event.request.url);
 if(event.request.method!=='GET'||u.origin!==location.origin||!u.pathname.startsWith('/static/'))return;
 event.respondWith(caches.open(name).then(async cache=>{
  try{
   const response=await fetch(event.request);
   if(response.ok)await cache.put(event.request,response.clone());
   return response;
  }catch{return (await cache.match(event.request))||Response.error()}
 }));
});