// Every Google Meet page selector or label lives here. Meet's markup is not a public API and
// changes without notice, so when speaker hints stop working this is the first file to fix.
// Prefer aria-label / role over generated class names. Verify these on a live meeting with DevTools.
globalThis.MeetMindSelectors = {
  // The live-caption region. The first selector that matches is used.
  captionRegion: [
    '[jsname="dsyhDe"] [role="region"], [role="region"].vNKgIf',
    '[role="region"][aria-label="Captions" i]',
    '[role="region"][aria-label^="Captions " i]',
    '[aria-label="Captions" i]',
    '[jsname="tgaKEf"], [jsname="DS9Ooe"]',
  ],
  captionRow: '.nMcdL, [jsname="YSxPC"]',
  captionSpeaker: '.NWpY1d, .KcIKyf, [jsname="r4nke"]',
  captionText: '.ygicle, .VbkSUe, [jsname="bVV8Bd"]',
  ignoredCaptionElements: '[hidden], [aria-hidden="true"], dialog, [role="dialog"], [role="alertdialog"]',
  // Button that turns captions on; clicked only while its label says captions are off.
  captionButton: 'button[aria-label], [role="button"][aria-label], button[data-tooltip], [role="button"][data-tooltip]',
  captionToggleOn: /^(?:turn on|show) (?:live )?captions\b/i,
  // Text that means a speaker block is not a caption line (UI hints inside the region).
  captionNoise: /^(captions?|language|font size|jump to bottom|turn off captions)$/i,
  // How long after its last text change a caption speaker is still considered speaking (ms).
  holdMs: 1200,
  pollMs: 400,
};
