// The painting stays still. The transparent canvas carries only light and wind.
(() => {
  // Water bounds in each painting, as fractions of its uncropped size.
  const water = {
    teacher: [0.15, 0.49, 0.43, 0.56],
    workshop: [0.053, 0.455, 0.27, 0.55],
    join: [0.097, 0.531, 0.305, 0.634],
    settings: [0.131, 0.412, 0.352, 0.5],
    compare: [0.052, 0.4, 0.09, 0.52],
    board: [0.226, 0.475, 0.481, 0.548],
    notebook: [0.133, 0.464, 0.45, 0.598],
  };
  const { sin, cos, PI } = Math;
  // Perspective of the open book in desk.webp, anchored to its spine.
  function turnPage(c, t) {
    const progress = ((t + 4.4) % 6.2) / 1.8;
    if (progress >= 1) return;
    const angle = PI * (0.5 - 0.5 * cos(progress * PI));
    const lift = sin(angle),
      side = cos(angle);
    const x = 771 + 190 * side,
      y = 344 - 156 * lift;
    const a = 777 + 234 * side,
      b = 427 - 188 * lift;
    c.globalAlpha = Math.min(1, progress * 9, (1 - progress) * 9);
    c.shadowColor = "rgba(90,48,11,.25)";
    c.shadowBlur = lift * 10;
    c.shadowOffsetY = lift * 7;
    const paper = c.createLinearGradient(772, 355, x, y);
    paper.addColorStop(0, "#dfba88");
    paper.addColorStop(0.32, "#ffedcc");
    paper.addColorStop(1, "#fffcdf");
    c.fillStyle = paper;
    c.beginPath();
    c.moveTo(771, 361);
    c.bezierCurveTo(
      772 + 40 * side,
      320 - lift * 80,
      x + 40 * lift,
      y + 5,
      x,
      y,
    );
    c.lineTo(a, b);
    c.bezierCurveTo(
      a + 32 * lift,
      b + 4,
      776 + 54 * side,
      397 - lift * 160,
      777,
      444,
    );
    c.closePath();
    c.fill();
  }
  function paint(c, w, h, scene, t, xFocus, yFocus) {
    c.clearRect(0, 0, w, h);
    const sourceWidth = scene === "teacher" || scene === "compare" ? 1536 : 764;
    const scale = Math.max(w / sourceWidth, h / 508),
      sw = sourceWidth * scale,
      sh = 508 * scale;
    const left = (w - sw) * xFocus,
      top = (h - sh) * yFocus;
    if (scene === "teacher") {
      c.save();
      c.translate(left, top);
      c.scale(scale, scale);
      turnPage(c, t);
      c.restore();
    }
    const lake = water[scene];
    if (lake) {
      c.fillStyle = "#fffef1";
      c.shadowColor = "#ffffff";
      c.shadowBlur = 4;
      for (let i = 0; i < 26; i++) {
        const k = t * (1.6 + (i % 3) * 0.15) + i * 2.39;
        const light = Math.pow(Math.max(0, sin(k)), 6);
        if (light < 0.025) continue;
        const x =
          left +
          sw * (lake[0] + (((i * 37) % 97) / 97) * (lake[2] - lake[0])) +
          sin(k * 0.5) * 3;
        const y =
          top + sh * (lake[1] + (((i * 17) % 53) / 53) * (lake[3] - lake[1]));
        c.globalAlpha = light;
        c.beginPath();
        c.ellipse(x, y, 1 + light * 4, 0.8, 0, 0, 2 * PI);
        c.fill();
        if (i % 4 === 0) c.fillRect(x - 0.55, y - 3 * light, 1.1, 6 * light);
      }
      c.shadowBlur = 0;
    }
    // Sunlit dust drifts up in the library, across the window and over the meadow.
    for (let i = 0; i < 24; i++) {
      const x = w * ((i * 0.618 + t * 0.013) % 1) + 9 * sin(i + t * 0.61);
      const y = h * (1 - ((i * 0.37 + t * 0.048) % 1)) + 6 * sin(t + i);
      const f = (1 + sin(i * 3 + t * 1.9)) * 0.5;
      c.globalAlpha = 0.22 + 0.62 * f;
      c.fillStyle = "#fff9c2";
      c.beginPath();
      c.arc(x, y, 0.7 + f * (i % 3) * 0.69, 0, 2 * PI);
      c.fill();
    }
    // Leaves outside the classroom windows, and across the open-air scenes.
    const indoor = scene === "library" || scene === "teacher";
    const limit =
      scene === "library"
        ? 0.38
        : scene === "teacher"
          ? 0.5
          : scene === "workshop"
            ? 0.54
            : 1;
    for (let i = 0; i < (indoor ? 5 : 10); i++) {
      const tFall = (t / (5.6 + (i % 4) * 0.9) + i * 0.38197) % 1;
      const angle = tFall * PI * 3 + i * 4;
      const x =
        limit * w * (0.13 + ((i * 0.73) % 1) * 0.75) +
        sin(angle) * Math.min(w * 0.064, 36) -
        tFall * 14;
      const y = (h + 32) * tFall - 16;
      const size =
        Math.min(1.08, w / 410 + 0.25) *
        (indoor ? 0.54 : 1) *
        (0.55 + (i % 4) * 0.17);
      c.save();
      c.globalAlpha = Math.min(0.94, tFall * 9, (1 - tFall) * 5);
      c.translate(x, y);
      c.rotate(cos(angle) * 1.07 + tFall * 3);
      c.scale(size, size * (0.15 + 0.85 * Math.abs(sin(angle * 1.36))));
      c.fillStyle = ["#8baa29", "#bcd44e", "#55862b", "#f6c74d"][i % 4];
      c.beginPath();
      c.moveTo(-8, 0);
      c.quadraticCurveTo(-1, -8, 8, 0);
      c.quadraticCurveTo(1, 8, -8, 0);
      c.fill();
      c.fillStyle = "#fff6a9a8";
      c.beginPath();
      c.moveTo(-8, 0);
      c.quadraticCurveTo(-1, -8, 8, 0);
      c.quadraticCurveTo(1, -1, -8, 0);
      c.fill();
      c.restore();
    }
    c.globalAlpha = 1;
  }
  class CampusPicture extends HTMLElement {
    connectedCallback() {
      const canvas = document.createElement("canvas");
      this.replaceChildren(canvas);
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      const reduced = matchMedia("(prefers-reduced-motion: reduce)");
      let running = false,
        frame = 0,
        last = 0,
        time = 0,
        w = 0,
        h = 0,
        xFocus = 0.5,
        yFocus = 0.5;
      const draw = () => {
        if (w && h)
          paint(ctx, w, h, this.getAttribute("scene"), time, xFocus, yFocus);
      };
      const reframe = () => {
        const style = getComputedStyle(this);
        xFocus = parseFloat(style.backgroundPositionX) / 100;
        yFocus = parseFloat(style.backgroundPositionY) / 100;
        draw();
      };
      const tick = (ms) => {
        if (ms - last >= 50) {
          time += Math.min(ms - last, 95) / 1000;
          last = ms;
          draw();
        }
        frame = requestAnimationFrame(tick);
      };
      const sync = () => {
        cancelAnimationFrame(frame);
        if (
          !running ||
          document.hidden ||
          reduced.matches ||
          document.documentElement.hasAttribute("data-quiet")
        )
          return;
        last = performance.now();
        frame = requestAnimationFrame(tick);
      };
      const resize = new ResizeObserver(() => {
        w = this.clientWidth;
        h = this.clientHeight;
        const density = Math.min(devicePixelRatio || 1, 2);
        canvas.width = Math.round(w * density);
        canvas.height = Math.round(h * density);
        ctx.setTransform(density, 0, 0, density, 0, 0);
        reframe();
      });
      const sceneChange = new MutationObserver(reframe);
      sceneChange.observe(this, {
        attributes: true,
        attributeFilter: ["scene"],
      });
      const motion = new MutationObserver(sync);
      const visibility = new IntersectionObserver(([e]) => {
        running = e.isIntersecting;
        sync();
      });
      resize.observe(this);
      visibility.observe(this);
      motion.observe(document.documentElement, {
        attributes: true,
        attributeFilter: ["data-quiet"],
      });
      reduced.addEventListener("change", sync);
      document.addEventListener("visibilitychange", sync);
      this.cleanup = () => {
        running = false;
        cancelAnimationFrame(frame);
        resize.disconnect();
        visibility.disconnect();
        motion.disconnect();
        sceneChange.disconnect();
        reduced.removeEventListener("change", sync);
        document.removeEventListener("visibilitychange", sync);
      };
    }
    disconnectedCallback() {
      this.cleanup?.();
    }
  }
  if (!customElements.get("campus-picture"))
    customElements.define("campus-picture", CampusPicture);
})();
