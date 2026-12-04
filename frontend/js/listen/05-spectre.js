
/** Spectre décoratif de la carte du lecteur : colonnes de petits carrés qui s'animent pendant la lecture et retombent en pause.
    Ce n'est pas une analyse du son (aucun traitement n'est inséré dans la chaîne audio : la lecture reste inchangée). */
class Spectrum {
  #canvas;
  #context;
  #playing = false;
  #level = 0.1;                                            // amplitude lissée (0,1 au repos, 1 en lecture)
  #seed = 0;
  #frame = 0;
  #reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;

  constructor(canvas) {
    this.#canvas = canvas;
    this.#context = canvas?.getContext?.('2d') ?? null;
    if (!this.#context) return;
    if ('ResizeObserver' in window) new ResizeObserver(() => this.#draw(performance.now())).observe(canvas);
    this.#draw(0);
  }

  reseed(index) { this.#seed = index * 1.7; this.#draw(performance.now()); }

  setPlaying(on) {
    this.#playing = on;
    if (!this.#frame && this.#context) this.#frame = requestAnimationFrame((t) => this.#tick(t));
  }

  #tick(now) {
    this.#frame = 0;
    const target = this.#playing && !this.#reduced ? 1 : (this.#playing ? 0.55 : 0.1);
    this.#level += (target - this.#level) * 0.08;
    this.#draw(now);
    if (this.#playing || Math.abs(this.#level - target) > 0.01) this.#frame = requestAnimationFrame((t) => this.#tick(t));
  }

  #draw(now) {
    const canvas = this.#canvas;
    const ctx = this.#context;
    if (!ctx) return;
    const ratio = Math.min(2, devicePixelRatio || 1);
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    if (!width || !height) return;
    if (canvas.width !== Math.round(width * ratio) || canvas.height !== Math.round(height * ratio)) {
      canvas.width = Math.round(width * ratio);
      canvas.height = Math.round(height * ratio);
    }
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.clearRect(0, 0, width, height);
    const step = 8;                                        // largeur d'une colonne + son espacement
    const cell = 4;                                        // côté d'un carré
    const gap = 2;
    const columns = Math.floor(width / step);
    const rows = Math.max(1, Math.floor(height / (cell + gap)));
    const t = now / 1000 + this.#seed;
    for (let c = 0; c < columns; c++) {
      const x = c / Math.max(1, columns - 1);
      const envelope = 0.3 + 0.7 * Math.sin(Math.PI * Math.min(1, x * 0.9 + 0.05)) ** 0.6;      // plus haut au milieu
      const wave = Math.abs(Math.sin(t * 2.1 + c * 0.55) * Math.cos(t * 1.3 + c * 0.21 + this.#seed));
      const amplitude = Math.min(1, (0.18 + 0.82 * wave) * envelope) * this.#level;
      const lit = Math.max(1, Math.round(amplitude * rows));
      const hue = 222 + 52 * x;                            // bleu -> violet
      for (let r = 0; r < lit; r++) {
        ctx.fillStyle = `hsl(${hue} 88% ${52 + 16 * (r / rows)}%)`;
        ctx.fillRect(c * step, height - (r + 1) * (cell + gap), cell, cell);
      }
    }
  }
}
