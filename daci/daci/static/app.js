/* Forms use ordinary HTTP. JavaScript adds motion, feedback and wallet signing. */
(() => {
  const menu = document.querySelector(".nav-toggle"),
    nav = document.querySelector("#topnav");
  menu.addEventListener("click", () => {
    const open = nav.classList.toggle("open");
    menu.setAttribute("aria-expanded", String(open));
    menu.setAttribute(
      "aria-label",
      open ? "Close navigation" : "Open navigation",
    );
  });
  nav.addEventListener("click", () => {
    nav.classList.remove("open");
    menu.setAttribute("aria-expanded", "false");
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && nav.classList.contains("open")) {
      nav.classList.remove("open");
      menu.setAttribute("aria-expanded", "false");
      menu.focus();
    }
  });
  const fine = matchMedia("(hover: hover) and (pointer: fine)"),
    still = matchMedia("(prefers-reduced-motion: reduce)");
  for (const card of document.querySelectorAll("[data-tilt]")) {
    let frame = 0;
    card.addEventListener("pointermove", (e) => {
      if ((!fine.matches && e.pointerType !== "mouse") || still.matches) return;
      const r = card.getBoundingClientRect(),
        x = (e.clientX - r.left) / r.width - 0.5,
        y = (e.clientY - r.top) / r.height - 0.5;
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        card.style.setProperty("--rx", (-y * 3).toFixed(2) + "deg");
        card.style.setProperty("--ry", (x * 4).toFixed(2) + "deg");
      });
    });
    card.addEventListener("pointerleave", () => {
      cancelAnimationFrame(frame);
      card.style.removeProperty("--rx");
      card.style.removeProperty("--ry");
    });
  }
  for (const form of document.querySelectorAll("form[data-busy]")) {
    form.addEventListener("submit", () => {
      form.setAttribute("aria-busy", "true");
      const msg = form.querySelector(".request-progress");
      if (msg) msg.textContent = form.dataset.busy;
    });
  }
  // Independently hash the same bytes in the browser and in Flask. A file
  // stays usable on non-secure origins via the server-side fallback.
  for (const form of document.querySelectorAll(
    'form[enctype="multipart/form-data"]',
  )) {
    const fileInput = form.querySelector("input[type=file]");
    const msg = form.querySelector(".request-progress");
    let checkedFile = null,
      hashing = false;
    form.addEventListener("submit", async (e) => {
      const file = fileInput.files[0];
      if (!file || !window.crypto?.subtle || checkedFile === file) return;
      e.preventDefault();
      if (hashing) return;
      if (file.size > 5 * 1024 * 1024) {
        form.removeAttribute("aria-busy");
        if (msg) msg.textContent = "Choose a PDF no larger than 5 MiB.";
        return;
      }
      hashing = true;
      if (msg) msg.textContent = "Calculating the PDF fingerprint…";
      try {
        const hash = await crypto.subtle.digest(
          "SHA-256",
          await file.arrayBuffer(),
        );
        if (fileInput.files[0] !== file) {
          form.removeAttribute("aria-busy");
          if (msg) msg.textContent = "File changed. Submit the form again.";
          return;
        }
        let hidden = form.querySelector("[name=browser_digest]");
        if (!hidden) {
          hidden = document.createElement("input");
          hidden.type = "hidden";
          hidden.name = "browser_digest";
          form.append(hidden);
        }
        hidden.value = Array.from(new Uint8Array(hash), (v) =>
          v.toString(16).padStart(2, "0"),
        ).join("");
        checkedFile = file;
        form.requestSubmit();
      } catch {
        form.removeAttribute("aria-busy");
        if (msg)
          msg.textContent = "The PDF could not be read. Choose the file again.";
      } finally {
        hashing = false;
      }
    });
  }
  window.addEventListener("pageshow", () =>
    document.querySelectorAll("form[aria-busy]").forEach((form) => {
      form.removeAttribute("aria-busy");
      const msg = form.querySelector(".request-progress");
      if (msg) msg.textContent = "";
    }),
  );
  const verify = document.querySelector("#verify-form");
  if (verify) {
    const input = verify.querySelector("#query");
    function choose() {
      const sid = verify.elements.mode.value === "student";
      verify.querySelector("#query-label").textContent = sid
        ? "Student ID"
        : "Credential ID";
      input.placeholder = sid
        ? "e.g. DEMO-2201"
        : "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx";
    }
    verify.elements.mode.forEach((el) => el.addEventListener("change", choose));
    choose();
    verify.querySelector("[data-example]")?.addEventListener("click", (e) => {
      verify.elements.mode.value = "credential";
      choose();
      input.value = e.currentTarget.dataset.example;
      input.focus();
    });
    const result = document.querySelector(".has-result");
    if (result && matchMedia("(max-width:700px)").matches)
      result.scrollIntoView({ behavior: "instant", block: "start" });
  }
  document.querySelectorAll("[data-copy]").forEach((button) =>
    button.addEventListener("click", async () => {
      const code = document.getElementById(button.dataset.copy);
      try {
        await navigator.clipboard.writeText(code.textContent);
        button.textContent = "✓";
        button.setAttribute("aria-label", "Credential ID copied");
      } catch {
        const r = document.createRange();
        r.selectNodeContents(code);
        const selection = getSelection();
        selection.removeAllRanges();
        selection.addRange(r);
        button.title = "ID selected. Use your copy command.";
      }
    }),
  );
  const box = document.querySelector("[data-wallet]");
  if (!box) return;
  const sign = box.querySelector("[data-sign]"),
    retry = box.querySelector("[data-retry]"),
    msg = box.querySelector(".wallet-message");
  const key = "daci-tx-" + box.dataset.key;
  const post = async (url, body = {}) => {
    const response = await fetch(url, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
        "X-CSRF-Token": document.querySelector('meta[name="csrf-token"]')
          .content,
      },
      body: JSON.stringify(body),
    });
    const data = await response.json();
    if (!response.ok) {
      const error = Error(data.error || "The request failed.");
      error.status = response.status;
      throw error;
    }
    return data;
  };
  async function confirm(tx) {
    sign.disabled = retry.disabled = true;
    msg.textContent = "Transaction submitted. Waiting for a registry receipt…";
    try {
      for (let i = 0; i < 20; i++) {
        const r = await post(box.dataset.confirm, { tx });
        if (!r.pending) {
          sessionStorage.removeItem(key);
          msg.textContent = "Confirmed · " + r.status;
          location.reload();
          return;
        }
        await new Promise((resolve) => setTimeout(resolve, 1500));
      }
      msg.textContent = "The receipt is still pending. You can check again.";
    } catch (error) {
      if (error.status === 409) sessionStorage.removeItem(key);
      msg.textContent = error.message;
    } finally {
      retry.hidden = !sessionStorage.getItem(key);
      retry.disabled = false;
      sign.disabled = !!sessionStorage.getItem(key);
    }
  }
  retry.addEventListener("click", () => {
    const tx = sessionStorage.getItem(key);
    if (tx) confirm(tx);
  });
  sign.addEventListener("click", async () => {
    sign.disabled = true;
    try {
      if (!window.ethereum?.request)
        throw Error(
          "Open this page in a browser with MetaMask installed and unlocked.",
        );
      const call = await post(box.dataset.wallet),
        wallet = window.ethereum;
      let chain = await wallet.request({ method: "eth_chainId" });
      if (BigInt(chain) !== BigInt(call.chainId)) {
        try {
          await wallet.request({
            method: "wallet_switchEthereumChain",
            params: [{ chainId: call.chainId }],
          });
        } catch (error) {
          if (Number(error.code) !== 4902 || call.chainId !== "0x7a69")
            throw error;
          await wallet.request({
            method: "wallet_addEthereumChain",
            params: [
              {
                chainId: call.chainId,
                chainName: "DACI Local",
                rpcUrls: ["http://127.0.0.1:8545"],
                nativeCurrency: {
                  name: "Development Ether",
                  symbol: "ETH",
                  decimals: 18,
                },
              },
            ],
          });
        }
      }
      chain = await wallet.request({ method: "eth_chainId" });
      if (BigInt(chain) !== BigInt(call.chainId))
        throw Error("Select the configured registry network in MetaMask.");
      const [from] = await wallet.request({ method: "eth_requestAccounts" });
      if (!from || from.toLowerCase() !== call.issuer.toLowerCase())
        throw Error(
          "Select the authorized university account in MetaMask: " +
            call.issuer,
        );
      msg.textContent = "Review the registry transaction in MetaMask.";
      const tx = await wallet.request({
        method: "eth_sendTransaction",
        params: [{ from, to: call.to, data: call.data }],
      });
      sessionStorage.setItem(key, tx);
      await confirm(tx);
    } catch (error) {
      msg.textContent =
        Number(error.code) === 4001
          ? "Wallet request cancelled. No change was submitted."
          : error.message;
    } finally {
      sign.disabled = !!sessionStorage.getItem(key);
    }
  });
  if (sessionStorage.getItem(key)) {
    retry.hidden = false;
    sign.disabled = true;
    msg.textContent = "A submitted transaction is available to check.";
  }
})();
