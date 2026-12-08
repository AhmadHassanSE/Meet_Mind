// Pure speaker-hint logic with no chrome.* dependency so it can be tested in a plain page.
(function () {
  const S = globalThis.MeetMindSelectors;

  function clean(value) {
    return value.replace(/\s+/g, ' ').trim();
  }

  function leafTexts(node) {
    const texts = [];
    const walker = node.ownerDocument.createTreeWalker(node, NodeFilter.SHOW_TEXT);
    let current;
    while ((current = walker.nextNode())) {
      const value = clean(current.nodeValue);
      if (value && !current.parentElement.closest(S.ignoredCaptionElements)) texts.push(value);
    }
    return texts;
  }

  // Meet can wrap the caption rows in a scrolling container or localize its region label.
  // Match both fields inside the same row before falling back to the labelled region.
  function readCaptions(root) {
    const blocks = [];
    for (const row of root.querySelectorAll(S.captionRow)) {
      if (row.closest(S.ignoredCaptionElements)) continue;
      if (row.querySelector(S.captionRow)) continue;
      const speaker = row.querySelector(S.captionSpeaker) || row.firstElementChild;
      const caption = row.querySelector(S.captionText) || row.lastElementChild;
      if (!speaker || !caption || speaker.contains(caption) || caption.contains(speaker)) continue;
      if (speaker?.closest(S.captionRow) !== row || caption?.closest(S.captionRow) !== row) continue;
      const name = clean(speaker.textContent);
      const text = clean(caption.textContent);
      if (name && name.length <= 80 && text) blocks.push({ name, text });
    }
    return blocks.length ? blocks : parseCaptionBlocks(findCaptionRegion(root));
  }

  // Older layouts have a speaker header followed by a caption, directly under the region.
  function parseCaptionBlocks(region) {
    const blocks = [];
    for (const row of region?.children || []) {
      if (row.matches(`button, [role="button"], ${S.captionRow}`) || row.querySelector(S.captionRow)) continue;
      const fields = [...row.children].map(leafTexts).filter((parts) => parts.length);
      if (fields.length !== 2 || fields[0].length !== 1) continue;
      const name = fields[0][0];
      if (name.length <= 80 && !S.captionNoise.test(name)) blocks.push({ name, text: fields[1].join(' ') });
    }
    return blocks;
  }

  function findCaptionRegion(root) {
    for (const selector of S.captionRegion) {
      for (const found of root.querySelectorAll(selector)) {
        if (!found.closest(S.ignoredCaptionElements)) return found;
      }
    }
    return null;
  }

  function textsBySpeaker(blocks) {
    const snapshot = new Map();
    for (const { name, text } of blocks) {
      if (!snapshot.has(name)) snapshot.set(name, []);
      snapshot.get(name).push(text);
    }
    return snapshot;
  }

  // Turns successive caption snapshots into {t, speaker, active} events. A speaker is active
  // while their caption text keeps changing and for holdMs afterwards.
  class SpeakerTracker {
    constructor(holdMs = S.holdMs, initialBlocks = []) {
      this.holdMs = holdMs;
      this.lastText = textsBySpeaker(initialBlocks);
      this.active = new Map();
    }

    update(blocks, now) {
      const events = [];
      // Meet can keep older captions from the same speaker on screen. Use the newest row.
      const present = textsBySpeaker(blocks);
      for (const [name, changed] of this.active) {
        if (!present.has(name) || now > changed + this.holdMs) {
          this.active.delete(name);
          events.push({ t: Math.min(now, changed + this.holdMs), speaker: name, active: false });
        }
      }
      for (const [name, texts] of present) {
        if (!this.lastText.get(name)?.includes(texts[texts.length - 1])) {
          if (!this.active.has(name)) {
            events.push({ t: now, speaker: name, active: true });
          }
          this.active.set(name, now);
        }
      }
      this.lastText = present;
      return events;
    }

    flush(now) {
      const events = [...this.active].map(([name, changed]) => ({
        t: Math.min(now, changed + this.holdMs), speaker: name, active: false,
      }));
      this.active.clear();
      this.lastText.clear();
      return events;
    }
  }

  globalThis.MeetMindHints = { readCaptions, findCaptionRegion, SpeakerTracker };
})();
