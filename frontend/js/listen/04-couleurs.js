
/** Couleur dominante de la pochette (ou, sans pochette, couleur tirée du titre) : elle teinte la carte du lecteur, comme sur Spotify.
    Un échantillon de 24 × 24 pixels suffit : le calcul ne se fait qu'une fois par pochette et ne coûte rien. */
class Palette {
  static #canvas = null;

  /** Couleur de l'image -> {h, s, l} (teinte 0-360, saturation et luminosité en %), ou null si elle ne peut pas être lue. */
  static fromImage(image) {
    try {
      const size = 24;
      const canvas = Palette.#canvas ??= Object.assign(document.createElement('canvas'), {width: size, height: size});
      const context = canvas.getContext('2d', {willReadFrequently: true});
      context.drawImage(image, 0, 0, size, size);
      const {data} = context.getImageData(0, 0, size, size);
      const bins = Array.from({length: 12}, () => ({weight: 0, r: 0, g: 0, b: 0}));
      for (let i = 0; i < data.length; i += 4) {
        if (data[i + 3] < 128) continue;
        const [h, s, l] = Palette.#hsl(data[i], data[i + 1], data[i + 2]);
        const weight = s * (1 - Math.abs(2 * l - 1)) + 0.02;                    // les teintes vives comptent plus que les gris, le noir et le blanc
        const bin = bins[Math.min(11, Math.floor(h / 30))];
        bin.weight += weight; bin.r += data[i] * weight; bin.g += data[i + 1] * weight; bin.b += data[i + 2] * weight;
      }
      const best = bins.reduce((a, b) => (b.weight > a.weight ? b : a));
      if (!best.weight) return null;
      const [h, s, l] = Palette.#hsl(best.r / best.weight, best.g / best.weight, best.b / best.weight);
      return {h: Math.round(h), s: Math.round(s * 100), l: Math.round(l * 100)};
    } catch { return null; }                                                    // image d'une autre origine ou illisible : couleur du titre
  }

  /** Couleur stable tirée d'un texte (même titre, même couleur). */
  static fromText(text) {
    let hash = 0;
    for (const char of String(text)) hash = (hash * 31 + char.charCodeAt(0)) | 0;
    return {h: Math.abs(hash) % 360, s: 62, l: 46};
  }

  /** Rend la couleur lisible sur le fond sombre de la carte : ni terne, ni trop claire ni trop sombre. -> {main, alt, h, s, l} (couleurs CSS) */
  static tune({h, s, l}) {
    const sat = Math.min(78, Math.max(46, s));
    const light = Math.min(52, Math.max(36, l));
    return {h, s: sat, l: light, main: `hsl(${h} ${sat}% ${light}%)`, alt: `hsl(${(h + 42) % 360} ${Math.max(40, sat - 8)}% ${Math.min(58, light + 6)}%)`};
  }

  static #hsl(r, g, b) {
    r /= 255; g /= 255; b /= 255;
    const max = Math.max(r, g, b);
    const min = Math.min(r, g, b);
    const l = (max + min) / 2;
    const d = max - min;
    if (!d) return [0, 0, l];
    const s = d / (1 - Math.abs(2 * l - 1));
    const h = max === r ? ((g - b) / d + (g < b ? 6 : 0)) : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
    return [h * 60, s, l];
  }
}
