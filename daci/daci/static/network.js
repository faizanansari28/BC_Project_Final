(() => {
  const board = document.querySelector("#network");
  const svg = document.querySelector("#network-plot");
  if (!board || !svg) return;

  const still = matchMedia("(prefers-reduced-motion: reduce)");
  const fine = matchMedia("(hover: hover) and (pointer: fine)");
  const count = matchMedia("(max-width: 700px)").matches ? 700 : 1100;
  const pauseButton = board.querySelector("#motion-toggle");
  const buttons = board.querySelectorAll("[data-node]");

  const notes = {
    university: "University · The registrar approves graduation and signs issuance.",
    credential: "Credential · The registry anchors the document fingerprint.",
    student: "Student · The student holds the credential ID and the original degree.",
    employer: "Employer · The employer checks current status and can compare a PDF.",
  };

  const shapes = {
    university: "cube",
    credential: "sphere",
    student: "ring",
    employer: "wave",
  };

  let paused = still.matches;
  let visible = true;
  let frame = 0;
  let previous = 0;
  let time = 0;
  let mouseX = 0;
  let mouseY = 0;
  let cameraX = 0;
  let cameraY = 0;

  svg.replaceChildren();
  svg.setAttribute("viewBox", "0 0 540 390");
  svg.style.aspectRatio = "540 / 390";

  function make(tag, attributes, parent = svg) {
    const element = document.createElementNS(
      "http://www.w3.org/2000/svg",
      tag
    );

    for (const name in attributes) {
      element.setAttribute(name, attributes[name]);
    }

    parent.append(element);
    return element;
  }

  const defs = make("defs", {});

  const halo = make(
    "radialGradient",
    { id: "daci-particle-halo" },
    defs
  );

  make(
    "stop",
    {
      offset: "0",
      "stop-color": "#a779ff",
      "stop-opacity": ".18",
    },
    halo
  );

  make(
    "stop",
    {
      offset: ".65",
      "stop-color": "#7046c9",
      "stop-opacity": ".07",
    },
    halo
  );

  make(
    "stop",
    {
      offset: "1",
      "stop-color": "#7046c9",
      "stop-opacity": "0",
    },
    halo
  );

  make("circle", {
    cx: 270,
    cy: 190,
    r: 184,
    fill: "url(#daci-particle-halo)",
  });

  const orbit = make("path", {
    fill: "none",
    stroke: "#b9a1ff",
    "stroke-width": ".8",
    opacity: ".22",
  });

  const wires = make("g", {
    fill: "none",
    stroke: "#bda8ff",
    "stroke-width": ".65",
  });

  const particles = make("g", {});

  function position(role, index) {
    const fraction = (index + 0.5) / count;
    const angle = index * 2.399963229728653;
    const u = (index * 0.61803398875) % 1;
    const v = (index * 0.41421356237) % 1;

    if (role === "university") {
      const a = (u * 2 - 1) * 105;
      const b = (v * 2 - 1) * 105;

      return [
        [105, a, b],
        [-105, a, b],
        [a, 105, b],
        [a, -105, b],
        [a, b, 105],
        [a, b, -105],
      ][index % 6];
    }

    if (role === "student") {
      const around = fraction * Math.PI * 2;
      const radius = 112 + 32 * Math.cos(angle);

      return [
        radius * Math.cos(around),
        radius * Math.sin(around),
        32 * Math.sin(angle),
      ];
    }

    if (role === "employer") {
      const x = (u * 2 - 1) * 145;
      const y = (v * 2 - 1) * 105;

      return [
        x,
        y,
        25 * Math.sin(x / 42) * Math.cos(y / 42),
      ];
    }

    const y = 1 - 2 * fraction;
    const radius = Math.sqrt(1 - y * y);

    return [
      150 * radius * Math.cos(angle),
      150 * y,
      150 * radius * Math.sin(angle),
    ];
  }

  const points = [];

  for (let i = 0; i < count; i++) {
    const start = position("credential", i);

    const color =
      i % 11 === 0
        ? "#eef3ff"
        : i % 7 === 0
          ? "#89dce9"
          : "#c2a9ff";

    points.push({
      current: start.slice(),
      target: start.slice(),
      element: make("polygon", { fill: color }, particles),
    });
  }

  const links = [];

  for (let i = 0; i < count; i += 28) {
    const nearest = points
      .map((point, j) => ({
        index: j,
        distance: point.current.reduce(
          (sum, value, axis) =>
            sum + (value - points[i].current[axis]) ** 2,
          0
        ),
      }))
      .sort((a, b) => a.distance - b.distance);

    for (const offset of [4, 10]) {
      links.push({
        from: i,
        to: nearest[offset].index,
        element: make("path", {}, wires),
      });
    }
  }

  function draw() {
    const yaw = 0.28 + time * 0.16 + cameraX * 0.32;
    const pitch = -0.22 + cameraY * 0.22;

    const cosY = Math.cos(yaw);
    const sinY = Math.sin(yaw);
    const cosX = Math.cos(pitch);
    const sinX = Math.sin(pitch);
    const drift = Math.sin(time * 0.75) * 3;

    function project(point) {
      const [x, y, z] = point;

      const rotatedX = x * cosY + z * sinY;
      const rotatedZ = -x * sinY + z * cosY;
      const rotatedY = y * cosX - rotatedZ * sinX;
      const depthZ = y * sinX + rotatedZ * cosX;
      const scale = 600 / (600 - depthZ);

      return {
        x: 270 + rotatedX * scale,
        y: 190 + rotatedY * scale + drift,
        depth: Math.max(
          0,
          Math.min(1, (depthZ + 190) / 380)
        ),
      };
    }

    const projected = points.map(point =>
      project(point.current)
    );

    projected.forEach((point, i) => {
      const { x, y, depth } = point;
      const r = 0.45 + depth * 1.15;

      const diamond =
        `${x.toFixed(2)},${(y - r).toFixed(2)} ` +
        `${(x + r).toFixed(2)},${y.toFixed(2)} ` +
        `${x.toFixed(2)},${(y + r).toFixed(2)} ` +
        `${(x - r).toFixed(2)},${y.toFixed(2)}`;

      points[i].element.setAttribute("points", diamond);

      points[i].element.setAttribute(
        "opacity",
        (0.18 + depth * 0.8).toFixed(2)
      );
    });

    for (const link of links) {
      const a = projected[link.from];
      const b = projected[link.to];

      link.element.setAttribute(
        "d",
        `M${a.x.toFixed(2)},${a.y.toFixed(2)} ` +
        `L${b.x.toFixed(2)},${b.y.toFixed(2)}`
      );

      link.element.setAttribute(
        "opacity",
        (0.05 + Math.min(a.depth, b.depth) * 0.16).toFixed(2)
      );
    }

    const ring = [];

    for (let i = 0; i <= 80; i++) {
      const a = i * Math.PI * 2 / 80;

      const p = project([
        186 * Math.cos(a),
        30 * Math.sin(a),
        100 * Math.sin(a),
      ]);

      ring.push(
        `${i ? "L" : "M"}${p.x.toFixed(2)},${p.y.toFixed(2)}`
      );
    }

    orbit.setAttribute("d", ring.join(" "));
  }

  function animate(now) {
    frame = 0;

    if (
      paused ||
      still.matches ||
      !visible ||
      document.hidden
    ) {
      return;
    }

    if (!previous) previous = now;

    const elapsed = (now - previous) / 1000;

    if (elapsed >= 1 / 30) {
      const step = Math.min(elapsed, 0.08);
      previous = now;
      time += step;

      const ease = 1 - Math.exp(-7 * step);

      cameraX += (mouseX - cameraX) * ease;
      cameraY += (mouseY - cameraY) * ease;

      for (const point of points) {
        for (let axis = 0; axis < 3; axis++) {
          point.current[axis] +=
            (point.target[axis] - point.current[axis]) * ease;
        }
      }

      draw();
    }

    frame = requestAnimationFrame(animate);
  }

  function run() {
    cancelAnimationFrame(frame);
    frame = 0;
    previous = 0;

    if (
      !paused &&
      !still.matches &&
      visible &&
      !document.hidden
    ) {
      frame = requestAnimationFrame(animate);
    }
  }

  function select(role) {
    if (!notes[role]) return;

    points.forEach((point, i) => {
      point.target = position(role, i);

      if (paused || still.matches) {
        point.current = point.target.slice();
      }
    });

    for (const button of buttons) {
      button.setAttribute(
        "aria-pressed",
        String(button.dataset.node === role)
      );
    }

    board.querySelector("#node-note").textContent = notes[role];

    svg.setAttribute(
      "aria-label",
      `A particle ${shapes[role]} illustrating the ${role} role. ` +
      "Use the role buttons below to explore the network."
    );

    draw();
    run();
  }

  function updatePauseButton() {
    const name = paused
      ? "Resume network motion"
      : "Pause network motion";

    pauseButton.setAttribute("aria-label", name);
    pauseButton.title = name;

    pauseButton.querySelector("use").setAttribute(
      "href",
      paused ? "#i-play" : "#i-pause"
    );

    pauseButton.hidden = still.matches;
  }

  pauseButton.addEventListener("click", () => {
    paused = !paused;
    updatePauseButton();
    run();
  });

  for (const button of buttons) {
    button.addEventListener("click", () => {
      select(button.dataset.node);
    });
  }

  board.addEventListener("pointermove", event => {
    if (
      paused ||
      still.matches ||
      (!fine.matches && event.pointerType !== "mouse")
    ) {
      return;
    }

    const rect = board.getBoundingClientRect();

    mouseX = Math.max(
      -1,
      Math.min(
        1,
        2 * (event.clientX - rect.left) / rect.width - 1
      )
    );

    mouseY = Math.max(
      -1,
      Math.min(
        1,
        2 * (event.clientY - rect.top) / rect.height - 1
      )
    );

    board.style.setProperty(
      "--field-x",
      (mouseX * 3).toFixed(2) + "px"
    );

    board.style.setProperty(
      "--field-y",
      (mouseY * 3).toFixed(2) + "px"
    );
  });

  board.addEventListener("pointerleave", () => {
    mouseX = mouseY = 0;
    board.style.removeProperty("--field-x");
    board.style.removeProperty("--field-y");
  });

  still.addEventListener("change", () => {
    paused = still.matches;

    if (still.matches) {
      for (const point of points) {
        point.current = point.target.slice();
      }

      cameraX = cameraY = mouseX = mouseY = 0;

      board.style.removeProperty("--field-x");
      board.style.removeProperty("--field-y");

      draw();
    }

    updatePauseButton();
    run();
  });

  document.addEventListener("visibilitychange", run);

  if ("IntersectionObserver" in window) {
    new IntersectionObserver(
      entries => {
        visible = entries[0].isIntersecting;
        run();
      },
      { threshold: 0.05 }
    ).observe(board);
  }

  updatePauseButton();
  select("credential");
})();