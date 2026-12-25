// Small behaviours htmx doesn't cover: dialogs, the live combination count, and failed requests.
(function () {
  "use strict";

  const MAX_ATTRIBUTES = 3;
  const MAX_VARIANTS = 100;

  document.addEventListener("click", (event) => {
    const opener = event.target.closest("[data-dialog]");
    if (opener) {
      document.getElementById(opener.dataset.dialog)?.showModal();
      return;
    }
    const closer = event.target.closest("[data-close]");
    if (closer) closer.closest("dialog")?.close();
  });

  // A section re-rendered with errors in a dialog marks it data-show, so it opens again.
  function openRequestedDialogs(root) {
    const dialogs = [...root.querySelectorAll("dialog[data-show]")];
    if (root.matches?.("dialog[data-show]")) dialogs.push(root);  // the swapped element may be the dialog
    dialogs.forEach((dialog) => {
      if (dialog.isConnected && !dialog.open) dialog.showModal();
    });
  }

  function plural(count, word) {
    return `${count} ${word}${count === 1 ? "" : "s"}`;
  }

  // Under the options form: the names the variants will have once saved ("S / Red"), as the values are ticked.
  const PREVIEW_LIMIT = 24;
  function previewVariants(form, tooMany) {
    const preview = form.querySelector("[data-variant-preview]");
    if (!preview) return;
    const groups = [...form.querySelectorAll("fieldset[data-attribute]")]
      .map((group) => [...group.querySelectorAll("label.chip:has(input:checked)")].map((chip) => chip.textContent.trim()))
      .filter((names) => names.length);
    preview.hidden = !groups.length || tooMany;
    if (preview.hidden) return;
    const names = groups.reduce((combos, values) => combos.flatMap((combo) => values.map((value) => [...combo, value])), [[]])
      .map((combo) => combo.join(" / "));
    const list = preview.querySelector("[data-variant-names]");
    list.replaceChildren(...names.slice(0, PREVIEW_LIMIT).map((name) => {
      const chip = document.createElement("span");
      chip.className = "mini-chip";
      chip.textContent = name;
      return chip;
    }));
    if (names.length > PREVIEW_LIMIT) list.append(` and ${names.length - PREVIEW_LIMIT} more`);
  }

  function countCombinations() {
    document.querySelectorAll("[data-options-form]").forEach((form) => {
      let total = 1;
      let used = 0;
      form.querySelectorAll("fieldset[data-attribute]").forEach((group) => {
        const ticked = group.querySelectorAll("input:checked").length;
        if (ticked) {
          total *= ticked;
          used += 1;
        }
      });
      const output = form.querySelector("[data-combinations]");
      if (!output) return;
      const problems = [];
      if (used > MAX_ATTRIBUTES) problems.push(`use at most ${MAX_ATTRIBUTES} options`);
      if (total > MAX_VARIANTS) problems.push(`at most ${MAX_VARIANTS} combinations`);
      output.textContent = used
        ? `Saving makes ${plural(total, "variant")} from ${plural(used, "option")}` +
          (problems.length ? `: ${problems.join(", ")}.` : ".")
        : "Nothing ticked: the product is sold as one item.";
      output.classList.toggle("over", problems.length > 0);
      previewVariants(form, problems.length > 0);
    });
  }

  // Attribute page and a product's spec sheet: add and drop rows without saving, and keep each colour picker and its text in step.
  document.addEventListener("click", (event) => {
    const adder = event.target.closest("[data-add-value]");
    if (adder) {
      const group = adder.closest("[data-values]");
      const total = group.querySelector('input[name$="-TOTAL_FORMS"]');
      const index = Number(total.value);
      const html = group.querySelector("template[data-value-template]").innerHTML.replace(/__prefix__/g, index);
      const rows = group.querySelector("[data-value-rows]");
      rows.insertAdjacentHTML("beforeend", html);
      total.value = index + 1;
      const positions = [...rows.querySelectorAll('input[name$="-sort_order"]')].map((input) => Number(input.value) || 0);
      const row = rows.lastElementChild;
      row.querySelector('input[name$="-sort_order"]').value = positions.length > 1 ? Math.max(...positions.slice(0, -1)) + 1 : 0;
      (row.querySelector("[data-focus]") || row.querySelector('input[name$="-value"]')).focus();
      return;
    }
    const dropper = event.target.closest("[data-drop-row]");
    if (dropper) {
      // A new row is emptied and hidden rather than removed, so the form numbering stays intact; empty rows are skipped.
      const row = dropper.closest("tr");
      row.querySelectorAll("input:not([type=hidden])").forEach((input) => { input.value = ""; });
      row.hidden = true;
    }
  });

  document.addEventListener("input", (event) => {
    const picker = event.target.closest("[data-swatch-picker]");
    if (picker) {
      picker.removeAttribute("data-empty");
      picker.parentElement.querySelector("[data-swatch-text]").value = picker.value.toUpperCase();
      return;
    }
    const text = event.target.closest("[data-swatch-text]");
    if (text) {
      const picker = text.parentElement.querySelector("[data-swatch-picker]");
      const valid = /^#[0-9a-f]{6}$/i.test(text.value);
      if (valid) picker.value = text.value;
      picker.toggleAttribute("data-empty", !valid);
    }
  });

  document.addEventListener("change", (event) => {
    if (event.target.closest("[data-options-form]")) countCombinations();
  });

  // hx-confirm asks in the dashboard's own dialog. The element may also carry data-confirm-title,
  // data-confirm-button (the confirming button's text) and data-confirm-tone="warn" (default: danger).
  const confirmDialog = document.getElementById("confirm-dialog");
  let pendingRequest = null;

  document.addEventListener("htmx:confirm", (event) => {
    if (!event.detail.question || !confirmDialog) return;
    event.preventDefault();
    const source = event.detail.elt;
    const ok = confirmDialog.querySelector("[data-confirm-ok]");
    confirmDialog.querySelector("#confirm-title").textContent = source.dataset.confirmTitle || "Are you sure?";
    confirmDialog.querySelector("#confirm-message").textContent = event.detail.question;
    ok.textContent = source.dataset.confirmButton || "Confirm";
    const warn = source.dataset.confirmTone === "warn";
    confirmDialog.classList.toggle("is-warn", warn);
    ok.classList.toggle("button-danger", !warn);
    ok.classList.toggle("button-primary", warn);
    pendingRequest = event.detail.issueRequest;
    confirmDialog.showModal();
  });

  confirmDialog?.addEventListener("click", (event) => {
    if (event.target.closest("[data-confirm-ok]")) {
      const request = pendingRequest;
      pendingRequest = null;
      confirmDialog.close();
      request?.(true);
    } else if (event.target.closest("[data-confirm-cancel]") || event.target === confirmDialog) {
      confirmDialog.close();  // a click on the backdrop lands on the dialog itself
    }
  });
  confirmDialog?.addEventListener("close", () => { pendingRequest = null; });

  // Change stock dialogs: add or remove, a stepper and quick amounts, and a live "12 → 22" preview.
  function updateStockForm(form) {
    const now = Number(form.querySelector("[data-stock-now]").dataset.stockNow);
    const removing = form.querySelector("input[name$='-direction']:checked")?.value === "remove";
    const quantityInput = form.querySelector("input[name$='-quantity']");
    const quantity = Math.max(parseInt(quantityInput.value, 10) || 0, 0);
    const after = removing ? now - quantity : now + quantity;
    const preview = form.querySelector("[data-stock-preview]");
    const submit = form.querySelector("[data-stock-submit]");
    const tooMany = removing && after < 0;

    // A restock only adds units: removing is always an adjustment.
    const restock = form.querySelector("[data-reason='restock']");
    const restockInput = restock.querySelector("input");
    restock.hidden = removing;
    restockInput.disabled = removing;
    if (removing && restockInput.checked) form.querySelector("[data-reason='adjustment'] input").checked = true;
    if (!removing && !form.querySelector("input[name$='-reason']:checked")) restockInput.checked = true;

    form.classList.toggle("is-removing", removing);
    preview.classList.toggle("is-error", tooMany);
    if (!quantity) {
      preview.textContent = `Enter how many units to ${removing ? "remove" : "add"}.`;
    } else if (tooMany) {
      preview.textContent = `Only ${now} in stock: you can remove at most ${Math.max(now, 0)}.`;
    } else {
      preview.replaceChildren(`${now} → `, Object.assign(document.createElement("strong"), { textContent: after }), " in stock");
    }
    submit.disabled = !quantity || tooMany;
    const units = quantity === 1 ? "unit" : "units";
    submit.textContent = quantity ? `${removing ? "Remove" : "Add"} ${quantity} ${units}` : "Save";
    submit.classList.toggle("button-danger", removing);
    submit.classList.toggle("button-primary", !removing);
  }

  function setUpStockForms(root) {
    root.querySelectorAll("form[data-stock-form]").forEach(updateStockForm);
  }

  document.addEventListener("input", (event) => {
    const form = event.target.closest("form[data-stock-form]");
    if (form) updateStockForm(form);
  });
  document.addEventListener("change", (event) => {
    const form = event.target.closest("form[data-stock-form]");
    if (form) updateStockForm(form);
  });
  document.addEventListener("click", (event) => {
    const button = event.target.closest("form[data-stock-form] [data-step], form[data-stock-form] [data-amount]");
    if (!button) return;
    const form = button.closest("form");
    const input = form.querySelector("input[name$='-quantity']");
    const current = parseInt(input.value, 10) || 0;
    const next = button.dataset.amount ? Number(button.dataset.amount) : current + Number(button.dataset.step);
    input.value = Math.max(next, 1);
    updateStockForm(form);
    input.focus();
  });
  // The add price dialog starts fresh each time unless it came back with errors.
  document.addEventListener("close", (event) => {
    const form = event.target.querySelector?.("form[data-reset-on-close]");
    if (form && !form.querySelector(".error, .notice-error")) { form.reset(); updatePriceForm(form); }
  }, true);
  // Reopening a dialog starts it fresh when nothing was typed yet.
  document.addEventListener("close", (event) => {
    const form = event.target.querySelector?.("form[data-stock-form]");
    if (form && !form.querySelector(".error")) { form.reset(); updateStockForm(form); }
  }, true);

  // Add a price window: discount and length shortcuts, and a sentence saying what will happen.
  const dayFormat = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
  const takaFormat = new Intl.NumberFormat("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const parseDay = (value) => (value ? new Date(value + "T00:00:00Z") : null);
  const isoDay = (date) => date.toISOString().slice(0, 10);

  // Profit as a share of the selling price, as the server works it out (common.margins).
  function describeMargin(amount, cost) {
    if (!(amount > 0) || Number.isNaN(cost)) return "";
    const profit = amount - cost;
    const percent = (profit / amount * 100).toFixed(1);
    return profit < 0
      ? `Below the purchase price: a loss of ৳${takaFormat.format(-profit)} a unit.`
      : `Margin ${percent}% (৳${takaFormat.format(profit)} a unit).`;
  }

  function updatePriceForm(form) {
    const usual = parseFloat(form.dataset.usual) || 0;
    const amount = parseFloat(form.querySelector("input[name$='amount']").value);
    const from = parseDay(form.querySelector("input[name$='valid_from']").value);
    const until = parseDay(form.querySelector("input[name$='valid_until']").value);
    const summary = form.querySelector("[data-price-summary]");
    summary.classList.remove("is-error");
    form.querySelectorAll("[data-off]").forEach((chip) => {
      chip.classList.toggle("is-on", usual > 0 && amount === Math.round(usual * (100 - chip.dataset.off)) / 100);
    });
    const days = from && until ? Math.round((until - from) / 86400000) + 1 : 0;
    form.querySelectorAll("[data-days]").forEach((chip) => chip.classList.toggle("is-on", Number(chip.dataset.days) === days));
    if (from && until && until < from) {
      summary.textContent = "The last day can't be before the first day.";
      summary.classList.add("is-error");
      return;
    }
    if (!(amount > 0) || !from || !until) {
      summary.textContent = "Enter a price and the days it applies.";
      return;
    }
    // 31 Dec 2099 is the dashboard's "no end" default (NO_END_DAY), not a real last day.
    const noEnd = isoDay(until) >= "2099-12-31";
    const range = noEnd ? `from ${dayFormat.format(from)} with no end`
      : days === 1 ? `on ${dayFormat.format(from)}` : `from ${dayFormat.format(from)} to ${dayFormat.format(until)}`;
    let change = "";
    if (usual > 0 && amount !== usual) {
      const percent = Math.round(Math.abs(amount - usual) / usual * 100);
      change = amount < usual ? `, ${percent}% off the usual ৳${takaFormat.format(usual)}` : `, ${percent}% above the usual ৳${takaFormat.format(usual)}`;
    }
    summary.replaceChildren("Sells at ", Object.assign(document.createElement("strong"), { textContent: `৳${takaFormat.format(amount)}` }),
      ` ${range}${noEnd ? "" : ` (${days} day${days === 1 ? "" : "s"})`}${change}.`);
    const marginText = describeMargin(amount, parseFloat(form.dataset.cost));
    if (marginText) summary.append(" ", Object.assign(document.createElement("span"), {
      textContent: marginText, className: amount < parseFloat(form.dataset.cost) ? "margin-loss" : "margin-ok" }));
  }

  document.addEventListener("input", (event) => {
    const form = event.target.closest("form[data-price-form]");
    if (form) updatePriceForm(form);
  });
  document.addEventListener("click", (event) => {
    const chip = event.target.closest("form[data-price-form] [data-off], form[data-price-form] [data-days]");
    if (!chip) return;
    const form = chip.closest("form");
    if (chip.dataset.off) {
      const usual = parseFloat(form.dataset.usual);
      form.querySelector("input[name$='amount']").value = (Math.round(usual * (100 - chip.dataset.off)) / 100).toFixed(2);
    } else {
      const fromInput = form.querySelector("input[name$='valid_from']");
      if (!fromInput.value) fromInput.value = isoDay(new Date());
      const until = parseDay(fromInput.value);
      until.setUTCDate(until.getUTCDate() + Number(chip.dataset.days) - 1);
      form.querySelector("input[name$='valid_until']").value = isoDay(until);
    }
    updatePriceForm(form);
    // Let htmx know (the dialog's preview of what changes for other prices listens for "change").
    form.querySelector(chip.dataset.off ? "input[name$='amount']" : "input[name$='valid_until']")
      .dispatchEvent(new Event("change", { bubbles: true }));
  });

  // Change the price from a date: show the two prices that will result.
  function updateChangeForm(form) {
    const preview = form.querySelector("[data-change-preview]");
    const day = parseDay(form.querySelector("input[name$='-day']").value);
    const until = parseDay(form.querySelector("input[name$='-valid_until']").value);
    const amount = parseFloat(form.querySelector("input[name$='-amount']").value);
    const oldFrom = parseDay(form.dataset.oldFrom);
    const item = (label, text) => {
      const li = document.createElement("li");
      li.append(Object.assign(document.createElement("strong"), { textContent: label }), " ", text);
      return li;
    };
    if (!day || !(amount > 0) || !until || until < day || day <= oldFrom) {
      preview.replaceChildren(item("", "Pick the day and the new price to see the result."));
      preview.classList.add("is-empty");
      return;
    }
    preview.classList.remove("is-empty");
    const dayBefore = new Date(day);
    dayBefore.setUTCDate(dayBefore.getUTCDate() - 1);
    const old = parseFloat(form.dataset.oldAmount);
    const cost = parseFloat(form.dataset.cost);
    const withMargin = (price) => (Number.isNaN(cost) ? "" : ` · ${((price - cost) / price * 100).toFixed(1)}% margin`);
    preview.replaceChildren(
      item(`৳${takaFormat.format(old)}`, `${dayFormat.format(oldFrom)} – ${dayFormat.format(dayBefore)}${withMargin(old)}`),
      item(`৳${takaFormat.format(amount)}`, `${dayFormat.format(day)} – ${dayFormat.format(until)}${withMargin(amount)}`),
    );
  }
  document.addEventListener("input", (event) => {
    const form = event.target.closest("form[data-change-form]");
    if (form) updateChangeForm(form);
  });

  function showRequestError(text) {
    const bar = document.getElementById("request-error");
    if (!bar) return;
    bar.textContent = text;
    bar.hidden = false;
    clearTimeout(showRequestError.timer);
    showRequestError.timer = setTimeout(() => { bar.hidden = true; }, 8000);
  }

  document.addEventListener("htmx:responseError", (event) => {
    const status = event.detail.xhr.status;
    showRequestError(status === 404
      ? "That item no longer exists. Reload the page."
      : `The change wasn't saved (error ${status}). Reload the page and try again.`);
  });
  document.addEventListener("htmx:sendError", () => {
    showRequestError("Couldn't reach the server. Check the connection and try again.");
  });

  // Overview chart: a tooltip for the column under the pointer, and the table view toggle.
  function setUpCharts(root) {
    root.querySelectorAll("[data-chart]").forEach((card) => {
      const figure = card.querySelector("[data-chart-figure]");
      const tip = card.querySelector(".chart-tip");
      const table = card.querySelector("#" + card.querySelector("[data-chart-toggle]").getAttribute("aria-controls"));
      const toggle = card.querySelector("[data-chart-toggle]");
      let active = null;
      const hide = () => { tip.hidden = true; if (active) active.classList.remove("is-active"); active = null; };
      figure.addEventListener("pointermove", (event) => {
        const hit = event.target.closest(".chart-hit");
        if (!hit) return hide();
        if (hit !== active) {
          if (active) active.classList.remove("is-active");
          active = hit;
          hit.classList.add("is-active");
          tip.replaceChildren();
          const value = document.createElement("strong");
          value.textContent = hit.dataset.tipValue;
          const detail = document.createElement("span");
          detail.textContent = hit.dataset.tipTitle + " · " + hit.dataset.tipDetail;
          tip.append(value, detail);
        }
        const box = figure.getBoundingClientRect();
        const column = hit.getBoundingClientRect();
        const half = (tip.offsetWidth || 140) / 2;
        const x = Math.min(Math.max(column.left + column.width / 2 - box.left, half), box.width - half);
        tip.style.left = x + "px";
        tip.style.top = Math.max(event.clientY - box.top, 40) + "px";
        tip.hidden = false;
      });
      figure.addEventListener("pointerleave", hide);
      toggle.addEventListener("click", () => {
        const showTable = table.hidden;
        table.hidden = !showTable;
        figure.hidden = showTable;
        toggle.setAttribute("aria-expanded", String(showTable));
        toggle.textContent = showTable ? "Show as chart" : "Show as table";
      });
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    setUpCharts(document);
    setUpStockForms(document);
    document.querySelectorAll("form[data-price-form]").forEach(updatePriceForm);
    document.querySelectorAll("form[data-change-form]").forEach(updateChangeForm);
    openRequestedDialogs(document);
    countCombinations();
  });
  document.addEventListener("htmx:afterSettle", (event) => {
    // A swapped-in tab carries its page title.
    if (event.target.dataset?.title) document.title = event.target.dataset.title;
    setUpStockForms(event.target);
    event.target.querySelectorAll("form[data-price-form]").forEach(updatePriceForm);
    event.target.querySelectorAll("form[data-change-form]").forEach(updateChangeForm);
    openRequestedDialogs(event.target);
    countCombinations();
  });
})();
