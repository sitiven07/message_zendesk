const NOTIF_SOUND_KEY = "ih-notif-sound";

export function playNotifSound(): void {
  if (typeof localStorage !== "undefined" && localStorage.getItem(NOTIF_SOUND_KEY) === "0") return;
  try {
    type ACtx = typeof AudioContext;
    const Ctx = window.AudioContext || (window as unknown as { webkitAudioContext: ACtx }).webkitAudioContext;
    const ctx = new Ctx();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.type = "sine";
    osc.frequency.setValueAtTime(880, ctx.currentTime);
    osc.frequency.exponentialRampToValueAtTime(1100, ctx.currentTime + 0.09);
    gain.gain.setValueAtTime(0.09, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.42);
    osc.start();
    osc.stop(ctx.currentTime + 0.42);
  } catch {
    // Web Audio not supported
  }
}

export function getNotifSoundEnabled(): boolean {
  if (typeof localStorage === "undefined") return true;
  return localStorage.getItem(NOTIF_SOUND_KEY) !== "0";
}

export function setNotifSoundEnabled(on: boolean): void {
  localStorage.setItem(NOTIF_SOUND_KEY, on ? "1" : "0");
}
