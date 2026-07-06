/* Editable schedule grid: per-cell editing, bulk edit, save via fetch. */
(function () {
  "use strict";

  const table = document.getElementById("schedule-table");
  if (!table) return;

  const saveBtn = document.getElementById("save-btn");
  const dirtyBadge = document.getElementById("dirty-count");
  const year = table.dataset.year;
  const week = table.dataset.week;
  const dirty = new Map(); // key "empId|date" -> {employee, date, shift, machine}

  function csrfToken() {
    const input = document.querySelector("input[name=csrfmiddlewaretoken]");
    return input ? input.value : "";
  }

  function cellKey(cell) {
    return cell.dataset.employee + "|" + cell.dataset.date;
  }

  function paintCell(cell, shift) {
    cell.classList.remove("shift-1", "shift-2", "shift-3", "shift-S", "shift-H", "shift-none");
    cell.classList.add(shift ? "shift-" + shift : "shift-none");
  }

  function markDirty(cell) {
    const shift = cell.querySelector(".cell-shift").value;
    const machine = cell.querySelector(".cell-machine").value.trim();
    dirty.set(cellKey(cell), {
      employee: cell.dataset.employee,
      date: cell.dataset.date,
      shift: shift,
      machine: machine,
    });
    cell.classList.add("dirty");
    paintCell(cell, shift);
    refreshToolbar();
  }

  function refreshToolbar() {
    saveBtn.disabled = dirty.size === 0;
    dirtyBadge.classList.toggle("d-none", dirty.size === 0);
    dirtyBadge.textContent = dirty.size + " unsaved";
  }

  // ---- per-cell editing --------------------------------------------------
  table.addEventListener("change", function (event) {
    const cell = event.target.closest(".sched-cell");
    if (cell) markDirty(cell);
  });
  table.addEventListener("input", function (event) {
    if (event.target.classList.contains("cell-machine")) {
      const cell = event.target.closest(".sched-cell");
      if (cell) markDirty(cell);
    }
  });

  // ---- row selection -----------------------------------------------------
  const checkAll = document.getElementById("check-all");
  if (checkAll) {
    checkAll.addEventListener("change", function () {
      table.querySelectorAll(".row-check").forEach(function (box) {
        box.checked = checkAll.checked;
        box.closest("tr").classList.toggle("row-selected", box.checked);
      });
    });
  }
  table.addEventListener("change", function (event) {
    if (event.target.classList.contains("row-check")) {
      event.target.closest("tr").classList.toggle("row-selected", event.target.checked);
    }
  });

  // ---- bulk edit -----------------------------------------------------------
  const bulkApply = document.getElementById("bulk-apply");
  if (bulkApply) {
    bulkApply.addEventListener("click", function () {
      const shift = document.getElementById("bulk-shift").value;
      const machine = document.getElementById("bulk-machine").value.trim();
      const selectedRows = Array.from(table.querySelectorAll(".row-check:checked"))
        .map(function (box) { return box.closest("tr"); });
      if (selectedRows.length === 0) {
        alert("Select at least one employee row first (checkboxes on the left).");
        return;
      }
      const selectedDays = Array.from(document.querySelectorAll(".day-check:checked"))
        .map(function (box) { return box.value; });

      selectedRows.forEach(function (row) {
        row.querySelectorAll(".sched-cell").forEach(function (cell) {
          if (selectedDays.length && selectedDays.indexOf(cell.dataset.date) === -1) return;
          cell.querySelector(".cell-shift").value = shift;
          if (shift === "" || machine !== "" || shift === "S" || shift === "H") {
            cell.querySelector(".cell-machine").value =
              (shift === "S" || shift === "H" || shift === "") ? "" : machine;
          }
          markDirty(cell);
        });
      });
    });
  }

  // ---- save ----------------------------------------------------------------
  saveBtn.addEventListener("click", async function () {
    if (dirty.size === 0) return;
    saveBtn.disabled = true;
    saveBtn.textContent = "Saving…";
    try {
      const response = await fetch(window.SCHEDULE_UPDATE_URL, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken(),
        },
        body: JSON.stringify({
          year: year,
          week: week,
          entries: Array.from(dirty.values()),
        }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Save failed");
      dirty.clear();
      table.querySelectorAll(".sched-cell.dirty").forEach(function (cell) {
        cell.classList.remove("dirty");
      });
      refreshToolbar();
      saveBtn.textContent = "✓ Saved";
      if (data.errors && data.errors.length) {
        alert("Saved with warnings:\n" + data.errors.join("\n"));
      }
      setTimeout(function () { saveBtn.textContent = "💾 Save changes"; }, 1500);
    } catch (err) {
      alert("Could not save changes: " + err.message);
      saveBtn.textContent = "💾 Save changes";
      saveBtn.disabled = false;
    }
  });
})();
