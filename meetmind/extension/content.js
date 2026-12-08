// Runs on meet.google.com. While a capture is active it turns the live captions into speaker
// hints and sends them to the extension. Caption text is compared locally and never sent.
(function () {
  if (globalThis.meetMindReaderInstalled) return;
  globalThis.meetMindReaderInstalled = true;
  const S = globalThis.MeetMindSelectors;
  const H = globalThis.MeetMindHints;
  let timer = null;
  let tracker = null;
  let observedRegion = null;
  let banner = null;
  let captionsTried = false;
  const observer = new MutationObserver(() => { if (tracker) sample(); });

  function showBanner(on) {
    if (!on) {
      if (banner) banner.remove();
      banner = null;
      return;
    }
    if (banner) return;
    banner = document.createElement('div');
    banner.textContent = 'MeetMind is recording this meeting\'s audio for local transcription';
    banner.setAttribute('role', 'status');
    banner.style.cssText = 'position:fixed;left:12px;bottom:84px;z-index:2147483647;padding:6px 10px;' +
      'background:#b3261e;color:#fff;font:12px/1.3 sans-serif;border-radius:6px;pointer-events:none';
    document.documentElement.appendChild(banner);
  }

  function enableCaptions() {
    if (captionsTried) return;
    for (const button of document.querySelectorAll(S.captionButton)) {
      if ([button.getAttribute('aria-label'), button.getAttribute('data-tooltip')]
        .some((label) => label && S.captionToggleOn.test(label.trim()))) {
        captionsTried = true;
        button.click();
        return;
      }
    }
  }

  function send(events) {
    if (events.length) return chrome.runtime.sendMessage({ type: 'hints', events }).catch(() => {});
  }

  function sample() {
    const blocks = H.readCaptions(document);
    const events = tracker.update(blocks, Date.now());
    const latest = events.filter((event) => event.active).at(-1);
    if (latest && banner) banner.textContent = 'MeetMind is recording · Last caption speaker: ' + latest.speaker;
    return send(events);
  }

  function tick() {
    if (!captionsTried) enableCaptions();
    const region = H.findCaptionRegion(document);
    if (region !== observedRegion) {
      observer.disconnect();
      observedRegion = region;
      if (region) observer.observe(region, { childList: true, characterData: true, subtree: true });
    }
    sample();
  }

  function start() {
    if (timer) return;
    tracker = new H.SpeakerTracker(S.holdMs, H.readCaptions(document));
    captionsTried = false;
    timer = setInterval(tick, S.pollMs);
    showBanner(true);
    tick();
  }

  async function stop() {
    if (!timer) return;
    clearInterval(timer);
    observer.disconnect();
    observedRegion = null;
    timer = null;
    const events = tracker.flush(Date.now());
    tracker = null;
    showBanner(false);
    await send(events);
  }

  chrome.runtime.onMessage.addListener((message, sender, respond) => {
    if (message && message.target === 'content') {
      if (message.type === 'check-reader') {
        respond({ names: [...new Set(H.readCaptions(document).map((block) => block.name))] });
      }
      if (message.type === 'hints-start') {
        start();
        respond({ ok: true });
      }
      if (message.type === 'hints-stop') {
        stop().then(() => respond({ ok: true }));
        return true;
      }
    }
  });
})();
