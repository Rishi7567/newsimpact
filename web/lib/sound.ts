let ctx: AudioContext | null = null;

/** Short two-tone "alert" ping via WebAudio (no asset file). Best-effort; ignores errors. */
export function alertPing() {
  try {
    if (typeof window === "undefined") return;
    ctx =
      ctx ||
      new (window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext)();
    const now = ctx.currentTime;
    [880, 1175].forEach((freq, i) => {
      const osc = ctx!.createOscillator();
      const gain = ctx!.createGain();
      osc.type = "sine";
      osc.frequency.value = freq;
      const t = now + i * 0.12;
      gain.gain.setValueAtTime(0.0001, t);
      gain.gain.exponentialRampToValueAtTime(0.12, t + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, t + 0.11);
      osc.connect(gain);
      gain.connect(ctx!.destination);
      osc.start(t);
      osc.stop(t + 0.12);
    });
  } catch {
    /* audio not allowed yet / unsupported — ignore */
  }
}
