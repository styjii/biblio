
/** Spectre décoratif de la carte du lecteur : capsules qui s'animent pendant la lecture et retombent en pause, aux couleurs de la pochette.
    Ce n'est pas une analyse du son (aucun traitement n'est inséré dans la chaîne audio : la lecture reste inchangée).
    Léger : un seul tracé rempli par image, 30 images par seconde au plus, et plus rien du tout quand la page est masquée, que le spectre est hors de vue
    ou caché (petit lecteur), ni quand l'utilisateur a demandé moins d'animations. */
class Spectrum {
  static FRAME_MS = 33;                                    // 30 images par seconde
  #canvas;
  #context;
  #playing = false;
  #level = 0.1;                                            // amplitude lissée (0,1 au repos, 1 en lecture)
  #seed = 0;
  #frame = 0;
  #last = 0;
  #seen = true;                                            // le spectre est à l'écran
  #color = {h: 250, s: 70, l: 52};
  #gradient = null;
  #reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;

  constructor(canvas) {
    this.#canvas = canvas;
    this.#context = canvas?.getContext?.('2d') ?? null;
    if (!this.#context) return;
    if ('ResizeObserver' in window) new ResizeObserver(() => { this.#gradient = null; this.#draw(performance.now()); this.#wake(); }).observe(canvas);
    if ('IntersectionObserver' in window) new IntersectionObserver(([entry]) => { this.#seen = entry.isIntersecting; this.#wake(); }).observe(canvas);
    document.addEventListener('visibilitychange', () => this.#wake());
    this.#draw(0);
  }

  reseed(index) { this.#seed = index * 1.7; this.#draw(performance.now()); }

  /** Couleur de la piste (voir Palette) : reprise sans attendre pour le prochain dessin. */
  setColor({h, s, l}) {
    this.#color = {h, s, l};
    this.#gradient = null;
    this.#draw(performance.now());
  }

  setPlaying(on) {
    this.#playing = on;
    this.#wake();
  }

  get #target() { return this.#playing ? (this.#reduced ? 0.55 : 1) : 0.1; }

  #wake() {
    if (this.#frame || !this.#context) return;
    const moving = !this.#reduced && (this.#playing || Math.abs(this.#level - this.#target) > 0.01);
    if (!moving || !this.#seen || document.hidden || !this.#canvas.clientWidth) { this.#level = this.#target; if (this.#reduced) this.#draw(0); return; }
    this.#frame = requestAnimationFrame((t) => this.#tick(t));
  }

  #tick(now) {
    this.#frame = 0;
    if (now - this.#last >= Spectrum.FRAME_MS) {
      this.#last = now;
      this.#level += (this.#target - this.#level) * 0.12;
      this.#draw(now);
    }
    this.#wake();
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
      this.#gradient = null;
    }
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.clearRect(0, 0, width, height);
    if (!this.#gradient) {                                 // dégradé de la couleur de la piste vers sa voisine, créé une seule fois (pas à chaque image)
      const {h, s, l} = this.#color;
      this.#gradient = ctx.createLinearGradient(0, 0, width, 0);
      this.#gradient.addColorStop(0, `hsl(${h} ${s}% ${Math.min(70, l + 16)}%)`);
      this.#gradient.addColorStop(1, `hsl(${(h + 42) % 360} ${s}% ${Math.min(72, l + 20)}%)`);
    }
    const bar = 5;                                         // largeur d'une capsule
    const step = 9;                                        // capsule + espacement
    const columns = Math.floor((width + step - bar) / step);
    const middle = height / 2;
    const t = now / 1000 + this.#seed;
    ctx.fillStyle = this.#gradient;
    ctx.beginPath();
    for (let c = 0; c < columns; c++) {
      const x = c / Math.max(1, columns - 1);
      const envelope = 0.35 + 0.65 * Math.sin(Math.PI * Math.min(1, x * 0.9 + 0.05)) ** 0.6;      // plus haut au milieu
      const wave = Math.abs(Math.sin(t * 2.1 + c * 0.55) * Math.cos(t * 1.3 + c * 0.21 + this.#seed));
      const amplitude = Math.min(1, (0.15 + 0.85 * wave) * envelope) * this.#level;
      const h = Math.max(bar, amplitude * height);
      const left = c * step;
      if (ctx.roundRect) ctx.roundRect(left, middle - h / 2, bar, h, bar / 2); else ctx.rect(left, middle - h / 2, bar, h);
    }
    ctx.fill();
  }
}
