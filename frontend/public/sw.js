// Service worker do Nitro: recebe as notificações, mesmo com o app fechado.
// De propósito NÃO guarda páginas em cache: o app sempre abre na versão mais nova.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));

self.addEventListener("push", (e) => {
  let d = {};
  try {
    d = e.data.json();
  } catch {
    // sem conteúdo legível: mostra o aviso genérico (o iPhone exige mostrar algo)
  }
  e.waitUntil(
    self.registration.showNotification(d.titulo || "Nitro", {
      body: d.corpo || "Você tem uma novidade no Nitro.",
      icon: "/icon-192.png",
      badge: "/badge-96.png",
      data: { url: d.url || "/" },
    })
  );
});

self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  const url = e.notification.data?.url || "/";
  e.waitUntil(
    (async () => {
      const abertas = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
      if (abertas.length === 0) return self.clients.openWindow(url);
      // app já aberto: troca de página sem recarregar (não perde o que estava sendo feito)
      const janela = await abertas[0].focus();
      janela.postMessage({ tipo: "nitro-abrir", url });
    })()
  );
});
