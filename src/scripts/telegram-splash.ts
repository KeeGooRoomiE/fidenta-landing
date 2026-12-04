import bridgeMarkup from './telegram-bridge.svg?raw';
// Only run for a Telegram Mini App launch. Keep normal browser visits untouched.
(() => {
  type WebApp = { initData?: string; ready?: () => void; setHeaderColor?: (c: string) => void; setBackgroundColor?: (c: string) => void };
  const w = window as Window & {
    Telegram?: { WebApp?: WebApp };
    TelegramWebviewProxy?: { postEvent?: Function };
    external: External & { notify?: Function };
  };
  const nativeClient = typeof w.TelegramWebviewProxy?.postEvent === 'function' ||
    typeof w.external?.notify === 'function';
  const parentOrigin = location.ancestorOrigins?.[0] || (document.referrer && new URL(document.referrer).origin);
  const telegramFrame = window.parent !== window && parentOrigin === 'https://web.telegram.org';
  if (!nativeClient && !telegramFrame) return;

  const launch = new URLSearchParams(location.hash.slice(1));
  if (!w.Telegram?.WebApp?.initData && !(launch.get('tgWebAppVersion') && launch.get('tgWebAppPlatform'))) return;
  const bg = '#102A23';
  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const overlay = document.createElement('div');
  overlay.setAttribute('aria-hidden', 'true');
  Object.assign(overlay.style, { position:'fixed', inset:'0', zIndex:'2147483647', background:bg, display:'grid', placeItems:'center', pointerEvents:'none' });
  overlay.innerHTML = bridgeMarkup;
  const bridge = overlay.querySelector('svg')!;
  Object.assign(bridge.style, { width: 'clamp(80px, 24vw, 144px)', height: 'auto', display: 'block' });
  let started = false;
  function playOnce() {
    if (reduced || started) return;
    started = true;
    document.body.append(overlay);
    bridge.animate([{ transform: 'scale(1)' }, { transform: 'scale(1.05)' }], {
      duration: 720, easing: 'ease-out'
    });
    // Cleanup also covers interrupted animations and older WebViews.
    setTimeout(() => overlay.remove(), 1700);
    setTimeout(() => {
      if (!overlay.isConnected) return;
      const target = document.querySelector('.header-bridge img')?.getBoundingClientRect();
      const from = bridge.getBoundingClientRect();
      const duration = 590;
      if (target && target.width && target.top >= 0 && target.bottom <= innerHeight) {
        const zoom = from.width / parseFloat(getComputedStyle(bridge).width);
        const dx = (target.left + target.width / 2 - from.left - from.width / 2) / zoom;
        const dy = (target.top + target.height / 2 - from.top - from.height / 2) / zoom;
        bridge.animate([{ transform: 'scale(1.05)' }, {
          transform: `translate(${dx}px, ${dy}px) scale(${target.width / from.width})`
        }], { duration, easing: 'cubic-bezier(.4,0,.2,1)', fill: 'forwards' });
      }
      overlay.animate([{ backgroundColor: bg }, { backgroundColor: 'transparent' }], {
        duration, fill: 'forwards'
      });
      bridge.animate([{ opacity: 1 }, { opacity: 0 }], {
        delay: duration - 130, duration: 130, fill: 'forwards'
      }).onfinish = () => overlay.remove();
    }, 720);
  }

  const signalReady = () => {
    playOnce();
    const app = w.Telegram?.WebApp;
    try { app?.setHeaderColor?.(bg); } catch {}
    try { app?.setBackgroundColor?.(bg); } catch {}
    try { app?.ready?.(); } catch {}
  };
  if (w.Telegram?.WebApp) signalReady();
  else {
    const sdk = document.createElement('script');
    sdk.src = 'https://telegram.org/js/telegram-web-app.js';
    sdk.onload = signalReady;
    sdk.onerror = playOnce;
    setTimeout(playOnce, 800);
    document.head.append(sdk);
  }
})();
