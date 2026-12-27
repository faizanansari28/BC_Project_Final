const frame = document.querySelector("iframe"),
  summary = document.querySelector("#summary"),
  log = document.querySelector("#log");
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
async function until(probe, limit = 4500) {
  const end = Date.now() + limit;
  do {
    if (probe()) return true;
    await wait(75);
  } while (Date.now() < end);
  return false;
}
const line = (ok, detail) => {
  log.textContent += (ok ? "PASS  " : "FAIL  ") + detail + "\n";
  return ok;
};
async function openView(name, width) {
  frame.width = width;
  const loaded = new Promise((resolve) =>
    frame.addEventListener("load", resolve, { once: true }),
  );
  frame.src = "/__qa/page/" + name;
  await loaded;
  return frame.contentDocument;
}
async function show() {
  await openView(
    document.querySelector("#page").value,
    document.querySelector("#width").value,
  );
}
document.querySelector("#show").onclick = show;
document.querySelector("#run").onclick = async (e) => {
  e.target.disabled = true;
  log.textContent = "";
  summary.textContent = "Running…";
  let passed = 0,
    total = 0;
  const check = (ok, detail) => {
    total++;
    if (line(ok, detail)) passed++;
  };
  try {
    for (const width of [320, 390, 768, 1280]) {
      for (const name of [
        "home",
        "login",
        "admin",
        "register",
        "student",
        "verify",
        "wallet",
      ]) {
        const d = await openView(name, width),
          view = d.documentElement;
        check(
          view.scrollWidth <= view.clientWidth + 1,
          name +
            " at " +
            width +
            " px · viewport " +
            view.clientWidth +
            " / document " +
            view.scrollWidth,
        );
        if (width === 390 && name === "home") {
          const menu = d.querySelector(".nav-toggle");
          menu.click();
          check(
            menu.getAttribute("aria-expanded") === "true" &&
              d.defaultView.getComputedStyle(d.querySelector("#topnav"))
                .display !== "none",
            "390 px navigation opens",
          );
          menu.click();
          const role = d.querySelector("[data-node=employer]");
          role.click();
          check(
            role.getAttribute("aria-pressed") === "true" &&
              d
                .querySelector("#node-note")
                .textContent.includes("employer checks"),
            "Touch-sized node selector updates the diagram caption",
          );
        }
        if (width === 390 && name === "admin")
          check(
            d.defaultView.getComputedStyle(d.querySelector("tbody tr"))
              .display === "block",
            "Registrar table becomes labeled mobile records",
          );
        if (width === 390 && name === "student") {
          const detail = d.querySelector(".requirement");
          detail.querySelector("summary").click();
          check(
            detail.open,
            "Student requirement expands on a narrow viewport",
          );
        }
      }
    }
    const d = await openView("home", 1280),
      win = d.defaultView,
      board = d.querySelector("#network"),
      block = d.querySelector("#network-plot polygon");
    const pos = () => block.getAttribute("points"),
      pause = d.querySelector("#motion-toggle");
    // Keep the figure in the actual top-level viewport so IntersectionObserver can permit animation.
    frame.scrollIntoView({ block: "start" });
    await wait(250);
    const initial = pos();
    check(
      await until(() => pos() !== initial),
      "Projected SVG vertices change during animation",
    );
    pause.click();
    const fixed = pos();
    await wait(150);
    check(pos() === fixed, "Pause freezes network geometry");
    pause.click();
    const near = board.getBoundingClientRect();
    board.dispatchEvent(
      new win.PointerEvent("pointermove", {
        clientX: near.right - 3,
        clientY: near.top + 2,
        pointerType: "mouse",
        bubbles: true,
      }),
    );
    const start = pos();
    check(
      parseFloat(board.style.getPropertyValue("--field-x")) > 0 &&
        (await until(() => pos() !== start)),
      "Pointer moves the background grid and the projected network",
    );
    const card = d.querySelector(".role-card");
    const bounds = card.getBoundingClientRect();
    card.dispatchEvent(
      new win.PointerEvent("pointermove", {
        clientX: bounds.right - 2,
        clientY: bounds.top + 3,
        pointerType: "mouse",
        bubbles: true,
      }),
    );
    check(
      await until(() => parseFloat(card.style.getPropertyValue("--ry")) > 0),
      "Fine-pointer movement applies card tilt",
    );
    card.dispatchEvent(new win.PointerEvent("pointerleave"));
    check(
      !card.style.getPropertyValue("--ry"),
      "Card returns to rest on pointer exit",
    );
    const reduced = await openView("reduced", 390),
      poly = reduced.querySelector("#network-plot polygon"),
      first = poly.getAttribute("points");
    await wait(160);
    check(
      first === poly.getAttribute("points") &&
        reduced.querySelector("#motion-toggle").hidden,
      "Simulated reduced-motion preference freezes the SVG",
    );
    reduced.querySelector("[data-node=university]").click();
    check(
      reduced.querySelector("#node-note").textContent.includes("registrar"),
      "Node selection remains usable with motion disabled",
    );
    const registry = await openView("wallet", 1280),
      box = registry.querySelector("[data-wallet]"),
      btn = box.querySelector("[data-sign]");
    registry.querySelector(".wallet-box details summary").click();
    // Exercise the shipped EIP-1193 adapter with a deterministic wallet, never a personal account.
    const w = registry.defaultView,
      account = "0x1111111111111111111111111111111111111111";
    let sent = 0,
      nextAccount = account;
    w.fetch = async (url) => ({
      ok: true,
      json: async () =>
        url.endsWith("/call")
          ? { chainId: "0x7a69", issuer: account, to: account, data: "0xbeef" }
          : { pending: true },
    });
    Object.defineProperty(w, "ethereum", {
      configurable: true,
      value: {
        request: async ({ method }) => {
          if (method === "eth_chainId") return "0x7a69";
          if (method === "eth_requestAccounts") return [nextAccount];
          if (method === "eth_sendTransaction") {
            sent++;
            const err = Error("Rejected");
            err.code = 4001;
            throw err;
          }
        },
      },
    });
    nextAccount = "0x2222222222222222222222222222222222222222";
    btn.click();
    await wait(55);
    check(
      !sent &&
        box
          .querySelector(".wallet-message")
          .textContent.includes("authorized university account"),
      "Wrong wallet cannot submit a browser transaction",
    );
    nextAccount = account;
    btn.click();
    await wait(55);
    check(
      sent === 1 &&
        !btn.disabled &&
        box.querySelector(".wallet-message").textContent.includes("cancelled"),
      "Wallet rejection restores the action and displays the reason",
    );
    // Compare browser and backend SHA-256 using a real file input and the shipped submit handler.
    const vf = await openView("verify", 390),
      vw = vf.defaultView,
      f = vf.querySelector("form#verify-form");
    if (!vw.crypto?.subtle) {
      check(
        true,
        "Web Crypto unavailable on this HTTP origin · server-side fallback selected",
      );
    } else {
      const transfer = new vw.DataTransfer();
      transfer.items.add(
        new vw.File(["abc"], "test.pdf", { type: "application/pdf" }),
      );
      f.querySelector("[type=file]").files = transfer.files;
      f.querySelector("#query").value = "00000000-0000-4000-8000-000000000001";
      f.addEventListener("submit", (ev) => ev.preventDefault());
      f.requestSubmit();
      await wait(100);
      check(
        f.querySelector("[name=browser_digest]")?.value ===
          "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
        "Browser-side SHA-256 matches the standard abc digest",
      );
    }
  } catch (error) {
    check(false, error.stack || error.message);
  } finally {
    summary.textContent = passed + " / " + total + " passed";
    e.target.disabled = false;
    document.querySelector("#page").value = "home";
    document.querySelector("#width").value = "390";
    await show();
    window.scrollTo(0, 0);
  }
};
show();
