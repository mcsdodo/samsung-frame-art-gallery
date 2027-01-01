// How this browser can install the app: 'prompt' (Android, after `beforeinstallprompt`),
// 'steps' (iPhone, the user must do it), or null.
export function installWay({ userAgent, standalone, hasPrompt }) {
  if (standalone) return null
  if (/iPhone|iPod/.test(userAgent)) return 'steps'
  if (/Android/.test(userAgent) && hasPrompt) return 'prompt'
  return null
}

// The offer comes one time, and never together with another dialog
export function shouldOffer({ way, isPhone, answered, tvChecked, dialogOpen }) {
  return Boolean(way && isPhone && !answered && tvChecked && !dialogOpen)
}
