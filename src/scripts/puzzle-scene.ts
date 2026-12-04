import { pieces, totalMln } from '../data/investment-puzzle';

const clamp = (value: number) => Math.max(0, Math.min(1, value));

export function initInvestmentPuzzle(root: HTMLElement) {
  const desktop = matchMedia('(min-width: 1024px)');
  const phone = matchMedia('(width < 640px)');
  const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
  const viewport = root.querySelector<HTMLElement>('[data-puzzle-viewport]')!;
  const pin = root.querySelector<HTMLElement>('[data-puzzle-pin]')!;
  const marker = root.querySelector<HTMLElement>('[data-puzzle-marker]')!;
  const demo = root.querySelector<HTMLElement>('[data-puzzle-demo]')!;
  const demoMarker = root.querySelector<HTMLElement>('[data-puzzle-demo-marker]')!;
  const photo = root.querySelector<SVGSVGElement>('.investment-scene svg')!;
  const replay = root.querySelector<HTMLButtonElement>('[data-puzzle-replay]')!;
  const header = document.querySelector<HTMLElement>('.header-bar');
  const amount = root.querySelector<HTMLElement>('[data-puzzle-amount]')!;
  const count = root.querySelector<HTMLElement>('[data-puzzle-count]')!;
  const percent = root.querySelector<HTMLElement>('[data-puzzle-percent]')!;
  const progressbar = root.querySelector<HTMLElement>('[data-puzzle-progress]')!;
  const bar = root.querySelector<HTMLElement>('[data-puzzle-bar]')!;
  const phase = root.querySelector<HTMLElement>('[data-puzzle-phase]')!;
  const sky = root.querySelector<SVGUseElement>('[data-puzzle-sky]')!;
  const final = root.querySelector<SVGUseElement>('[data-puzzle-final]')!;
  const reveals = Array.from(root.querySelectorAll<SVGGElement>('[data-puzzle-reveal]'));
  const flights = Array.from(root.querySelectorAll<SVGGElement>('[data-puzzle-flight]'));

  // Сначала сцена закрепляется. Затем восемь долей входят по очереди.
  // Отдельный финальный отрезок убирает стыки масок и показывает оригинал.
  const leadIn = 0.3;
  const slot = 1.25;
  const flightTime = 0.54;
  const labelHold = 0.48;
  const revealTime = 0.20;
  const finishTime = 0.65;
  const finishStarts = leadIn + (pieces.length - 1) * slot + flightTime + labelHold + revealTime;
  const duration = finishStarts + finishTime;
  const playbackDuration = 7_500;
  const wheelSpeed = playbackDuration / 5_500;
  const wheelBoostDuration = 280;
  const ease = (p: number) => 1 - (1 - clamp(p)) ** 3;
  const sums = [0];
  for (const piece of pieces) sums.push(sums[sums.length - 1] + piece.amount);

  let frame = 0;
  let layoutFrame = 0;
  let stickyRunway = 0;
  let progressAnchor: Element = marker;
  let progressStart = 0;
  let released = false;
  let lastCount = -1;
  let lastProgress = -1;
  let playbackFrame = 0;
  let boostUntil = 0;
  let holdingScroll = false;
  let automaticPlayback = false;

  root.setAttribute('data-puzzle-ready', '');

  function holdScroll(hold: boolean) {
    if (holdingScroll === hold) return;
    holdingScroll = hold;
    document.documentElement.toggleAttribute('data-investment-scroll-hold', hold);
  }

  function updateCounter(landed: number) {
    if (landed === lastCount) return;
    lastCount = landed;
    const capital = sums[landed];
    const percentage = Math.round(capital / totalMln * 100);
    amount.textContent = String(capital);
    count.textContent = String(landed);
    percent.textContent = percentage + '%';
    progressbar.setAttribute('aria-valuenow', String(percentage));
    bar.style.setProperty('--investment-progress', String(capital / totalMln));
    phase.textContent = landed === pieces.length ? 'Сбор долей завершён · этап управления'
      : landed > 0 ? `Объединение капитала · этап ${landed} из ${pieces.length}`
      : 'Формирование долей объекта';
  }

  function render(progress: number) {
    if (progress === lastProgress) return;
    lastProgress = progress;
    const time = progress * duration;
    sky.setAttribute('opacity', String(desktop.matches ? clamp((time - leadIn) / flightTime) : 1));
    let landed = 0;
    pieces.forEach(({ center, enter }, index) => {
      const elapsed = time - leadIn - index * slot;
      const arrival = elapsed - flightTime;
      const isFlying = elapsed >= 0 && arrival < labelHold + revealTime;
      const reveal = clamp((arrival - labelHold) / revealTime);
      if (arrival >= 0) landed++;
      reveals[index].setAttribute('opacity', String(reveal));
      flights[index].setAttribute('display', isFlying ? 'inline' : 'none');
      if (isFlying) {
        flights[index].setAttribute('opacity', String(1 - reveal ** 2));
        const distance = 1 - ease(elapsed / flightTime);
        const [x, y] = center;
        const [dx, dy] = enter;
        const rotation = (index % 2 ? -15 : 15) * distance;
        flights[index].setAttribute('transform', `translate(${dx * distance} ${dy * distance}) rotate(${rotation} ${x} ${y})`);
      }
    });
    final.setAttribute('opacity', String(clamp((time - finishStarts) / finishTime)));
    updateCounter(landed);
  }

  function update() {
    frame = 0;
    if (reducedMotion.matches) return;
    if (playbackFrame) {
      // A navigation link can still move the page while native scrolling is held.
      if (holdingScroll && (photo.getBoundingClientRect().bottom <= 0 || photo.getBoundingClientRect().top >= innerHeight)) releaseScene();
      return;
    }
    if (released) {
      const viewportHeight = viewport.getBoundingClientRect().height || innerHeight;
      if (root.getBoundingClientRect().top < viewportHeight) return;
      released = false;
      measure(false);
      render(0);
      return;
    }

    const offset = progressStart - progressAnchor.getBoundingClientRect().top;
    if (offset < -1) return;

    const demoPinned = root.hasAttribute('data-puzzle-demo-motion');
    const pinned = demoPinned || root.hasAttribute('data-puzzle-motion');
    const stage = demoPinned ? demo : pin;
    if (stage.getBoundingClientRect().bottom <= (header?.getBoundingClientRect().bottom ?? 0) ||
        (pinned && offset > stickyRunway)) {
      releaseScene();
      return;
    }

    startPlayback(pinned);
  }

  function startPlayback(keepViewportStill: boolean, canBoost = true) {
    cancelAnimationFrame(playbackFrame);
    boostUntil = 0;
    automaticPlayback = canBoost;
    holdScroll(keepViewportStill);
    render(0);

    let elapsed = 0;
    let previous = performance.now();
    function step(now: number) {
      const boostedTime = canBoost ? Math.max(0, Math.min(now, boostUntil) - previous) : 0;
      elapsed += now - previous + boostedTime * (wheelSpeed - 1);
      previous = now;
      const progress = clamp(elapsed / playbackDuration);
      render(progress);
      if (progress < 1) playbackFrame = requestAnimationFrame(step);
      else releaseScene();
    }
    playbackFrame = requestAnimationFrame(step);
  }

  function releaseScene() {
    const stage = root.hasAttribute('data-puzzle-demo-motion') ? demo : pin;
    const anchor = stage;
    const anchorTop = anchor.getBoundingClientRect().top;
    released = true;
    cancelAnimationFrame(playbackFrame);
    playbackFrame = 0;
    render(1);
    holdScroll(false);
    root.removeAttribute('data-puzzle-motion');
    root.removeAttribute('data-puzzle-demo-motion');
    const shift = anchor.getBoundingClientRect().top - anchorTop;
    if (Math.abs(shift) >= 1) window.scrollTo({ top: scrollY + shift, behavior: 'instant' });
  }

  function scheduleUpdate() {
    if (!frame) frame = requestAnimationFrame(update);
  }

  const copyToggle = root.querySelector<HTMLButtonElement>('[data-investment-copy-toggle]');
  copyToggle?.addEventListener('click', () => {
    const copy = copyToggle.parentElement!;
    const photoTop = photo.getBoundingClientRect().top;
    const picture = photo.closest<HTMLElement>('.investment-picture')!;
    const heading = root.querySelector<HTMLElement>('.investment-heading h2')!;
    const terms = root.querySelector<HTMLElement>('.investment-disclaimer-terms')!;
    const expanded = copy.toggleAttribute('data-expanded');
    copyToggle.setAttribute('aria-expanded', String(expanded));
    copyToggle.textContent = expanded ? 'Свернуть текст' : 'Читать далее';
    root.style.removeProperty('--investment-expanded-picture-width');
    if (expanded && phone.matches) {
      const headerBottom = header?.getBoundingClientRect().bottom ?? 0;
      const available = (viewport.getBoundingClientRect().height || innerHeight) - headerBottom - 16;
      const overflow = terms.getBoundingClientRect().bottom - heading.getBoundingClientRect().top - available;
      const bounds = picture.getBoundingClientRect();
      if (overflow > 0 && bounds.height > 0) {
        const scale = Math.max(0.65, (bounds.height - overflow) / bounds.height);
        root.style.setProperty('--investment-expanded-picture-width', `${scale * 100}%`);
      }
      window.scrollBy({ top: heading.getBoundingClientRect().top - headerBottom - 8, behavior: 'instant' });
    }
    // During playback, keep the visible puzzle in place even if the intro above changes height.
    if (playbackFrame && holdingScroll && !(expanded && phone.matches)) {
      const shift = photo.getBoundingClientRect().top - photoTop;
      if (Math.abs(shift) >= 1) window.scrollTo({ top: scrollY + shift, behavior: 'instant' });
    } else {
      scheduleMeasure();
    }
  });

  replay.addEventListener('click', () => {
    if (!reducedMotion.matches) startPlayback(true, false);
  });

  function measure(sync = true) {
    if (reducedMotion.matches) {
      releaseScene();
      root.removeAttribute('data-puzzle-motion');
      root.removeAttribute('data-puzzle-demo-motion');
      root.removeAttribute('data-puzzle-demo-layout');
      root.removeAttribute('data-puzzle-compact');
      root.removeAttribute('data-puzzle-short');
      root.removeAttribute('data-puzzle-tight');
      if (frame) cancelAnimationFrame(frame);
      frame = 0;
      render(1);
      return;
    }
    const resizingPinnedPlayback = Boolean(playbackFrame && automaticPlayback && holdingScroll);
    if (released || (playbackFrame && !resizingPinnedPlayback)) return;
    lastProgress = -1;
    const wide = desktop.matches;
    root.removeAttribute('data-puzzle-tight');

    root.removeAttribute('data-puzzle-demo-layout');
    const bounds = pin.getBoundingClientRect();
    // getBoundingClientRect учитывает масштаб страницы, а CSS top задаётся в локальных пикселях.
    const scale = pin.offsetWidth ? bounds.width / pin.offsetWidth : 1;
    // Mobile browser chrome can resize the visual viewport mid-scroll.
    // Keep the sticky geometry tied to the smallest viewport instead.
    const viewportHeight = viewport.getBoundingClientRect().height || innerHeight;
    const headerGap = wide ? Math.min(64, Math.max(24, viewportHeight * 0.045)) : 10;
    const availableTop = (header?.getBoundingClientRect().bottom ?? 0) + headerGap;
    const availableHeight = viewportHeight - availableTop - 8;
    const demoOnly = !wide && bounds.height > availableHeight;
    root.toggleAttribute('data-puzzle-demo-layout', demoOnly);
    const stage = demoOnly ? demo : pin;
    const room = availableHeight / scale;
    root.style.setProperty('--investment-room', `${Math.round(room)}px`);
    root.toggleAttribute('data-puzzle-compact', wide && room < 670);
    root.toggleAttribute('data-puzzle-short', !wide && !demoOnly && room < 565);
    if (stage.getBoundingClientRect().height > availableHeight) {
      root.toggleAttribute('data-puzzle-tight', phone.matches && !demoOnly);
      if ((!phone.matches || demoOnly) && stage.getBoundingClientRect().height > availableHeight) {
        // На низких экранах сцена проходит под шапкой вместе со страницей.
        root.removeAttribute('data-puzzle-tight');
        root.removeAttribute('data-puzzle-motion');
        root.removeAttribute('data-puzzle-demo-motion');
        progressAnchor = demoOnly ? demoMarker : photo;
        progressStart = demoOnly ? availableTop : viewportHeight - 24;
        if (resizingPinnedPlayback) holdScroll(false);
        else if (sync) update();
        return;
      }
    }
    progressAnchor = demoOnly ? demoMarker : marker;
    const freeSpace = Math.max(0, availableHeight - stage.getBoundingClientRect().height);
    progressStart = availableTop + (wide ? freeSpace / 2 : 0);
    // Absorb the wheel delta that brings the section into view without scrolling it backwards.
    stickyRunway = viewportHeight * 0.9;
    root.style.setProperty('--investment-pin', `${progressStart / scale}px`);
    root.style.setProperty('--investment-scroll', `${stickyRunway / scale}px`);
    root.toggleAttribute('data-puzzle-motion', !demoOnly);
    root.toggleAttribute('data-puzzle-demo-motion', demoOnly);
    if (resizingPinnedPlayback) {
      const shift = progressAnchor.getBoundingClientRect().top - progressStart;
      if (Math.abs(shift) >= 1) window.scrollBy({ top: shift, behavior: 'instant' });
    } else if (sync) {
      render(0);
      update();
    }
  }

  addEventListener('scroll', scheduleUpdate, { passive: true });
  addEventListener('wheel', (event) => {
    if (!holdingScroll || event.ctrlKey) return;
    if (event.cancelable) event.preventDefault();
    if (event.deltaY > 0) boostUntil = performance.now() + wheelBoostDuration;
  }, { passive: false });
  function scheduleMeasure() {
    if (layoutFrame || playbackFrame) return;
    layoutFrame = requestAnimationFrame(() => {
      layoutFrame = 0;
      measure();
    });
  }

  addEventListener('resize', () => {
    if (playbackFrame) measure(false);
    else scheduleMeasure();
  });
  reducedMotion.addEventListener('change', () => measure());
  const layout = new ResizeObserver(scheduleMeasure);
  layout.observe(viewport);
  layout.observe(pin);
  if (header) layout.observe(header);
  measure();
}
