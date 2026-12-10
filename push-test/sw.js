self.addEventListener('install',e=>e.waitUntil(self.skipWaiting()));
self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));
self.addEventListener('push',e=>{
 e.waitUntil(self.registration.showNotification('핫딜다모아24 테스트 알림',{
  body:'휴대폰 알림이 도착했어요. 실제 상품 가격은 변경되지 않았어요.',
  icon:'/icons/icon-192.png',tag:'hd24-owner-push-test'
 }));
});
self.addEventListener('notificationclick',e=>{
 e.notification.close();
 e.waitUntil(self.clients.openWindow(new URL('./index.html#received',self.registration.scope).href));
});