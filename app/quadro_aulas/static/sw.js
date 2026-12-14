/** * SIAGE PWA - Service Worker Profissional 
 * Toda vez que você mudar o CSS, HTML ou IMAGENS, mude a versão abaixo.
 */
// const CACHE_NAME = 'siage-pwa-v1.3'; // update: Forçando a quebra de cache
const CACHE_NAME = 'siage-cache-v2-tailwind'; // Mudar esse nome FORÇA a atualização do App
const urlsToCache = [
  '/',
  // Adicionamos ?v=1.3 no final para enganar o navegador e forçar o download da versão nova
  '/static/manifest.json?v=1.3',
  '/static/3greico.png?v=1.3',
  '/static/favicon.png?v=1.3',
  '/static/icon-192x192.png?v=1.3',
  '/static/icon-512x512.png?v=1.3'
];

// 1. INSTALAÇÃO: Baixa os arquivos e força a atualização
self.addEventListener('install', event => {
  // O skipWaiting() faz com que o novo SW não fique "esperando" o usuário fechar o site
  self.skipWaiting();
  
  event.waitUntil(
    caches.open(CACHE_NAME).then(cache => {
      console.log('PWA: Cache de nova versão iniciado. Versão:', CACHE_NAME);
      return cache.addAll(urlsToCache);
    })
  );
});

// 2. ATIVAÇÃO: Deleta o cache antigo para liberar espaço e atualizar o visual
self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys().then(cacheNames => {
      return Promise.all(
        cacheNames.map(cache => {
          if (cache !== CACHE_NAME) {
            console.log('PWA: Removendo cache antigo:', cache);
            return caches.delete(cache);
          }
        })
      );
    })
  );
  // Faz o SW assumir o controle das abas abertas imediatamente
  return self.clients.claim();
});

// 3. BUSCA (FETCH): Estratégia Network First (Tenta Internet primeiro)
self.addEventListener('fetch', event => {
  // Ignora requisições que não sejam HTTP/HTTPS (como extensões do Chrome)
  if (!event.request.url.startsWith('http')) {
      return;
  }

  event.respondWith(
    fetch(event.request)
      .then(response => {
        // Se a rede funcionar, clona a resposta e salva no cache atual
        if (event.request.method === 'GET' && response.status === 200) {
          let responseClone = response.clone();
          caches.open(CACHE_NAME).then(cache => {
            cache.put(event.request, responseClone);
          });
        }
        return response;
      })
      .catch(() => {
        // Se a internet falhar (Offline), ele busca no cache
        return caches.match(event.request);
      })
  );
});